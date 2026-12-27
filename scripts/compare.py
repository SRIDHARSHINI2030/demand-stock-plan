"""Compares forecasting models with the best simple rule, on the open weeks. How it is judged was fixed before, in docs/comparison.md.

python -m scripts.compare data/online+retail+ii.zip logs

Takes about 20 minutes. The rows from 5 September 2011 on are dropped right after the file is read.
"""
import copy
import itertools
import json
import pathlib
import sys
from dataclasses import replace

import numpy as np
import pandas as pd

from planner.bench import RESERVES as TRIED
from planner.bench import Assumptions, Past, best_by_group, best_reserve, costs, expected, goals, replay, total, usual_miss
from planner.decide import INSIDE, RESERVES, RULE, decide, ranges, selling
from planner.groups import GROUPS, SLOW, groups
from planner.known import Sales
from planner.model import EVERY, ROUNDS, SETTINGS, Seen, average, learnt_miss, train
from planner.reading import read_sales, sort_rows
from planner.rules import RULES, YEAR
from scripts.yardstick import CHANGES, CLOSED, FROM

BASE = Assumptions()
WEEKS = BASE.span
FIRST = 13                    # Mondays. Before that a forecasting model has too little past, and the simple rule speaks
LEVELS = (0.80, 0.85, 0.90, 0.93, 0.95, 0.97, 0.98, 0.99)
DRAWS = 5000


class WithSeason(Seen):
    """Also knows the time of the year, and what the same weeks brought a year ago, as far as the file goes back."""

    def inputs(self, t, history, units, counts, usual, price, shop):
        own = super().inputs(t, history, units, counts, usual, price, shop)
        coming = self.past.coming(t, self.span)
        place = {week: j for j, week in enumerate(self.past.weeks[:t])}
        then = [place[w - YEAR] for w in coming if w - YEAR in place]
        everyone = np.ones(len(units))
        own["week of the year"] = everyone * coming[0].day_of_year / 7
        own["weeks to Christmas"] = everyone * (coming[0].replace(month=12, day=25) - coming[0]).days / 7
        names = ("a year ago", "rise a year ago", "shop, rise a year ago")
        if len(then) < self.span or then[0] < self.span:
            return own | {name: everyone * np.nan for name in names}
        first, last = then[0], then[-1] + 1
        year_ago, before = average(units, counts, first, last), average(units, counts, first - self.span, first)
        rise = shop[then].mean() / shop[first - self.span:first].mean()
        return own | dict(zip(names, (year_ago / usual, (year_ago - before) / usual, everyone * rise), strict=True))


def modelled(seen, rule, start=1, level=None, settings=SETTINGS, rounds=ROUNDS):
    """Units that a model expects on every Monday, or with a `level` what is enough in so many cases."""
    past, span = seen.past, seen.span
    settings = settings | (dict(objective="quantile", alpha=level) if level else {})
    said, day = np.full(rule.shape, np.nan), None
    for t in range(start, rule.shape[1]):
        if t < FIRST:
            said[:, t] = rule[:, t]
            continue
        if FIRST + (t - FIRST) // EVERY * EVERY != day:
            day = FIRST + (t - FIRST) // EVERY * EVERY
            model = train(*seen.examples(day, lambda s: past.need[:, s:s + span].sum(1)), settings, rounds)
        now, usual, _, sells = seen.on(t)
        said[~np.isnan(past.histories[t]).all(1), t] = 0
        said[sells, t] = np.maximum(model.predict(now[sells]), 0) * usual[sells] * span
    return said


def misses(past, said, first, last, group=None, g=None, pounds=False):
    """Miss as a share of the units sold, and how much too high (+) or low (-), on the Mondays first to last whose weeks are over."""
    off = real = lean = 0.0
    for t in range(first, min(last, len(past.weeks) - WEEKS + 1)):
        use = selling(past, t) & ~np.isnan(said[:, t])
        if group is not None:
            use &= group[:, t] == g
        sold = past.need[use, t:t + WEEKS].sum(1)
        worth = past.price[use] if pounds else 1
        off += (np.abs(sold - said[use, t]) * worth).sum()
        lean += ((said[use, t] - sold) * worth).sum()
        real += (sold * worth).sum()
    return off / real, lean / real


