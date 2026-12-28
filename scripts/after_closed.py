"""After the one run on the closed weeks: the same cost worked out a second way, and why the plan gained so little. Changes nothing.

python -m scripts.after_closed data/online+retail+ii.zip logs

Takes about 10 minutes.
"""
import pathlib
import sys
from datetime import date

import numpy as np

from planner.bench import Past, costs, goals, replay, total, usual_miss
from planner.decide import decide
from planner.groups import GROUPS, groups
from planner.known import Sales
from planner.reading import read_sales, sort_rows
from scripts.closed_weeks import CHOSEN, LAST, YARDSTICK
from scripts.compare import WEEKS
from scripts.yardstick import CLOSED, FROM
from tests import plain

KINDS = ("missed", "storage", "cleared")
QUARTER = 13


def main(source, folder):
    lines, folder = [], pathlib.Path(folder)

    def say(text=""):
        print(text, flush=True)
        lines.append(text)
        (folder / "after_closed.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    rows = sort_rows(read_sales(source))

    def bench(until):
        sales = Sales(rows[rows["at"] < until], until)
        past = Past(sales)
        decided = decide(sales, past, WEEKS)
        return past, decided, goals(past, decided.said, usual_miss(past, decided.said, WEEKS), YARDSTICK)

    say("1. The simple rule in the closed weeks, worked out with tests/plain.py")
    for words, reserve in (("one reserve of 2", YARDSTICK), ("four reserves", CHOSEN["best simple rule"][1])):
        found = plain.costs(rows, LAST.date(), date(2011, 9, 5), 0.4, reserve)
        say(f"   {words:<20}" + "".join(f"{k} {x:>12,.2f}   " for k, x in zip(KINDS, found, strict=True)) + f"total {sum(found):>12,.2f}")

    say("\n2. Every stretch of 13 open weeks, shelves empty before: plan, simple rule with reserve 2, difference")
    past, decided, simple = bench(CLOSED)
    gains = []
    for s in range(past.weeks.index(FROM), len(past.weeks) - QUARTER + 1):
        ours, theirs = (total(replay(past, goal, s, s + QUARTER)) for goal in (decided.goal, simple))
        gains.append(ours / theirs - 1)
        say(f"   from {past.weeks[s]:%d %b %Y}{ours:>10,.0f}{theirs:>10,.0f}{gains[-1]:>+8.1%}")
    say(f"   {len(gains)} stretches: {min(gains):+.1%} to {max(gains):+.1%}, middle {np.median(gains):+.1%}, "
        f"{sum(x <= -0.05 for x in gains)} reach -5 %")

    say("\n3. The closed weeks: the plan less the simple rule, in pounds")
    past, decided, simple = bench(LAST)
    group, s = groups(past), past.weeks.index(CLOSED)
    end = len(past.weeks)
    ours, theirs = costs(past, decided.goal, s, end), costs(past, simple, s, end)
    parts = {k: ours[k] - theirs[k] for k in KINDS}
    say(f"   {'':<8}" + "".join(f"{k:>10}" for k in (*KINDS, "together")))
    for g, name in enumerate(GROUPS):
        each = [parts[k][group[:, s:end] == g].sum() for k in KINDS]
        say(f"   {name:<8}" + "".join(f"{x:>+10,.0f}" for x in (*each, sum(each))))
    dearer = sum(parts.values()).sum(1)
    names = rows[rows["use"] == "sale"].groupby("code")["name"].agg(lambda x: x.mode().iat[0])
    say("   Where the plan was dearest. Units a week in the 13 weeks before and in the closed weeks:")
    for i in np.argsort(-dearer)[:8]:
        before, now = past.need[i, s - QUARTER:s].mean(), past.need[i, s:end].mean()
        code = past.products[i]
        say(f"   {code:<8}{names[code]:<36}{GROUPS[group[i, s]]:<8}{before:>7.1f}{now:>8.1f}{dearer[i]:>+8,.0f}")
    grown = past.need[:, s:end].sum() / past.need[:, s - QUARTER:s].sum() - 1
    say(f"   Units of the whole shop, closed weeks against the 13 weeks before: {grown:+.0%}")


if __name__ == "__main__":
    main(*sys.argv[1:])
