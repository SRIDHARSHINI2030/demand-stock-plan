"""The one run on the closed weeks, 5 September to 4 December 2011. What counts was fixed before, in docs/comparison.md.

python -m scripts.closed_weeks data/online+retail+ii.zip logs

python -m scripts.closed_weeks data/online+retail+ii.zip logs --rehearsal    the same on the last 13 open weeks, to try the script

Every reserve and level in here was chosen on the open weeks and is written down as a number. Nothing is chosen from the
closed weeks. Takes about 10 minutes.
"""
import json
import pathlib
import sys
from dataclasses import replace

import numpy as np
import pandas as pd

from planner.bench import Assumptions, Past, best_reserve, expected, goals, replay, total, usual_miss
from planner.decide import RESERVES, RULE, decide
from planner.groups import GROUPS, groups
from planner.known import WEEK, Sales
from planner.model import Seen, learnt_miss
from planner.reading import read_sales, sort_rows
from planner.rules import RULES
from scripts.compare import DRAWS, WEEKS, WithSeason, by_group, by_product, inside, misses, modelled
from scripts.yardstick import CHANGES, CLOSED

LAST = CLOSED + 13 * WEEK          # Monday, 5 December 2011. The five days of sales after it are not used
YARDSTICK = 2.0                    # the best single reserve of the best simple rule on the open weeks
AIM = 0.05
# From logs/m3_compare.txt: the best single reserve, and the best for new, slow, medium and fast products
CHOSEN = {"best simple rule": (2.0, (1.25, 0.75, 1.75, 2.25)), "model": (2.0, (1.0, 0.75, 2.0, 2.5)),
          "model with season": (2.0, (1.0, 0.75, 1.75, 2.5)), "model and rule": (2.0, (1.25, 0.75, 1.75, 2.5))}
LEARNT = (1.5, 1.75, 2.0, 2.75)            # the learnt reserve for all products
LEVELS = (0.90, 0.93, 0.95, 0.99)          # the model that learns the stock itself, a level for each group
# From the same log, part 9: which simple rule was cheapest for other assumptions, and the reserves of the plan there
OTHER = {"margin 40 %": ("same as the last period", (1.0, 1.0, 1.25, 2.0)), "margin 60 %": (RULE, (1.5, 2.5, 2.25, 2.75)),
         "storage 15 % a year": ("same as the last period", (1.5, 2.0, 2.0, 2.75)), "storage 35 % a year": (RULE, (1.25, 1.5, 1.5, 2.25)),
         "delivery 1 week": ("smoothed, weight 0.5", (1.75, 2.5, 2.25, 2.75)),
         "delivery 4 weeks": ("smoothed, weight 0.3", (0.5, 0.75, 1.0, 1.75)),
         "delivery 8 weeks": ("smoothed, weight 0.2", (0.0, 0.25, 0.5, 0.75)),
         "half of the missed sales lost": ("smoothed, weight 0.3", (0.75, 0.75, 1.0, 1.75))}