def by_group(past, goal, group, first, last):
    """Cost of the product weeks of each group, when the bench runs from first to last."""
    found = costs(past, goal, first, last)
    whole = found["missed"] + found["storage"] + found["cleared"]
    return np.array([whole[group[:, first:last] == g].sum() for g in range(len(GROUPS))])


def by_product(past, goal, first, last):
    found = costs(past, goal, first, last)
    return (found["missed"] + found["storage"] + found["cleared"]).sum(1)


def inside(past, group, low, high, first, last):
    """For all products and for each group: how often the range was right, how wide it was, and its score. All in pounds of sales.

    Score: the width, plus ten times what lies outside of it. Lower is better. A range cannot win by being wide or by being bold.
    """
    parts = {name: [] for name in ("all", *GROUPS)}
    for t in range(first, min(last, len(past.weeks) - WEEKS + 1)):
        for g, name in enumerate(GROUPS):
            use = selling(past, t) & (group[:, t] == g) & ~np.isnan(low[:, t])
            sold, worth = past.need[use, t:t + WEEKS].sum(1), past.price[use]
            a, b = low[use, t], high[use, t]
            score = b - a + 2 / (1 - INSIDE) * (np.maximum(a - sold, 0) + np.maximum(sold - b, 0))
            part = np.array([(sold >= a) & (sold <= b), (b - a) * worth, score * worth, sold * worth], float)
            parts[name].append(part)
            parts["all"].append(part)
    out = {}
    for name, found in parts.items():
        if not found or not sum(f.shape[1] for f in found):
            out[name] = (float("nan"), float("nan"), float("nan"), 0)
            continue
        right, width, score, sold = np.concatenate(found, axis=1)
        out[name] = (float(right.mean()), float(width.sum() / sold.sum()), float(score.sum() / sold.sum()), len(right))
    return out


