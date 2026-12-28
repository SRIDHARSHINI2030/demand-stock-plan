"""The order list as an Excel file."""
import io

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

MAIN = "6B2D5C"
UNITS = "#,##0"
COLUMNS = [
    ("Product", "product", 11, None), ("Name", "name", 38, None), ("Order", "order", 9, UNITS), ("Suggested", "suggested", 11, UNITS),
    ("For large orders", "extra", 16, UNITS),
    ("In stock", "in_stock", 10, UNITS), ("On the way", "on_the_way", 11, UNITS), ("Likely need", "need", 12, UNITS),
    ("Range from", "low", 12, UNITS), ("Range to", "high", 11, UNITS), ("Reserve", "reserve", 10, UNITS), ("Purchase price, £", "buy", 17, "0.00"),
    ("Order value, £", "value", 15, "#,##0.00"),
    ("Why", "why", 80, None)]


def put(cell, value):
    """A name that begins with = must stay a name and not become a formula."""
    cell.value = value
    if isinstance(value, str):
        cell.data_type = "s"


def fill(sheet, lines):
    for c, (title, _, width, _) in enumerate(COLUMNS, 1):
        cell = sheet.cell(1, c, title)
        cell.font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=MAIN)
        cell.alignment = Alignment(horizontal="left" if title in ("Product", "Name", "Why") else "right", vertical="center",
                                   indent=2 if title == "Why" else 0)
        sheet.column_dimensions[cell.column_letter].width = width
    plain, bold = Font(name="Arial", size=10), Font(name="Arial", size=10, bold=True)
    under = Border(bottom=Side(style="hair", color="C9CED6"))
    for r, line in enumerate(lines, 2):
        for c, (_, key, _, shape) in enumerate(COLUMNS, 1):
            cell = sheet.cell(r, c)
            put(cell, line[key])
            cell.font, cell.border = bold if key == "order" else plain, under
            if key == "why":
                cell.alignment = Alignment(horizontal="left", indent=2)
            if shape:
                cell.number_format = shape
    sheet.freeze_panes = "C2"
    sheet.auto_filter.ref = f"A1:{sheet.cell(1, len(COLUMNS)).column_letter}{max(2, len(lines) + 1)}"
    sheet.page_setup.orientation, sheet.page_setup.fitToWidth, sheet.page_setup.fitToHeight = "landscape", 1, 0
    sheet.sheet_properties.pageSetUpPr = openpyxl.worksheet.properties.PageSetupProperties(fitToPage=True)
    sheet.print_title_rows = "1:1"


def order_list(monday, lines, person):
    """First sheet: what to order. Second: all products. Third: how the numbers were made."""
    book = openpyxl.Workbook()
    book.properties.creator = book.properties.lastModifiedBy = person
    rows = [dict(line) | dict(order=line["quantity"] + line["extra"]) for line in lines]
    for row in rows:
        row["value"] = round(row["order"] * row["buy"], 2)
    first = book.active
    first.title = "Order"
    fill(first, [r for r in rows if r["order"]])
    fill(book.create_sheet("All products"), rows)
    about = book.create_sheet("About")
    about.column_dimensions["A"].width, about.column_dimensions["B"].width = 30, 90
    facts = [
        ("Order list for Monday", monday["day"]), ("The order has to last until", monday["until"]), ("Forecast", monday["rule"]),
        ("Range", "In 8 of 10 cases the real need was inside. Empty while there is too little past"),
        ("Reserve", f"So many times the usual miss of the forecast: {monday['reserve']}"),
        ("Groups of products", "New: first sale less than 13 weeks ago. Slow: less than 2 units a week. Medium: less than 20. Fast: 20 or more"),
        ("Delivery time", f"{monday['delivery']} weeks, an assumption"),
        ("Purchase price", f"Average selling price less a margin of {monday['margin']:.0%}. The margin is an assumption"),
        ("Order", "Likely need + reserve - in stock - on the way, never below 0, unless the buyer changed it. "
                  "What was added for very large orders is in it"),
        ("Smallest order", f"£{monday['smallest']:g} for one product. A smaller one waits while only a part of the reserve is missing"
         if monday["smallest"] else "None"),
        ("Not in the plan", "Very large orders of last week. The buyer decides about them on the page Large orders")]
    for r, (what, value) in enumerate(facts, 1):
        put(about.cell(r, 1), what)
        put(about.cell(r, 2), value)
        about.cell(r, 1).font, about.cell(r, 2).font = Font(name="Arial", size=10, bold=True), Font(name="Arial", size=10)
        about.cell(r, 2).alignment = Alignment(wrap_text=True, vertical="top")
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()
