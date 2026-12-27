"""Measures the simple rules on the open weeks. The best of them is what a model has to beat.

python -m scripts.yardstick data/online+retail+ii.zip logs

The rows from 5 September 2011 on are dropped right after the file is counted. They stay closed until the final run.
"""
import json
import pathlib
import sys
from dataclasses import replace

import numpy as np
import pandas as pd

from planner.bench import SPAN, Assumptions, Past, best_reserve, expected, goals, replay, total, usual_miss
from planner.known import Sales
from planner.reading import account, read_sales, sort_rows
from planner.rules import RULES

CLOSED = pd.Timestamp("2011-09-05")
FROM = pd.Timestamp("2010-09-06")
BASE = Assumptions()
CHANGES = [("as assumed", {}), ("margin 40 %", dict(margin=0.4)), ("margin 60 %", dict(margin=0.6)),
           ("storage 15 % a year", dict(storage=0.15)), ("storage 35 % a year", dict(storage=0.35)),
           ("delivery 1 week", dict(delivery=1)), ("delivery 4 weeks", dict(delivery=4)), ("delivery 8 weeks", dict(delivery=8)),
           ("half of the missed sales lost", dict(lost=0.5))]


def run(past, name, reserve, start, end, assume=BASE):
    said = expected(past, RULES[name], assume.span)
    return said, replay(past, goals(past, said, usual_miss(past, said, assume.span), reserve), start, end, assume)


def forecast_miss(past, said, start, span):
    """Miss for the next weeks as a share of the units sold, and how much too high (+) or too low (-) on the whole."""
    real, guess = [], []
    for t in range(start, len(past.weeks) - span + 1):
        selling = past.need[:, max(0, t - SPAN):t].any(1) & ~np.isnan(said[:, t])
        real.append(past.need[selling, t:t + span].sum(1))
        guess.append(said[selling, t])
    real, guess = np.concatenate(real), np.concatenate(guess)
    return np.abs(real - guess).sum() / real.sum(), (guess - real).sum() / real.sum(), len(real)


def fill_gaps(past, sales):
    """The other extreme: in suspicious weeks people would have bought as much as usual."""
    marks = past.marks[-1]
    need = past.need.copy()
    for i, j in zip(*np.nonzero(marks)):
        first = j
        while marks[i, first - 1]:
            first -= 1
        need[i, j] = past.need[i, first - SPAN:first].mean()
    return need, int(marks.sum())


