import datetime
from collections import defaultdict
from decimal import Decimal

import openpyxl
import pytest

from planner.reading import (
    CANCELLATION,
    COLUMNS,
    CORRECTION,
    DOUBLE,
    NO_PRICE,
    NOT_A_PRODUCT,
    SALE,
    UNCLEAR,
    account,
    open_file,
    read_sales,
    sort_rows,
)

DAY = datetime.datetime(2010, 12, 3, 10, 0)


def book(path, *sheets, head=tuple(COLUMNS)):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for n, rows in enumerate(sheets):
        sheet = wb.create_sheet(f"Sheet {n + 1}")
        for row in (head, *rows):
            sheet.append(row)
    wb.save(path)
    return path


def row(invoice=536365, code=85123, units=6, price=2.55, customer=17850, at=DAY):
    return invoice, code, "HEART", units, at, price, customer, "United Kingdom"


def uses(path):
    return sort_rows(read_sales(path)).use.tolist()


def test_every_kind_of_row_gets_its_use(tmp_path):
    file = book(tmp_path / "a.xlsx", [
        row(), row("C536379", units=-6), row(536589, units=-10, price=0, customer=None), row(536590, units=4, price=0, customer=None),
        row(code="POST"), row("A563185", code="B", units=1, price=-11062.06), row(units=3, price=-1)])
    assert uses(file) == [SALE, CANCELLATION, CORRECTION, NO_PRICE, NOT_A_PRODUCT, NOT_A_PRODUCT, UNCLEAR]


def test_rows_in_two_sheets_count_once_but_repeats_in_one_sheet_stay(tmp_path):
    first = [row(), row(), row(536366)]
    second = [row(), row(), row(), row(536370)]
    assert uses(book(tmp_path / "a.xlsx", first, second)) == [SALE] * 3 + [DOUBLE, DOUBLE, SALE, SALE]


def test_capitals_and_small_letters_are_one_product(tmp_path):
    rows = sort_rows(read_sales(book(tmp_path / "a.xlsx", [row(code="85123A"), row(536366, code="85123a")])))
    assert rows["product"].tolist() == ["85123A", "85123A"]


def test_a_missing_column_is_named(tmp_path):
    file = book(tmp_path / "a.xlsx", [row()[:-1]], head=tuple(COLUMNS)[:-1])
    with pytest.raises(ValueError, match="Sheet “Sheet 1” has no column Country"):
        read_sales(file)


def test_the_sums_of_all_uses_are_the_file(request):
    """Criterion 1. The file is read a second time with another program and added up to the penny."""
    path = request.config.getoption("--file")
    ours = account(sort_rows(read_sales(path)))
    import io
    count, units, value = 0, 0, Decimal(0)
    kinds = defaultdict(int)
    for sheet in openpyxl.load_workbook(io.BytesIO(open_file(path)), read_only=True).worksheets:
        for r in sheet.iter_rows(min_row=2, values_only=True):
            count, units, value = count + 1, units + r[3], value + Decimal(r[3]) * Decimal(str(r[5]))
            kinds["C" if str(r[0]).startswith("C") else ""] += 1
    print(f"\nSecond reader: {count:,} rows, {units:,} units, {value:,} pounds")
    assert (count, units, value) == tuple(sum(x) for x in list(zip(*ours))[1:])
    assert UNCLEAR not in [use for use, *_ in ours]
