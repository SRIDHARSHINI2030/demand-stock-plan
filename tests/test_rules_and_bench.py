"""Small examples worked out on paper."""
import numpy as np
import pandas as pd
import pytest

from planner.bench import Assumptions, Past, expected, goals, replay, usual_miss
from planner.known import Sales
from planner.rules import RULES
from tests.small import morning, shop

NOTHING = np.nan


def ask(name, history, coming=3):
    weeks = list(pd.date_range("2010-02-01", periods=len(history) + coming, freq="7D"))
    return RULES[name](np.array([history], float), weeks[:len(history)], weeks[len(history):])[0]


@pytest.mark.parametrize("name, history, answer", [
    ("same as the last period", [9, 1, 2, 3], 6),
    ("same as the last period", [9, 1, 2, NOTHING], 12),      # the last three weeks that count are 9, 1 and 2
    ("same as the last period", [NOTHING, NOTHING, 4], 12),   # one week known, so three weeks like it
    ("average of 6 weeks", [100, 6, 6, 6, 12, 12, 12], 27),   # 54 / 6 = 9 a week
    ("same weeks a year ago", [4, 5, 6], 15),                 # no last year, so the last period
    ("smoothed, weight 0.1", [10, 20, NOTHING, 10], 32.7),    # 10, 11, 11, 10.9
])
def test_rules(name, history, answer):
    assert ask(name, history) == pytest.approx(answer)


def test_a_rule_knows_nothing_about_a_product_without_a_past():
    assert all(np.isnan(ask(name, [NOTHING] * 5)) for name in RULES)


def test_same_weeks_a_year_ago_finds_the_right_weeks():
    history = np.arange(60.0)          # the coming weeks 60, 61, 62 were weeks 8, 9, 10 a year ago
    assert ask("same weeks a year ago", history) == 27


def test_the_cost_of_a_small_shop():
    """One product at 2.00 pounds, 10 units a week. The goal is always 25, so the first order covers two weeks and a half."""
    past = Past(Sales(shop(*[(w, "10001", 10) for w in range(10)]), morning(10)))
    goal = np.full((1, 11), 25.0)
    weekly = replay(past, goal, 5, 9)
    # Order in week 3: 25, there in week 5. Week 4: nothing. Week 5: 25 on hand, 15 left after sales, order 0 before them.
    # Week 6: 15 on hand, order 10. Week 7: 5 on hand, 5 missed, order 10. Week 8: 10 arrive, all sold, order 5.
    assert weekly.missed.tolist() == [0, 0, 5 * 2.0 * 0.5, 0]
    assert weekly.storage.tolist() == pytest.approx([15 * 0.25 / 52, 5 * 0.25 / 52, 0, 0])
    assert weekly.ordered.tolist() == [0, 10, 10, 5]
    assert weekly.cleared.tolist() == [0, 0, 0, 0]


def one_that_stopped():
    """One product sold in week 0 only, another one every week."""
    past = Past(Sales(shop((0, "10001", 10), *[(w, "10002", 1) for w in range(40)]), morning(40)))
    goal = np.zeros((2, 41))
    goal[0, 1:5] = 8
    return past, goal


def test_stock_is_cleared_after_26_weeks_without_a_sale():
    past, goal = one_that_stopped()
    cleared = replay(past, goal, 3, 40).cleared
    assert cleared[25] == cleared.sum() == 8 * 1.0 * 0.5


def test_what_is_left_at_the_end_is_booked_as_a_loss():
    past, goal = one_that_stopped()
    cleared = replay(past, goal, 3, 20).cleared
    # The last 26 weeks took 10 units, so 8 are not too many. Seen from week 28, they took none.
    assert cleared.sum() == 0
    assert replay(past, goal, 3, 28).cleared.tolist()[-1] == 8 * 1.0 * 0.5


def test_other_assumptions_change_the_cost_as_expected():
    past = Past(Sales(shop(*[(w, "10001", 10) for w in range(10)]), morning(10)))
    goal = np.full((1, 11), 5.0)
    plain = replay(past, goal, 5, 9).missed.sum()
    assert replay(past, goal, 5, 9, Assumptions(lost=0.5)).missed.sum() == plain / 2
    assert replay(past, goal, 5, 9, Assumptions(margin=0.6)).missed.sum() == pytest.approx(plain * 1.2)


def test_the_usual_miss_is_the_root_mean_square_of_finished_forecasts():
    units = [10, 10, 10, 13, 10, 10, 10, 10, 10, 10]
    past = Past(Sales(shop(*[(w, "10001", u) for w, u in enumerate(units)]), morning(10)))
    said = expected(past, RULES["same as the last period"], 1)
    # From week 2 on: always 10 said, except 13 for week 4. Misses 0, 0, 3, -3, 0, 0 by Monday 7.
    assert usual_miss(past, said, 1)[0, 7] == pytest.approx(np.sqrt(18 / 6))
    assert goals(past, said, usual_miss(past, said, 1), 2)[0, 7] == np.ceil(10 + 2 * np.sqrt(3))