def main(source, folder):
    out, lines, folder = {}, [], pathlib.Path(folder)

    def say(text=""):
        print(text)
        lines.append(text)

    rows = sort_rows(read_sales(source))
    say(f"{'Use of the rows':<28}{'rows':>12}{'units':>14}{'pounds':>18}")
    kinds = account(rows)
    for use, count, units, value in [*kinds, ("whole file", *(sum(x) for x in list(zip(*kinds))[1:]))]:
        say(f"{use:<28}{count:>12,}{units:>14,}{value:>18,.2f}")
    out["account"] = [(u, c, n, float(v)) for u, c, n, v in kinds]
    (folder / "yardstick_rows.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    lines.clear()

    sales = Sales(rows[rows["at"] < CLOSED], CLOSED)
    past = Past(sales)
    start, end = past.weeks.index(FROM), len(past.weeks)
    last_day, large = CLOSED - pd.Timedelta(days=1), sales.line_large
    say(f"Open weeks {past.weeks[0]:%d %B %Y} to {last_day:%d %B %Y}: {len(past.products):,} products, {len(sales.lines):,} order lines")
    say(f"{int(large.sum()):,} order lines are very large, {sales.line_units[large].sum() / sales.line_units.sum():.1%} of the units")
    say(f"{len(sales.part_line):,} parts of orders were cancelled")
    say(f"{sales.cancelled_without_order:,} cancelled units have no order in the file")
    say(f"{int(past.marks[-1].sum()):,} product weeks are marked as a possibly empty shelf")
    say(f"\nCost from {FROM:%d %B %Y} to {last_day:%d %B %Y}. Ordinary demand, order every Monday, delivery {BASE.delivery} weeks,")
    say(f"margin {BASE.margin:.0%}, storage {BASE.storage:.0%} a year, missed sales lost. The reserve is a multiple of the usual miss of the rule.\n")
    say(f"{'rule':<28}{'reserve':>8}{'missed':>12}{'storage':>10}{'cleared':>10}{'total':>12}"
        f"{'delivered':>11}{'stock':>10}{'miss':>8}{'too high':>10}")
    out["rules"], weekly = [], {}
    for name in RULES:
        reserve, _ = best_reserve(past, RULES[name], start, end)
        for r in (0.0, reserve):
            said, week = run(past, name, r, start, end)
            miss, lean, count = forecast_miss(past, said, start, BASE.span)
            row = dict(rule=name, reserve=r, missed=week.missed.sum(), storage=week.storage.sum(), cleared=week.cleared.sum(), total=total(week),
                       delivered=1 - week.short.sum() / week.wanted.sum(), stock=week.stock.mean(), miss=miss, lean=lean, forecasts=count)
            out["rules"].append(row)
            say(f"{name:<28}{r:>8.2f}{row['missed']:>12,.0f}{row['storage']:>10,.0f}{row['cleared']:>10,.0f}{row['total']:>12,.0f}{row['delivered']:>11.1%}"
                f"{row['stock']:>10,.0f}{miss:>8.1%}{lean:>+10.1%}")
        weekly[name] = week
    chosen = min((r for r in out["rules"] if r["reserve"]), key=lambda r: r["total"])
    out["best"] = chosen
    say(f"\nBest simple rule: {chosen['rule']}, reserve {chosen['reserve']:.2f}, {chosen['total']:,.0f} pounds.")
    say(f"5 % less is {chosen['total'] * 0.95:,.0f}.")

    say("\nHow much of that is hindsight? The reserve chosen on one half of the weeks, used on the other half:")
    middle = (start + end) // 2
    out["halves"] = []
    for a, b in (((start, middle), (middle, end)), ((middle, end), (start, middle))):
        for name in dict.fromkeys(["same as the last period", chosen["rule"]]):
            learnt, _ = best_reserve(past, RULES[name], *a)
            _, costs = best_reserve(past, RULES[name], *b)
            real = total(run(past, name, learnt, *b)[1])
            out["halves"].append((name, learnt, real, min(costs)))
            say(f"  {name}: {learnt:.2f} learnt from {past.weeks[a[0]]:%b %Y} to {past.weeks[a[1] - 1]:%b %Y}. "
                f"Other half {real:,.0f}, with hindsight {min(costs):,.0f} ({real / min(costs) - 1:+.1%})")

    say(f"\n{'if this changes':<32}{'last period, no reserve':>24}{'best simple rule':>18}   which one")
    out["changes"] = []
    for words, change in CHANGES:
        assume = replace(BASE, **change)
        plain = total(run(past, "same as the last period", 0, start, end, assume)[1])
        low, name, reserve = min((min(c), n, r) for n, (r, c) in ((n, best_reserve(past, RULES[n], start, end, assume)) for n in RULES))
        out["changes"].append((words, plain, low, name, reserve))
        say(f"{words:<32}{plain:>24,.0f}{low:>18,.0f}   {name}, reserve {reserve:.2f}")

    say("\nWhat the weeks with a possibly empty shelf change, best simple rule:")
    unmarked = Past(sales, use_marks=False)
    r, costs = best_reserve(unmarked, RULES[chosen["rule"]], start, end)
    out["without_marks"] = min(costs)
    say(f"  weeks learned as zero          {min(costs):>10,.0f}   reserve {r:.2f}")
    say(f"  weeks left out                 {chosen['total']:>10,.0f}   reserve {chosen['reserve']:.2f}")
    recorded = past.need
    past.need, count = fill_gaps(past, sales)
    said = expected(past, RULES[chosen["rule"]], BASE.span)
    filled = total(replay(past, goals(past, said, usual_miss(past, said, BASE.span), chosen["reserve"]), start, end))
    past.need = recorded
    out["if_wanted"] = filled
    say(f"  and if as much as usual had been wanted in these {count:,} product weeks, the same rule would cost {filled:,.0f}")

    (folder / "yardstick.txt").write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
    (folder / "yardstick.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    weeks = pd.concat(weekly, names=["rule"]).reset_index(level=0)
    weeks.to_csv(folder / "yardstick_weeks.csv", index=False, float_format="%.2f")


if __name__ == "__main__":
    main(*sys.argv[1:])
