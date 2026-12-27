"""What each rule would have cost in the last year, and the reserves that fit the assumptions of the owner."""
from dataclasses import replace

import numpy as np

from planner.bench import Assumptions, Past, best_by_group, best_reserve, expected, goals, replay, total, usual_miss
from planner.decide import RULE, decide
from planner.groups import groups
from planner.rules import RULES

YEAR = 52      # weeks
LEAST = 13     # weeks. With fewer the result would be chance
HABIT = "same as the last period"
SMALLEST = (0, 5, 10, 20)     # pounds, to show what a smallest order would change
COMPARED = (HABIT, "average of 6 weeks", "average of 13 weeks", RULE)


def work_out(sales, assume=Assumptions(), kept=None):
    """The reserves for new, slow, medium and fast products, and the cost of each rule in the weeks up to the last one.

    Every rule gets the reserve that would have been best in these weeks, so all of them profit from hindsight alike. The
    first line is the habit of the buyer: order what was sold in the last weeks, without a reserve.
    """
    past = Past(sales)
    end = len(past.weeks)
    start = max(end - YEAR, assume.span + 2)
    if end - start < LEAST:
        raise ValueError(f"At least {LEAST + assume.span + 2} weeks of sales are needed")

    def line(name, said, usual, reserve):
        week = replay(past, goals(past, said, usual, reserve), start, end, assume, said)
        parts = {part: float(week[part].sum()) for part in ("missed", "storage", "cleared")}
        return dict(name=name, **parts, total=sum(parts.values()), delivered=float(1 - week.short.sum() / week.wanted.sum()),
                    stock=float(week.stock.mean()), lines=float(week.lines.mean()))

    habit = expected(past, RULES[HABIT], assume.span)
    rows = [line("What was sold in the last weeks, no reserve", habit, np.zeros(habit.shape), 0)]
    for name in COMPARED:
        said = expected(past, RULES[name], assume.span)
        reserve, _ = best_reserve(past, RULES[name], start, end, assume)
        words = "What was sold in the last weeks" if name == HABIT else name.capitalize()
        rows.append(line(f"{words}, with reserve", said, usual_miss(past, said, assume.span), reserve))
    group = groups(past)
    decided = decide(sales, past, assume.span, kept=kept)
    reserves, _ = best_by_group(past, decided.said, decided.usual, group, start, end, assume)
    rows.append(line("The plan of this tool", decided.said, decided.usual * np.array(reserves)[group], 1))
    goal, small = goals(past, decided.said, decided.usual * np.array(reserves)[group], 1), []
    for least in SMALLEST:
        week = replay(past, goal, start, end, replace(assume, smallest=least), decided.said)
        small.append(dict(least=least, total=total(week), lines=float(week.lines.mean())))
    return dict(first=str(past.weeks[start].date()), last=str(past.weeks[end - 1].date()), weeks=end - start, reserves=reserves,
                rows=rows, small=small)
