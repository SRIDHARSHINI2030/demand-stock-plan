"""Makes the two files that the buyer brings on a Monday, for a demo or a test.

python -m scripts.demo_files data/online+retail+ii.zip 2011-08-22 demo

The sales are the real rows of that week. The stock count is generated: it is what the test bench would have on the shelf
and on the way that Monday, if it had followed the best simple rule since September 2010.
"""
import pathlib
import sys

import numpy as np
import openpyxl
import pandas as pd

from planner.bench import Assumptions, Past, expected, goals, usual_miss
from planner.decide import RULE
from planner.known import WEEK, Sales
from planner.reading import COLUMNS, STOCK_COLUMNS, read_sales, sort_rows
from planner.rules import RULES

FROM = pd.Timestamp("2010-09-06")
RESERVE = 2.0      # the best single reserve for this rule, measured by scripts.yardstick


def generated_stock(sales, assume=Assumptions()):
    """Product, units on the shelf and units on the way on the Monday after the last week of `sales`."""
    past = Past(sales)
    said = expected(past, RULES[RULE], assume.span)
    goal = goals(past, said, usual_miss(past, said, assume.span), RESERVE)
    stock, coming = np.zeros(len(past.products)), [np.zeros(len(past.products)) for _ in range(assume.delivery)]
    first = next((t for t, week in enumerate(past.weeks) if week >= FROM), 1)
    for t in range(first, len(past.weeks)):
        stock = stock + coming.pop(0)
        coming.append(np.maximum(goal[:, t] - stock - sum(coming, np.zeros(len(stock))), 0))
        stock = np.maximum(stock - past.need[:, t], 0)
    # What arrives on the Monday itself is already on the shelf when it is counted.
    stock = stock + coming.pop(0)
    return pd.DataFrame(dict(product=past.products, in_stock=stock.astype(int), on_the_way=sum(coming, np.zeros(len(stock))).astype(int)))


def write(path, head, rows):
    book = openpyxl.Workbook()
    book.properties.creator = book.properties.lastModifiedBy = "Sridharshini M"
    book.active.append(head)
    for row in rows:
        book.active.append(row)
    book.save(path)


def as_in_the_file(value):
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return value.to_pydatetime() if isinstance(value, pd.Timestamp) else value


def main(source, week, folder):
    week, folder = pd.Timestamp(week), pathlib.Path(folder)
    folder.mkdir(exist_ok=True)
    rows = sort_rows(read_sales(source))
    rows = rows[rows["at"] < week + WEEK]
    of_week = rows[(rows["at"] >= week) & (rows.use != "already in another sheet")]
    of_week = of_week[list(COLUMNS.values())]
    write(folder / f"sales-{week.date()}.xlsx", list(COLUMNS), ([as_in_the_file(v) for v in r] for r in of_week.itertuples(index=False)))
    stock = generated_stock(Sales(rows, week + WEEK))
    counted = folder / f"stock-{(week + WEEK).date()}-generated.xlsx"
    write(counted, list(STOCK_COLUMNS), ([as_in_the_file(v) for v in r] for r in stock.itertuples(index=False)))
    print(f"{len(of_week):,} rows of sales and {len(stock):,} products in {folder}")


if __name__ == "__main__":
    main(*sys.argv[1:])
