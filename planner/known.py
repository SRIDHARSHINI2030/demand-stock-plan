"""What the shop knew on a given Monday.

Every sale and every cancellation carries the week in which it became known. The only way to look at the past is
Sales.known(monday), and it leaves out whatever came later. A cancellation takes the units away from the week of the
sale, but only for Mondays after the day it came.
"""
from collections import defaultdict

import numpy as np
import pandas as pd

from planner.reading import CANCELLATION, SALE

WEEK = pd.Timedelta(days=7)
# The shop did not sell anything in these weeks. A shop knows its own holidays in advance.
SHUT = tuple(pd.to_datetime(["2009-12-28", "2010-12-27"]))
STEADY_SPAN = 26


def following(week, shut=SHUT):
    """The next week in which the shop sells."""
    week += WEEK
    while week in shut:
        week += WEEK
    return week


def monday_of(when):
    return when.dt.normalize() - pd.to_timedelta(when.dt.day_of_week, unit="D")


def match_cancellations(lines, cancelled):
    """Finds the order line that each cancellation takes back: same customer, same product, already ordered.

    A line with exactly the same number of units comes first, then the latest one with enough left. If no single line
    is large enough, the units are taken from the latest lines one after the other. The value is not compared, because
    some cancellations were booked at another price. Returns the parts, and the units for which no order was found.
    """
    left = lines.units.to_dict()
    at = lines["at"].to_dict()
    earlier = defaultdict(list)
    for line in lines[lines.customer != ""].sort_values("at", kind="stable").itertuples():
        earlier[line.customer, line.product].append(line.Index)
    parts, without = [], 0
    for back in cancelled.sort_values("at", kind="stable").itertuples():
        units = -back.units
        orders = [i for i in earlier.get((back.customer, back.product), []) if at[i] <= back.at and left[i] > 0]
        fits = [i for i in orders if left[i] == units] or [i for i in orders if left[i] >= units]
        for i in fits[-1:] or reversed(orders):
            taken = min(units, left[i])
            left[i] -= taken
            units -= taken
            parts.append((i, taken, back.week))
            if not units:
                break
        without += units
    return parts, without


class Sales:
    """Sales by product and week, seen from every Monday up to `until`.

    An order line is very large from `large` units and `times` the usual week of the product. This is decided once, on
    the Monday of its week, from the weeks before.

    `shut` holds the weeks in which the shop does not sell. `since` starts the calendar earlier than the first sale, to look
    at a few products with the weeks of the whole shop. `shelf` holds what the buyer said about weeks without a sale: product,
    first week of the gap, the Monday from which the answer counts, and whether the shelf was empty.
    """

    def __init__(self, rows, until, large=100, times=4, shut=SHUT, since=None, shelf=()):
        until = pd.Timestamp(until)
        rows = rows[(rows["at"] < until) & rows.use.isin([SALE, CANCELLATION])]
        rows = rows.assign(week=monday_of(rows["at"]))
        sold = rows[rows.use == SALE]
        first = since if since is not None else min(sold.week.min(), until - WEEK)
        self.shut, self.shelf = frozenset(shut), tuple(shelf)
        self.weeks = [w for w in pd.date_range(first, until - WEEK, freq="7D") if w not in self.shut]
        self.products = sorted(sold["product"].unique())
        product_of = {p: i for i, p in enumerate(self.products)}
        week_of = {w: j for j, w in enumerate(self.weeks)}
        self.shape = len(self.products), len(self.weeks)

        lines = sold.assign(value=sold.units * sold.price).groupby(["invoice", "product", "week"], as_index=False, sort=False).agg(
            units=("units", "sum"), value=("value", "sum"), at=("at", "min"), customer=("customer", "first"))
        parts, self.cancelled_without_order = match_cancellations(lines, rows[rows.use == CANCELLATION])
        self.lines = lines
        self.line_product = lines["product"].map(product_of).to_numpy()
        self.line_week = lines.week.map(week_of).to_numpy()
        self.line_units = lines.units.to_numpy(float)
        self.part_line = np.array([p[0] for p in parts], int)
        self.part_units = np.array([p[1] for p in parts], float)
        self.part_week = np.array([week_of[p[2]] for p in parts], int)

        self.line_large = np.zeros(len(lines), bool)
        for t in range(8, len(self.weeks)):
            usual = np.median(self.known(t)[:, -STEADY_SPAN:], axis=1)
            now = np.flatnonzero(self.line_week == t)
            units = self.line_units[now]
            self.line_large[now] = (units >= large) & (units >= times * usual[self.line_product[now]])

    def known(self, t, ordinary=False):
        """Units by product and week, for the weeks before Monday number t, as known on that Monday."""
        lines = self.line_week < t
        parts = self.part_week < t
        if ordinary:
            lines = lines & ~self.line_large
            parts = parts & ~self.line_large[self.part_line]
        taken_from = self.part_line[parts]
        cell = np.concatenate([self.line_product[lines] * t + self.line_week[lines],
                               self.line_product[taken_from] * t + self.line_week[taken_from]])
        units = np.concatenate([self.line_units[lines], -self.part_units[parts]])
        return np.bincount(cell, units, self.shape[0] * t).reshape(self.shape[0], t)

    def need(self):
        """Ordinary units wanted in each week: ordered in it, less what was cancelled before the next Monday."""
        return np.column_stack([self.known(t + 1, ordinary=True)[:, t] for t in range(self.shape[1])])

    def orders(self):
        """Number of ordinary order lines, by product and week."""
        ordinary = ~self.line_large
        cell = self.line_product[ordinary] * self.shape[1] + self.line_week[ordinary]
        return np.bincount(cell, minlength=self.shape[0] * self.shape[1]).reshape(self.shape)

    def prices(self, t=None):
        """Average price of the ordinary order lines, one for each product. With t, only of the weeks before Monday number t."""
        ordinary = ~self.line_large
        if t is not None:
            ordinary = ordinary & (self.line_week < t)
        units = np.bincount(self.line_product[ordinary], self.line_units[ordinary], self.shape[0])
        value = np.bincount(self.line_product[ordinary], self.lines.value.to_numpy()[ordinary], self.shape[0])
        return np.divide(value, units, out=np.zeros(self.shape[0]), where=units > 0)
