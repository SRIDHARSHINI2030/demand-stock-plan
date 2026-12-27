import pandas as pd

from planner.known import SHUT, Sales
from tests.small import morning, shop


def units(sales, t):
    return sales.known(t)[0].tolist()


def test_a_later_cancellation_corrects_the_week_of_the_order():
    sales = Sales(shop((0, "10001", 10), (1, "10001", 4), (3, "10001", -10, "1", "C1")), morning(5))
    assert units(sales, 3) == [10, 4, 0]
    assert units(sales, 4) == [0, 4, 0, 0]


def test_the_need_of_a_week_keeps_orders_that_were_cancelled_later():
    sales = Sales(shop((0, "10001", 10), (0, "10001", 7), (0, "10001", -7, "1", "C1"), (2, "10001", -10, "1", "C2")), morning(4))
    assert sales.need()[0].tolist() == [10, 0, 0, 0]


def test_the_exact_order_is_taken_before_the_latest():
    sales = Sales(shop((0, "10001", 5), (1, "10001", 12), (2, "10001", -5, "1", "C1")), morning(4))
    assert units(sales, 4) == [0, 12, 0, 0]


def test_a_cancellation_can_take_back_several_orders():
    sales = Sales(shop((0, "10001", 5), (1, "10001", 6), (2, "10001", -9, "1", "C1")), morning(3))
    assert units(sales, 3) == [2, 0, 0]


def test_a_cancellation_without_an_order_is_counted_and_left_out():
    sales = Sales(shop((0, "10001", 5), (1, "10001", -3, "2", "C1"), (2, "10001", -8, "1", "C2")), morning(3))
    assert units(sales, 3) == [0, 0, 0]
    assert sales.cancelled_without_order == 3 + 3


def test_the_two_weeks_without_business_are_not_in_the_calendar():
    sales = Sales(shop((0, "10001", 5)), "2011-02-07")
    assert not set(SHUT) & set(sales.weeks)
    assert pd.Timestamp("2010-12-20") in sales.weeks and pd.Timestamp("2011-01-03") in sales.weeks
