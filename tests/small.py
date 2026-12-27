"""Builds a small shop by hand for tests in which every number can be checked on paper."""
import pandas as pd

from planner.reading import sort_rows

FIRST = pd.Timestamp("2010-02-01")   # a Monday


def shop(*orders):
    """Each order: week number, product, units, and if needed customer, invoice and price."""
    rows = []
    for n, (week, product, units, *more) in enumerate(orders):
        customer, invoice, price = (list(more) + [None] * 3)[:3]
        rows.append(dict(sheet="A", line=n + 2, invoice=invoice or str(100000 + n), code=product, name="", units=units,
                         at=FIRST + pd.Timedelta(days=7 * week + 1, minutes=n), price=2.0 if price is None else price,
                         customer=customer or "1", country="United Kingdom"))
    return sort_rows(pd.DataFrame(rows))


def morning(week):
    return FIRST + pd.Timedelta(days=7 * week)
