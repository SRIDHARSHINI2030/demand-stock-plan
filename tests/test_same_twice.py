"""The bench against the plain second calculation."""
from datetime import date

import numpy as np
import pytest

from planner.bench import Assumptions, Past, expected, goals, replay, usual_miss
from planner.groups import groups
from planner.rules import RULES
from tests.plain import costs


@pytest.mark.parametrize("name, plain, reserve, delivery", [
    ("same as the last period", "last", 0.0, 2),
    ("same as the last period", "last", 1.75, 2),
    ("average of 13 weeks", 13, 2.5, 2),
    ("smoothed, weight 0.3", 0.3, 2.5, 2),
    ("smoothed, weight 0.4", 0.4, 2.0, 2),
    ("smoothed, weight 0.4", 0.4, (1.25, 0.75, 1.75, 2.25), 2),
    ("average of 6 weeks", 6, 1.5, 4),
])
def test_both_calculations_give_the_same_pounds(rows, sales, name, plain, reserve, delivery):
    assume = Assumptions(delivery=delivery)
    past = Past(sales)
    start = [w.date() for w in past.weeks].index(date(2010, 9, 6))
    said = expected(past, RULES[name], assume.span)
    times = reserve if isinstance(reserve, float) else np.array(reserve)[groups(past)]
    goal = goals(past, said, usual_miss(past, said, assume.span) * times, 1)
    weekly = replay(past, goal, start, len(past.weeks), assume)
    ours = weekly[["missed", "storage", "cleared"]].sum().tolist()
    second = costs(rows, date(2011, 9, 5), date(2010, 9, 6), plain, reserve, delivery=delivery)
    print(f"\n{name}, reserve {reserve}, delivery {delivery} weeks: {sum(ours):,.2f} and {sum(second):,.2f}")
    assert ours == pytest.approx(second, abs=0.005)
