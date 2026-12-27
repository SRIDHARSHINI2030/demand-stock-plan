"""A small shop office for the tests: a store with the past sales, two people and the files of one week."""
import datetime
import io
import time

import openpyxl
import pandas as pd

from planner.known import WEEK, Sales
from planner.reading import COLUMNS, STOCK_COLUMNS
from scripts.demo_files import as_in_the_file, generated_stock

WEEK_OF = pd.Timestamp("2011-08-22")
DAY = "2011-08-29"
BUYER, OWNER = ("Priya", "buyer", "tea-towels-and-bunting"), ("Martin", "owner", "a-long-owners-password")


def workbook(head, rows, sheets=("Sheet1",)):
    book = openpyxl.Workbook()
    book.remove(book.active)
    for name in sheets:
        sheet = book.create_sheet(name)
        sheet.append(list(head))
        for row in rows:
            sheet.append(list(row))
            for cell in sheet[sheet.max_row]:
                if cell.data_type == "f":
                    cell.data_type = "s"      # text that begins with =, as a shop system would write it
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def good_files(rows):
    """The sales of the week as lists that a test can damage, and the stock count."""
    of_week = rows[(rows["at"] >= WEEK_OF) & (rows["at"] < WEEK_OF + WEEK)][list(COLUMNS.values())]
    sales = [[as_in_the_file(v) for v in r] for r in of_week.itertuples(index=False)]
    stock = generated_stock(Sales(rows, WEEK_OF + WEEK))
    return sales, [[as_in_the_file(v) for v in r] for r in stock.itertuples(index=False)]


def with_large_orders(sales):
    """Two very large orders of a known customer and one of nobody known, added to the week."""
    day = sales[-1][4]
    return [*sales, ["800001", 22423, "REGENCY CAKESTAND 3 TIER", 1900, day, 12.75, 14646, "Netherlands"],
            ["800002", 85123, "WHITE HANGING HEART", 5000, day, 2.95, 14646, "Netherlands"],
            ["800003", 22423, "REGENCY CAKESTAND 3 TIER", 1700, day, 12.75, None, "United Kingdom"]]


def files(sales, stock):
    return {"sales": ("sales.xlsx", sales), "stock": ("stock.xlsx", stock)}


def as_files(sales, stock):
    return files(workbook(COLUMNS, sales), workbook(STOCK_COLUMNS, stock))


def moved(sales, days):
    """The same rows some days earlier or later."""
    return [r[:4] + [r[4] + datetime.timedelta(days=days)] + r[5:] for r in sales]


def wait_for(client, day=DAY, seconds=240):
    for _ in range(seconds * 10):
        state = client.get(f"/mondays/{day}/state").json()["state"]
        if state != "working":
            return state
        time.sleep(0.1)
    raise AssertionError("The list was not ready in time")