def main(source, folder):
    out, lines, folder = {}, [], pathlib.Path(folder)

    def say(text=""):
        print(text, flush=True)
        lines.append(text)
        (folder / "compare.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    rows = sort_rows(read_sales(source))
    sales = Sales(rows[rows["at"] < CLOSED], CLOSED)
    del rows
    past = Past(sales)
    start, end = past.weeks.index(FROM), len(past.weeks)
    middle = (start + end) // 2
    group = groups(past)
    rule = expected(past, RULES[RULE], WEEKS)
    own = usual_miss(past, rule, WEEKS)
    halves = [("year", start, end), ("first half", start, middle), ("second half", middle, end)]
    say(f"Open weeks only. {len(past.products):,} products, measured from {FROM:%d %B %Y} to {CLOSED - pd.Timedelta(days=1):%d %B %Y}.")
    say("Each half runs on its own, from empty shelves to the stock that is left.")

    say("\n0. How many finished forecasts should the usual miss look back over? Simple rule, no model")
    say(f"   {'':<12}{'one reserve':>18}{'four reserves':>16}{'chosen on one half, used on the other':>42}")
    out["memory"] = {}
    for memory in (13, 26, 39, 52, 65, 91):
        back = usual_miss(past, rule, WEEKS, memory)
        each = [total(replay(past, goals(past, rule, back, r), start, end)) for r in TRIED]
        reserves, cost = best_by_group(past, rule, back, group, start, end)
        other = []
        for a, b, c, d in ((start, middle, middle, end), (middle, end, start, middle)):
            four, _ = best_by_group(past, rule, back, group, a, b)
            other.append(total(replay(past, goals(past, rule, back * np.array(four)[group], 1), c, d)))
        out["memory"][memory] = (float(TRIED[int(np.argmin(each))]), min(each), reserves, cost, other)
        say(f"   last {memory:<7}{min(each):>18,.0f}{cost:>16,.0f}{other[0]:>30,.0f}{other[1]:>12,.0f}   " + "/".join(f"{r:.2f}" for r in reserves))

    say("\n1. Settings of the model, chosen on the Mondays before 6 September 2010: miss of the units, too high (+) or low (-)")
    short = copy.copy(past)
    short.weeks = past.weeks[:start]
    early = Seen(sales, short, WEEKS)
    tried = []
    for objective, leaves, least, rounds in itertools.product(("regression", "tweedie"), (7, 15, 31), (100, 300), (100, 200)):
        settings = SETTINGS | dict(objective=objective, num_leaves=leaves, min_data_in_leaf=least)
        said = modelled(early, rule[:, :start + 1], 20, settings=settings, rounds=rounds)
        tried.append((*misses(short, said, 20, start), objective, leaves, least, rounds))
    for miss, lean, *what in sorted(tried, key=lambda x: x[0]):
        say(f"   {what[0]:<12}{what[1]:>3} leaves, at least {what[2]} examples, {what[3]} rounds {miss:>9.2%}{lean:>+8.1%}")
    say(f"   {'best simple rule on the same Mondays':<49}{misses(short, rule[:, :start + 1], 20, start)[0]:>6.2%}")
    out["settings"] = tried

    plain, season = Seen(sales, past, WEEKS), WithSeason(sales, past, WEEKS)
    said = {"best simple rule": rule, "model": modelled(plain, rule), "model with season": modelled(season, rule)}
    said["model and rule"] = (said["model"] + rule) / 2
    miss = {name: usual_miss(past, s, WEEKS) for name, s in said.items()}

    say("\n2. The four attempts, each with the best single reserve")
    say(f"   {'':<20}{'reserve':>8}{'missed':>10}{'storage':>10}{'cleared':>10}{'total':>10}{'without reserve':>17}{'miss':>8}{'too high':>10}")
    out["one reserve"] = {}
    for name in said:
        each = [total(replay(past, goals(past, said[name], miss[name], r), start, end)) for r in TRIED]
        r = TRIED[int(np.argmin(each))]
        week = replay(past, goals(past, said[name], miss[name], r), start, end)
        off, lean = misses(past, said[name], start, end)
        out["one reserve"][name] = dict(reserve=r, total=min(each), missed=week.missed.sum(), storage=week.storage.sum(),
                                        cleared=week.cleared.sum(), without=each[0], miss=off, lean=lean)
        say(f"   {name:<20}{r:>8.2f}{week.missed.sum():>10,.0f}{week.storage.sum():>10,.0f}{week.cleared.sum():>10,.0f}"
            f"{min(each):>10,.0f}{each[0]:>17,.0f}{off:>8.1%}{lean:>+10.1%}")
    direct = [goals(past, modelled(plain, rule, level=q), own, 0) for q in LEVELS]
    each = [total(replay(past, g, start, end)) for g in direct]
    out["direct"] = dict(zip(LEVELS, each, strict=True))
    for q, cost in zip(LEVELS, each, strict=True):
        say(f"   direct, enough in {q:.0%} of the cases {cost:>32,.0f}")

    say("\n   Miss of the units on six Mondays from")
    blocks = range(start, end - WEEKS, 6)
    say(f"   {'':<20}" + "".join(f"{past.weeks[a]:%d %b}".rjust(8) for a in blocks))
    out["blocks"] = {}
    for name in said:
        off = [misses(past, said[name], a, a + 6)[0] for a in blocks]
        out["blocks"][name] = off
        say(f"   {name:<20}" + "".join(f"{x:>8.1%}" for x in off))
    out["miss halves"] = {name: [misses(past, s, a, b)[0] for _, a, b in halves] for name, s in said.items()}
    for name, x in out["miss halves"].items():
        say(f"   {name:<20} first half {x[1]:.1%}, second half {x[2]:.1%}")

    say("\n3. A reserve for each group of products, for the simple rule and the attempts alike")

    def in_groups(values):
        return "  ".join(f"{g} {v:.2f}" for g, v in zip(GROUPS, values, strict=True))

    learnt = learnt_miss(plain, rule, own)
    between = np.sqrt(own * learnt)
    plans, out["by group"] = {}, {}
    for name in said:
        reserves, cost = best_by_group(past, said[name], miss[name], group, start, end)
        plans[name] = goals(past, said[name], miss[name] * np.array(reserves)[group], 1)
        out["by group"][name] = (reserves, cost)
        say(f"   {name:<38}{in_groups(reserves)}{cost:>12,.0f}")

    def mixed(levels):
        return np.choose(np.array(levels)[group], direct)

    chosen, lowest = [LEVELS.index(0.97)] * 4, None
    while chosen != lowest:
        lowest = list(chosen)
        for g in range(4):
            each = [total(replay(past, mixed([*chosen[:g], i, *chosen[g + 1:]]), start, end)) for i in range(len(LEVELS))]
            chosen[g] = int(np.argmin(each))
    plans["direct"] = mixed(chosen)
    out["by group"]["direct"] = ([LEVELS[i] for i in chosen], total(replay(past, plans["direct"], start, end)))
    say(f"   {'direct':<38}{in_groups([LEVELS[i] for i in chosen])}{out['by group']['direct'][1]:>12,.0f}")
    reserves, cost = best_by_group(past, rule, between, group, start, end)
    plans["rule, learnt reserve"] = goals(past, rule, between * np.array(reserves)[group], 1)
    out["by group"]["rule, learnt reserve"] = (reserves, cost)
    say(f"   {'rule, learnt reserve (added later)':<38}{in_groups(reserves)}{cost:>12,.0f}")

    say("\n4. Who earns a group? Cost less that of the simple rule in the same group. It has to be below 0 three times")
    simple = plans["best simple rule"]
    base = [by_group(past, simple, group, a, b) for _, a, b in halves]
    out["earned"] = {}
    say(f"   {'':<24}{'':<9}{'year':>10}{'first half':>12}{'second half':>13}")
    for g, name in enumerate(GROUPS):
        say(f"   {'best simple rule':<24}{name:<9}{base[0][g]:>10,.0f}{base[1][g]:>12,.0f}{base[2][g]:>13,.0f}")
    for plan in [n for n in plans if n != "best simple rule"]:
        found = [by_group(past, plans[plan], group, a, b) - x for (_, a, b), x in zip(halves, base, strict=True)]
        out["earned"][plan] = [[float(f[g]) for f in found] for g in range(4)]
        for g, name in enumerate(GROUPS):
            say(f"   {plan:<24}{name:<9}{found[0][g]:>+10,.0f}{found[1][g]:>+12,.0f}{found[2][g]:>+13,.0f}"
                + ("   earned" if all(f[g] < 0 for f in found) else ""))

    say("\n5. The plan: simple rule, a reserve for each group, and for slow products the middle between their own and the learnt miss")
    decided = decide(sales, past, WEEKS)
    out["plan"] = total(replay(past, decided.goal, start, end))
    week = replay(past, decided.goal, start, end)
    out["plan parts"] = [week.missed.sum(), week.storage.sum(), week.cleared.sum(), 1 - week.short.sum() / week.wanted.sum(), week.stock.mean()]
    one = out["one reserve"]["best simple rule"]["total"]
    say(f"   one reserve {one:,.0f}, a reserve for each group {total(replay(past, simple, start, end)):,.0f}, the plan {out['plan']:,.0f} "
        f"({out['plan'] / one - 1:+.1%}). The aim was {one * 0.95:,.0f}")
    say(f"   missed {week.missed.sum():,.0f}, storage {week.storage.sum():,.0f}, cleared {week.cleared.sum():,.0f}, "
        f"delivered {out['plan parts'][3]:.1%}, average stock {week.stock.mean():,.0f}")
    out["slow swap"] = [float(total(replay(past, decided.goal, a, b)) - total(replay(past, simple, a, b))) for _, a, b in halves]
    say("   only the slow products changed, whole shop: " + ", ".join(f"{h[0]} {x:+,.0f}" for h, x in zip(halves, out["slow swap"], strict=True)))
    new, old = costs(past, decided.goal, start, end), costs(past, simple, start, end)
    gap = sum(new[part] - old[part] for part in ("missed", "storage", "cleared")) * (group[:, start:end] == SLOW)
    out["slow in one run"] = [float(gap[:, :middle - start].sum()), float(gap[:, middle - start:].sum())]
    say("   the slow products alone, booked in one long run: first half {:+,.0f}, second half {:+,.0f}".format(*out["slow in one run"]))

    say("\n6. How much could be luck? The products drawn again at random 5,000 times. Difference to the simple rule with a reserve for each group")
    random = np.random.default_rng(1)
    n = len(past.products)
    drawn = random.multinomial(n, np.full(n, 1 / n), DRAWS).astype(np.float32)
    plans["best simple rule, one reserve"] = goals(past, rule, own, out["one reserve"]["best simple rule"]["reserve"])
    plans["the plan"] = decided.goal
    out["luck"] = {}
    for name in [p for p in plans if p != "best simple rule"]:
        found = []
        for _, a, b in halves:
            gap = by_product(past, plans[name], a, b) - by_product(past, simple, a, b)
            sums = drawn @ gap.astype(np.float32)
            found.append((float(gap.sum()), *(float(x) for x in np.quantile(sums, [0.025, 0.975]))))
        out["luck"][name] = found
        say(f"   {name:<30}" + "".join(f"  {h[0]} {f[0]:+,.0f} ({f[1]:+,.0f} to {f[2]:+,.0f})" for h, f in zip(halves, found, strict=True)))

    say("\n7. Reserves chosen on one half and used on the other")
    out["other half"] = []
    for (_, a, b), (_, c, d) in ((halves[1], halves[2]), (halves[2], halves[1])):
        single, _ = best_reserve(past, RULES[RULE], a, b)
        four, _ = best_by_group(past, rule, own, group, a, b)
        each = own * np.array(four)[group]
        three = [goals(past, rule, np.where(group == SLOW, between * r, each), 1) for r in TRIED]
        best = int(np.argmin([total(replay(past, g, a, b)) for g in three]))
        found = [total(replay(past, g, c, d)) for g in (goals(past, rule, own, single), goals(past, rule, each, 1), three[best])]
        out["other half"].append((single, four, float(TRIED[best]), found))
        say(f"   chosen {past.weeks[a]:%b %Y} to {past.weeks[b - 1]:%b %Y}: one reserve {single:.2f} costs {found[0]:,.0f} on the other half, four "
            f"{'/'.join(f'{r:.2f}' for r in four)} cost {found[1]:,.0f}, with the learnt miss for slow products ({TRIED[best]:.2f}) {found[2]:,.0f}")

    say("\n8. The 80 % range: how often it was right, its width and its score, both as a share of the sales. A low score is good")
    say(f"   {'made from':<34}{'':<13}" + "".join(f"{name:>22}" for name in ("all", *GROUPS)))
    everywhere = range(1, end + 1)
    kinds = {"own miss of each product": own, "learnt miss": learnt, "learnt miss, with season": learnt_miss(season, rule, own)}
    out["range"] = {}
    for kind, measure in kinds.items():
        low, high = ranges(past, rule, measure, group, WEEKS, everywhere)
        for name, a, b in halves:
            found = inside(past, group, low, high, a, b)
            out["range"][f"{kind}, {name}"] = found
            say(f"   {kind:<34}{name:<13}" + "".join(f"{f'{x[0]:.1%} {x[1]:.2f} {x[2]:.2f}':>22}" for x in found.values()))
    say(f"   {out['range']['learnt miss, year']['all'][3]:,} forecasts")
    slow_season = goals(past, rule, np.where(group == SLOW, np.sqrt(own * kinds["learnt miss, with season"]), own) * np.array(RESERVES)[group], 1)
    out["plan with season"] = total(replay(past, slow_season, start, end))
    say(f"   The plan costs {out['plan with season']:,.0f} if the learnt miss knows the season, {out['plan']:,.0f} if it does not")

    say("\n9. Other assumptions. Every plan gets the best reserves for each case")
    say(f"   {'if this changes':<32}{'last period, no reserve':>25}{'best simple rule':>18}{'the plan':>12}{'':>8}  reserves of the plan")
    out["changes"] = []
    for words, change in CHANGES:
        assume = replace(BASE, **change)
        f0 = expected(past, RULES["same as the last period"], assume.span)
        nothing = total(replay(past, goals(past, f0, f0 * 0, 0), start, end, assume))
        cheapest = min((min(best_reserve(past, RULES[name], start, end, assume)[1]), name) for name in RULES)
        now = decide(sales, past, assume.span)
        reserves, cost = best_by_group(past, now.said, now.usual, group, start, end, assume)
        out["changes"].append((words, nothing, *cheapest, cost, reserves))
        say(f"   {words:<32}{nothing:>25,.0f}{cheapest[0]:>18,.0f}{cost:>12,.0f}{cost / cheapest[0] - 1:>+8.1%}  {in_groups(reserves)}")
    (folder / "compare.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:])
