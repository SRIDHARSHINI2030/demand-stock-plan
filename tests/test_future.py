"""No decision may depend on anything that came later (criteria 2 and 3)."""
import pandas as pd
import pytest

from planner.known import Sales
from tests.future import CLOSED, decisions, differences, twenty_mondays, with_nonsense, without_future


@pytest.fixture(scope="module")
def as_built(rows, sales):
    return decisions(rows, CLOSED, twenty_mondays(sales))


@pytest.mark.parametrize("number", range(20))
def test_decisions_do_not_change_with_the_future(rows, sales, as_built, number):
    monday = twenty_mondays(sales)[number]
    made, gone = differences(as_built, decisions(without_future(rows, monday), monday, [monday]), monday)
    made, changed = differences(as_built, decisions(with_nonsense(rows, monday), CLOSED, [monday]), monday)
    print(f"\n{monday:%d %B %Y}: {made:,} decisions, {gone} differ when the future is deleted, {changed} when it is nonsense")
    assert made and gone == changed == 0


def one_week_too_far(self, t, ordinary=False):
    """The sales of the coming week are already in."""
    if t >= self.shape[1]:
        return true_known(self, t, ordinary)
    units = true_known(self, t + 1, ordinary)
    units[:, t - 1] += units[:, t]
    return units[:, :t]


def cancelled_from_the_start(self, t, ordinary=False):
    """A cancellation is taken off at once, although it came later."""
    came = self.part_week
    self.part_week = self.line_week[self.part_line]
    try:
        return true_known(self, t, ordinary)
    finally:
        self.part_week = came


true_known = Sales.known


@pytest.mark.parametrize("mistake", [one_week_too_far, cancelled_from_the_start])
def test_the_test_notices_a_mistake(rows, sales, monkeypatch, mistake):
    monkeypatch.setattr(Sales, "known", mistake)
    mondays = twenty_mondays(sales)
    wrong = decisions(rows, CLOSED, mondays)
    noticed = []
    for monday in mondays[::4]:
        deleted = differences(wrong, decisions(without_future(rows, monday), monday, [monday]), monday)[1]
        nonsense = differences(wrong, decisions(with_nonsense(rows, monday), CLOSED, [monday]), monday)[1]
        noticed.append((deleted, nonsense))
    print(f"\n{mistake.__name__}: decisions that differ on five Mondays, deleted and nonsense: {noticed}")
    assert all(deleted > 0 and nonsense > 0 for deleted, nonsense in noticed)


def test_a_cancellation_counts_from_the_day_it_came(rows, sales):
    """9,360 silver angel holders, ordered on 4 November and cancelled on 2 December 2010."""
    angels = sales.products.index("84347")
    week = sales.weeks.index(pd.Timestamp("2010-11-01"))
    seen = {str(sales.weeks[t].date()): sales.known(t)[angels, week] for t in range(week + 1, week + 7)}
    assert [seen[d] for d in ("2010-11-08", "2010-11-15", "2010-11-22", "2010-11-29")] == [9715] * 4
    assert [seen[d] for d in ("2010-12-06", "2010-12-13")] == [355] * 2


def test_a_real_monday_before_christmas_has_the_same_calendar_as_the_bench(rows):
    """The shop is shut in the week of 27 December 2010. That is known on the Mondays before."""
    for day in ("2010-12-13", "2010-12-20"):
        monday = pd.Timestamp(day)
        made, other = differences(decisions(rows, CLOSED, [monday]), decisions(without_future(rows, monday), monday, [monday]), monday)
        assert made and other == 0
