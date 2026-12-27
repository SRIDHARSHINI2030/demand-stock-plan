"""Reads the sales file and gives every row exactly one use."""
import io
import pathlib
import zipfile
from decimal import Decimal

import pandas as pd
from python_calamine import CalamineWorkbook

COLUMNS = {"Invoice": "invoice", "StockCode": "code", "Description": "name", "Quantity": "units",
           "InvoiceDate": "at", "Price": "price", "Customer ID": "customer", "Country": "country"}

SALE = "sale"
CANCELLATION = "cancellation"
CORRECTION = "stock taken out"
NO_PRICE = "stock found or given away"
DOUBLE = "already in another sheet"
NOT_A_PRODUCT = "not a product"
UNCLEAR = "unclear"


def as_text(value):
    """Excel stores 85123 as a number and 85123A as text. Both become text."""
    return str(int(value)) if isinstance(value, float) else str(value).strip()


def open_file(path):
    path = pathlib.Path(path)
    if path.suffix.lower() != ".zip":
        return path.read_bytes()
    with zipfile.ZipFile(path) as z:
        return z.read(next(n for n in z.namelist() if n.lower().endswith(".xlsx")))


def read_sales(path):
    """All rows of all sheets, unchanged except for text in the code columns, with the sheet and line they came from."""
    book = CalamineWorkbook.from_filelike(io.BytesIO(open_file(path)))
    sheets = []
    for name in book.sheet_names:
        head, *rows = book.get_sheet_by_name(name).to_python()
        missing = [c for c in COLUMNS if c not in head]
        if missing:
            raise ValueError(f"Sheet {name} has no column {', '.join(missing)}")
        sheet = pd.DataFrame(rows, columns=head)[list(COLUMNS)].rename(columns=COLUMNS)
        sheet.insert(0, "sheet", name)
        sheet.insert(1, "line", range(2, len(sheet) + 2))
        sheets.append(sheet)
    rows = pd.concat(sheets, ignore_index=True)
    for column in ("invoice", "code", "customer"):
        rows[column] = rows[column].map(as_text)
    rows["name"] = rows["name"].map(lambda v: str(v).strip())
    rows["units"] = rows["units"].astype(int)
    return rows


def sort_rows(rows):
    """Adds the product (its code in capitals) and the use of each row."""
    rows = rows.copy()
    rows["product"] = rows.code.str.upper()
    cancelled = rows.invoice.str.startswith("C")
    priced = rows.price > 0

    use = pd.Series(UNCLEAR, index=rows.index, dtype=object)
    use[(rows.units > 0) & priced & ~cancelled] = SALE
    use[(rows.units < 0) & cancelled] = CANCELLATION
    use[(rows.units < 0) & (rows.price == 0) & ~cancelled] = CORRECTION
    use[(rows.units > 0) & (rows.price == 0) & ~cancelled] = NO_PRICE
    use[~rows["product"].str.fullmatch(r"\d{5}[A-Z]{0,2}")] = NOT_A_PRODUCT
    # An invoice can list the same item twice, so the first of two equal rows in one sheet matches the first in the other.
    fields = list(COLUMNS.values())
    place = rows.groupby(["sheet"] + fields).cumcount()
    use[rows.assign(place=place).duplicated(fields + ["place"])] = DOUBLE
    rows["use"] = use
    return rows


def exact_value(rows):
    """Units times price without rounding. Prices are written with up to three decimals."""
    return sum((Decimal(int(u)) * Decimal(str(p)) for u, p in zip(rows.units, rows.price)), Decimal(0))


def account(rows):
    """Rows, units and value for each use."""
    return [(use, len(part), int(part.units.sum()), exact_value(part)) for use, part in rows.groupby("use")]
