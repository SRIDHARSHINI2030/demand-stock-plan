"""Cuts a small part out of the sales file for the tests that run on every push.

python -m scripts.make_sample data/online+retail+ii.zip

Keeps all rows of about 80 products, and the postage and fees of a few weeks. Rows from 5 September 2011 on are left
out, because those weeks stay closed until the final run.
"""
import random
import sys

import openpyxl
import pandas as pd

from planner.reading import COLUMNS, NOT_A_PRODUCT, SALE, read_sales, sort_rows

NAMED = ["21984", "84347", "22423", "85123A", "84879", "47566", "23166", "23170", "20748", "22086", "20993", "15056BL"]


def main(source):
    rows = sort_rows(read_sales(source))
    rows = rows[rows["at"] < "2011-09-05"]
    often = rows[rows.use == SALE]["product"].value_counts()
    pick = random.Random(7)
    chosen = set(NAMED) | set(pick.sample(sorted(often[often > 900].index), 14)) | set(pick.sample(sorted(often[often <= 900].index), 54))
    fees = (rows.use == NOT_A_PRODUCT) & (rows["at"].between("2010-01-04", "2010-01-18") | rows["at"].between("2010-12-01", "2010-12-10"))
    rows = rows[rows["product"].isin(chosen) | fees]
    book = openpyxl.Workbook(write_only=True)
    book.properties.creator = book.properties.lastModifiedBy = "Sridharshini M"
    for name, part in rows.groupby("sheet"):
        sheet = book.create_sheet(name)
        sheet.append(list(COLUMNS))
        for r in part[list(COLUMNS.values())].itertuples(index=False):
            # Codes made of digits only are numbers in the original file.
            sheet.append([int(v) if isinstance(v, str) and v.isdigit() else v.to_pydatetime() if isinstance(v, pd.Timestamp) else v for v in r])
    book.save("tests/sample/sample.xlsx")
    print(len(rows), "rows,", len(chosen), "products")


if __name__ == "__main__":
    main(sys.argv[1])
