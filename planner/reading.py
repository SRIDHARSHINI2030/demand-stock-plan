"""Reads the sales file and the stock count, and gives every sales row exactly one use."""
import datetime
import io
import pathlib
import zipfile
from decimal import Decimal

import pandas as pd
from python_calamine import CalamineError, CalamineWorkbook

COLUMNS = {"Invoice": "invoice", "StockCode": "code", "Description": "name", "Quantity": "units",
           "InvoiceDate": "at", "Price": "price", "Customer ID": "customer", "Country": "country"}
STOCK_COLUMNS = {"StockCode": "code", "In stock": "in_stock", "On the way": "on_the_way"}
LARGEST = 400_000_000     # bytes after unpacking. The two years of sales have 250 million

SALE = "sale"
CANCELLATION = "cancellation"
CORRECTION = "stock taken out"
NO_PRICE = "stock found or given away"
DOUBLE = "already in another sheet"
NOT_A_PRODUCT = "not a product"
UNCLEAR = "unclear"


class FileProblem(ValueError):
    """Something that the person who brought the file can put right. They read this text."""


def as_text(value):
    """Excel stores 85123 as a number and 85123A as text. Both become text."""
    return str(int(value)) if isinstance(value, float) and value.is_integer() else str(value).strip()


def open_file(source, inside_zip=False):
    """The bytes of an .xlsx file, given as a path or as bytes, on its own or inside a zip."""
    raw = source if isinstance(source, bytes) else pathlib.Path(source).read_bytes()
    if not zipfile.is_zipfile(io.BytesIO(raw)):
        raise FileProblem("This is not an Excel workbook. Please save it as .xlsx, without a password.")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if sum(i.file_size for i in z.infolist()) > LARGEST:
            raise FileProblem("This file is far too big for a sales file.")
        if "[Content_Types].xml" in z.namelist():
            return raw
        inside = [n for n in z.namelist() if n.lower().endswith(".xlsx")]
        if len(inside) != 1 or inside_zip:
            raise FileProblem("There is no single Excel workbook (.xlsx) in this zip file.")
        return open_file(z.read(inside[0]), inside_zip=True)


def read_sheets(source, columns):
    """The named columns of every sheet, with the sheet and line they came from."""
    try:
        book = CalamineWorkbook.from_filelike(io.BytesIO(open_file(source)))
        tables = [(name, book.get_sheet_by_name(name).to_python()) for name in book.sheet_names]
    except (CalamineError, zipfile.BadZipFile) as error:
        raise FileProblem("This file is damaged and cannot be opened.") from error
    sheets = []
    for name, table in tables:
        if len(table) < 2:
            raise FileProblem(f"Sheet “{name}” has no rows.")
        head = [str(c).strip() for c in table[0]]
        missing = [c for c in columns if c not in head]
        if missing:
            raise FileProblem(f"Sheet “{name}” has no column {', '.join(missing)}")
        sheet = pd.DataFrame(table[1:], columns=head)
        sheet = sheet.loc[:, ~sheet.columns.duplicated()][list(columns)].rename(columns=columns)
        sheet.insert(0, "sheet", name)
        sheet.insert(1, "line", range(2, len(sheet) + 2))
        sheets.append(sheet)
    return pd.concat(sheets, ignore_index=True)


def refuse(rows, wrong, column, words):
    """Names the first line that is wrong, and how many there are."""
    if not wrong.any():
        return
    first = rows[wrong].iloc[0]
    more = f" There are {wrong.sum() - 1:,} more like this." if wrong.sum() > 1 else ""
    raise FileProblem(f"Sheet “{first.sheet}”, line {first.line}: “{first[column]}” {words}.{more}")


def to_whole(rows, column, words):
    numbers = pd.to_numeric(rows[column], errors="coerce")
    refuse(rows, numbers.isna() | (numbers % 1 != 0), column, words)
    return numbers.astype("int64")


def read_sales(source):
    """All rows of all sheets, unchanged except for text in the code columns."""
    rows = read_sheets(source, COLUMNS)
    for column in ("invoice", "code", "customer"):
        rows[column] = rows[column].map(as_text)
    rows["name"] = rows["name"].map(lambda v: str(v).strip())
    refuse(rows, rows.invoice == "", "invoice", "is there instead of an invoice number")
    refuse(rows, rows.code == "", "code", "is there instead of a product code")
    rows["units"] = to_whole(rows, "units", "is not a whole number of units")
    price = pd.to_numeric(rows.price, errors="coerce")
    refuse(rows, price.isna(), "price", "is not a price")
    rows["price"] = price
    refuse(rows, ~rows["at"].map(lambda v: isinstance(v, datetime.datetime)), "at", "is not a date with a time")
    rows["at"] = pd.to_datetime(rows["at"])
    return rows


def read_stock(source):
    """The stock count: one line for each product."""
    rows = read_sheets(source, STOCK_COLUMNS)
    rows["product"] = rows.code.map(as_text).str.upper()
    refuse(rows, rows["product"] == "", "code", "is there instead of a product code")
    for column, words in (("in_stock", "units in stock"), ("on_the_way", "units on the way")):
        rows[column] = to_whole(rows, column, f"is not a whole number of {words}")
        refuse(rows, rows[column] < 0, column, f"cannot be right. There cannot be fewer than 0 {words}")
    refuse(rows, rows["product"].duplicated(), "code", "is in the stock count twice")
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
