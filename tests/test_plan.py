"""The list of a Monday: the same orders as in the test bench, and reasons that add up (criterion 11)."""
import numpy as np
import pandas as pd
import pytest

from planner.bench import Assumptions, Past
from planner.decide import decide
from planner.known import WEEK, Sales
from planner.plan import large_orders, plan
from scripts.demo_files import generated_stock
from tests.future import CLOSED
from tests.small import morning, shop

TEN = [pd.Timestamp(d) for d in ("2010-10-11", "2010-11-15", "2010-12-13", "2011-01-10", "2011-02-14",
                                 "2011-04-04", "2011-05-16", "2011-06-27", "2011-08-01", "2011-08-29")]


@pytest.mark.parametrize("monday", TEN, ids=lambda d: str(d.date()))
def test_the_list_is_what_the_bench_would_order_and_every_line_adds_up(rows, sales, monday):
    known = Sales(rows, monday)
    stock = generated_stock(known)
    day, until, lines = plan(known, stock)
    # The shop is shut in the week of 27 December, so an order from 13 December has to last a week longer.
    assert day == monday and until == monday + (4 if monday == pd.Timestamp("2010-12-13") else 3) * WEEK

    past, t = Past(sales), sales.weeks.index(monday)
    whole = decide(sales, past, Assumptions().span, [t])
    bench = pd.DataFrame(dict(goal=whole.goal[:, t], low=whole.low[:, t], high=whole.high[:, t]), past.products)
    bench = bench.loc[lines["product"]].reset_index(drop=True)
    for end in ("low", "high"):
        assert (bench[end].where(bench.goal > 0).fillna(-1) == lines[end].astype(float).fillna(-1)).all()
    bench = bench.goal - lines.in_stock - lines.on_the_way
    assert (lines.suggested == np.maximum(bench, 0)).all()

    for line in lines.itertuples():
        assert line.goal == line.need + line.reserve and line.reserve >= 0
        assert line.suggested == max(line.need + line.reserve - line.in_stock - line.on_the_way, 0)
        assert line.why and (line.goal == 0 or line.low is pd.NA or 0 <= line.low <= line.need <= line.high)
    print(f"\n{monday:%d %B %Y}: {len(lines):,} lines, {(lines.suggested > 0).sum():,} to order, all the same as in the bench")


def small_plan(orders, week, stock):
    counted = pd.DataFrame(stock, columns=["product", "in_stock", "on_the_way"])
    return plan(Sales(shop(*orders), morning(week)), counted)[2].set_index("product")


def test_the_reasons():
    orders = [(w, "10001", 10) for w in range(40)]                              # sells 10 a week
    orders += [(w, "10002", 10) for w in range(40)]                             # the same, but not counted
    orders += [(w, "10003", 10) for w in range(40) if w not in (36, 37)]        # two weeks without a sale
    orders += [(w, "10004", 10) for w in range(38, 40)]                         # new
    orders += [(0, "10005", 10)]                                                # sold once, long ago
    orders += [(w, "10006", 10) for w in range(40)]                             # plenty on the shelf
    orders += [(37, "10007", 10, "9"), (39, "10007", -10, "9", "C1")]           # the only order was cancelled two weeks later
    lines = small_plan(orders, 40, [("10001", 5, 0), ("10003", 25, 0), ("10004", 0, 0), ("10005", 7, 0), ("10006", 500, 0)])
    assert lines.why["10001"] == "Stock for less than a week"
    assert lines.why["10002"] == "Not in the stock count, so counted as 0. Please check"
    assert lines.why["10003"] == "Stock for about 2 weeks. Nothing sold from 11 October to 24 October, the shelf may have been empty"
    assert lines.why["10004"] == "Nothing in stock. New since the week of 25 October, reserve taken from other products"
    assert lines.why["10005"] == "No ordinary sale in the last 26 weeks"
    assert lines.why["10006"] == "Enough until 29 November"
    assert lines.why["10007"] == "Every order so far was cancelled"
    # 10003, medium: the first week without a sale was a miss of 10. The next three forecasts had a possibly empty shelf in them and
    # do not count, so 34 are left: the usual miss is 10 / root of 34 = 1.715, and the reserve 1.75 x 1.715, rounded up to 4.
    # 10004, new: borrows 1.715 / 120 from the four others that sell, 30 x 0.0143 x 1.25 = 0.5, rounded up to 1.
    assert lines.group.to_dict() == {p: "medium" for p in lines.index} | {"10004": "new", "10005": "slow", "10007": "new"}
    assert lines.suggested.to_dict() == {"10001": 25, "10002": 30, "10003": 9, "10004": 31, "10005": 0, "10006": 0, "10007": 0}
    assert not lines.counted["10002"] and lines.counted["10001"]


def test_large_orders_of_the_last_week_are_listed_without_what_was_taken_back():
    orders = [(w, "10001", 10) for w in range(12)]
    orders += [(w, "10002", 10) for w in range(12)]
    orders += [(9, "10001", 400, "7"), (10, "10001", 500, "7"), (10, "10002", 600, "8"), (11, "10002", 700, "8")]
    orders += [(11, "10001", 300, "7", "501"), (11, "10001", -50, "7", "C1"), (11, "10001", 200, "8", "502")]
    large = large_orders(Sales(shop(*orders), morning(12))).set_index(["product", "customer"])
    # Customer 7 took 250 in the end and had two very large orders of this product before, the last one in week 10.
    assert large.loc[("10001", "7")].to_dict() == dict(invoice="501", units=250, usual=10, before=2, again=2, last=morning(10))
    first = large.loc[("10001", "8")]
    assert (first.units, first.before, first.again) == (200, 1, 0) and pd.isna(first["last"])
    assert large.loc[("10002", "8"), "again"] == 1 and len(large) == 3


def test_the_last_day_of_the_open_weeks(rows):
    assert rows["at"].max() < CLOSED