def main(source, folder, rehearsal=False):
    first, last = (CLOSED - 13 * WEEK, CLOSED) if rehearsal else (CLOSED, LAST)
    name = "rehearsal" if rehearsal else "closed_weeks"
    out, lines, folder = {}, [], pathlib.Path(folder)

    def say(text=""):
        print(text, flush=True)
        lines.append(text)
        (folder / f"{name}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    rows = sort_rows(read_sales(source))
    sales = Sales(rows[rows["at"] < last], last)
    past = Past(sales)
    start, end = past.weeks.index(first), len(past.weeks)
    group = groups(past)
    say(f"{'Rehearsal on open weeks' if rehearsal else 'The closed weeks'}: {first:%d %B %Y} to {last - pd.Timedelta(days=1):%d %B %Y}, "
        f"{end - start} weeks, {len(past.products):,} products. The shelves are empty before, and the first order arrives on the first day.")

    decided = decide(sales, past, WEEKS)
    own = usual_miss(past, decided.said, WEEKS)
    plan, simple = decided.goal, goals(past, decided.said, own, YARDSTICK)

    say("\n1. The aim: the plan costs at least 5 % less than the best simple rule")
    say(f"   {'':<30}{'missed':>10}{'storage':>10}{'cleared':>10}{'total':>10}{'delivered':>11}{'average stock':>15}")
    for words, goal in (("the plan", plan), ("best simple rule, reserve 2", simple)):
        week = replay(past, goal, start, end)
        out[words] = dict(missed=week.missed.sum(), storage=week.storage.sum(), cleared=week.cleared.sum(), total=total(week),
                          delivered=1 - week.short.sum() / week.wanted.sum(), stock=week.stock.mean(), wanted=week.wanted.sum(),
                          weeks=(week.missed + week.storage + week.cleared).tolist())
        x = out[words]
        say(f"   {words:<30}" + "".join(f"{x[k]:>10,.0f}" for k in ("missed", "storage", "cleared", "total"))
            + f"{x['delivered']:>11.1%}{x['stock']:>15,.0f}")
    ours, theirs = out["the plan"], out["best simple rule, reserve 2"]
    gap = ours["total"] / theirs["total"] - 1
    out["gap"], out["reached"] = gap, bool(gap <= -AIM)
    say(f"   The plan costs {gap:+.1%}. The aim of -5 % is {'reached' if out['reached'] else 'missed'}.")
    say("   Difference in each week: " + " ".join(f"{a - b:+,.0f}" for a, b in zip(ours["weeks"], theirs["weeks"], strict=True)))
    difference = by_product(past, plan, start, end) - by_product(past, simple, start, end)
    n = len(difference)
    drawn = np.random.default_rng(1).multinomial(n, np.full(n, 1 / n), DRAWS).astype(np.float32) @ difference.astype(np.float32)
    out["luck"] = [float(difference.sum()), *(float(x) for x in np.quantile(drawn, [0.025, 0.975])), float((drawn < 0).mean())]
    say("   With the products drawn again 5,000 times: {:+,.0f} pounds, 95 of 100 between {:+,.0f} and {:+,.0f}".format(*out["luck"][:3]))

    say("\n2. The 80 % range: right in 75 to 85 of 100 cases, and in 70 to 90 for slow, medium and fast products")
    out["range"] = inside(past, group, decided.low, decided.high, start, end)
    for g, x in out["range"].items():
        say(f"   {g:<8}{x[0]:>7.1%} of {x[3]:>6,} forecasts, width {x[1]:.2f} of the sales")

    say("\n3. The groups again. Was the choice of the open weeks right? Cost in each group")
    learnt = learnt_miss(Seen(sales, past, WEEKS), decided.said, own)
    plain, season = Seen(sales, past, WEEKS), WithSeason(sales, past, WEEKS)
    said = {"best simple rule": decided.said, "model": modelled(plain, decided.said), "model with season": modelled(season, decided.said)}
    said["model and rule"] = (said["model"] + decided.said) / 2
    miss = {k: usual_miss(past, s, WEEKS) for k, s in said.items()}
    plans = {"the plan": plan}
    for k, (_, four) in CHOSEN.items():
        plans[f"{k}, four reserves"] = goals(past, said[k], miss[k] * np.array(four)[group], 1)
    levels = [goals(past, modelled(plain, decided.said, level=q), own, 0) for q in LEVELS]
    plans["direct, a level for each group"] = np.choose(group, levels)
    plans["learnt reserve for all products"] = goals(past, decided.said, np.sqrt(own * learnt) * np.array(LEARNT)[group], 1)
    say(f"   {'':<36}" + "".join(f"{g:>10}" for g in (*GROUPS, "total")))
    out["groups"] = {}
    for k, goal in plans.items():
        each = by_group(past, goal, group, start, end)
        out["groups"][k] = each.tolist()
        say(f"   {k:<36}" + "".join(f"{x:>10,.0f}" for x in (*each, each.sum())))
    for g, words in enumerate(GROUPS):
        cheapest = min(out["groups"], key=lambda k: out["groups"][k][g])
        say(f"   {words}: " + ("the choice was right" if cheapest == "the plan" else
                               f"cheaper would have been {cheapest}, by {out['groups']['the plan'][g] - out['groups'][cheapest][g]:,.0f}"))

    say("\n4. For information: everything with one reserve, and the yardstick of milestone 1")
    out["one reserve"] = {}
    habit = expected(past, RULES["same as the last period"], WEEKS)
    singles = {"last three weeks, no reserve": (habit, own, 0), **{f"{k}, one reserve": (said[k], miss[k], r) for k, (r, _) in CHOSEN.items()},
               "yardstick of milestone 1": (decided.said, usual_miss(past, decided.said, WEEKS, 26), 2.25)}
    for k, (s, usual, r) in singles.items():
        out["one reserve"][k] = total(replay(past, goals(past, s, usual, r), start, end))
        say(f"   {k:<36}{out['one reserve'][k]:>10,.0f}")
    say("   Miss of the units and how much too high (+) or low (-):")
    out["miss"] = {}
    for k, s in said.items():
        out["miss"][k] = misses(past, s, start, end)
        say(f"   {k:<36}{out['miss'][k][0]:>10.1%}{out['miss'][k][1]:>+8.1%}")

    say("\n5. Other assumptions. Rule and reserves chosen on the open weeks for each case")
    open_past = past if rehearsal else Past(Sales(rows[rows["at"] < CLOSED], CLOSED))
    begin, stop = open_past.weeks.index(pd.Timestamp("2010-09-06")), len(open_past.weeks)
    out["changes"] = []
    for words, change in CHANGES:
        assume = replace(Assumptions(), **change)
        rule, four = OTHER.get(words, (RULE, RESERVES))
        reserve, _ = best_reserve(open_past, RULES[rule], begin, stop, assume)
        s = expected(past, RULES[rule], assume.span)
        a = total(replay(past, goals(past, s, usual_miss(past, s, assume.span), reserve), start, end, assume))
        b = total(replay(past, decide(sales, past, assume.span, reserves=four).goal, start, end, assume))
        s = expected(past, RULES["same as the last period"], assume.span)
        c = total(replay(past, goals(past, s, s * 0, 0), start, end, assume))
        out["changes"].append((words, c, rule, reserve, a, b))
        say(f"   {words:<32}{'no reserve':>12}{c:>10,.0f}   {rule + f', reserve {reserve:g}':<40}{a:>10,.0f}   the plan{b:>10,.0f}{b / a - 1:>+8.1%}")
    (folder / f"{name}.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")


if __name__ == "__main__":
    main(*[x for x in sys.argv[1:] if x != "--rehearsal"], rehearsal="--rehearsal" in sys.argv)
