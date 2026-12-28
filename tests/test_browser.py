"""The buyer's Monday in a real browser, from the sign-in to the Excel file (criteria 10 and 15)."""
import os
import re
import socket
import threading
import time

import openpyxl
import pytest
import uvicorn
from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import expect, sync_playwright

from tests.office import BUYER, DAY, OWNER, as_files, good_files, with_large_orders
from tests.test_pages import past_store  # noqa: F401  the same store for all tests with pages
from web.app import create_app


@pytest.fixture(scope="module")
def address(past_store, tmp_path_factory):  # noqa: F811
    path = tmp_path_factory.mktemp("browser") / "planner.db"
    path.write_bytes(past_store.read_bytes())
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(path), port=port, log_level="warning"))
    thread = threading.Thread(target=server.run)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROME_PATH"))
        yield browser
        browser.close()


@pytest.fixture(scope="module")
def on_disk(rows, tmp_path_factory):
    folder = tmp_path_factory.mktemp("files")
    sales, stock = good_files(rows)
    for name, content in as_files(with_large_orders(sales), stock).values():
        (folder / name).write_bytes(content)
    return folder


def check(page, name):
    """WCAG 2.2 AA with an automatic check, at desktop and phone width, and nothing wider than the phone."""
    for width in (1280, 360):
        page.set_viewport_size(dict(width=width, height=800))
        found = Axe().run(page, options={"runOnly": ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]})
        assert found.violations_count == 0, (name, width, found.generate_report())
        assert page.evaluate("document.documentElement.scrollWidth") <= width, (name, width)
    page.set_viewport_size(dict(width=1280, height=800))
    print(f"\n{name}: no violation at 1280 and 360 pixels", end="")


def cells(page):
    """What the page shows, on all its pages: code, need with its range, reserve, in stock, on the way, order, why."""
    out = []
    while True:
        for row in page.locator("table.list tbody tr").all():
            code = row.locator(".code").inner_text()
            numbers = [int(re.sub(r"\D", "", n)) for t in row.locator("td.n:not(.order)").all_inner_texts() for n in re.split(r"\n| to ", t)]
            out.append((code, *numbers, int(row.get_by_role("textbox").input_value()), row.locator(".why").inner_text()))
        if not page.get_by_role("button", name="Save and next").count():
            return out
        page.get_by_role("button", name="Save and next").click()


def test_a_monday_from_start_to_finish(browser, address, on_disk, tmp_path):
    page = browser.new_page(accept_downloads=True, viewport=dict(width=1280, height=800))
    faults = []
    page.on("console", lambda m: faults.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: faults.append(str(e)))

    page.goto(address)
    check(page, "Sign in")
    # With the keyboard only: skip link, name, password, button.
    page.locator("body").press("Tab")
    expect(page.get_by_text("To the content")).to_be_focused()
    page.keyboard.press("Tab")
    page.keyboard.type(BUYER[0])
    page.keyboard.press("Tab")
    page.keyboard.type(BUYER[2])
    page.keyboard.press("Enter")
    expect(page.get_by_role("heading", name="Bring the files of the week")).to_be_visible()
    check(page, "Bring files")

    page.set_input_files("#sales", on_disk / "stock.xlsx")
    page.set_input_files("#stock", on_disk / "stock.xlsx")
    page.get_by_role("button", name="Make the order list").click()
    expect(page.get_by_role("alert")).to_contain_text("Sales: Sheet “Sheet1” has no column Invoice")
    check(page, "Bring files, with a problem")
    faults.clear()      # the browser reports the answer 422 as an error

    page.set_input_files("#sales", on_disk / "sales.xlsx")
    page.set_input_files("#stock", on_disk / "stock.xlsx")
    page.get_by_role("button", name="Make the order list").click()
    # The page of the list opens by itself when it is ready.
    expect(page.get_by_label("Find a product")).to_be_visible(timeout=240_000)
    expect(page.get_by_role("heading", name="Order list for Monday, 29 August 2011")).to_be_visible()
    check(page, "Order list")

    first = page.locator("table.list tbody tr").first
    code, box = first.locator(".code").inner_text(), first.get_by_role("textbox")
    suggested = int(box.input_value())
    box.focus()
    page.keyboard.press("Control+A")
    page.keyboard.type(str(suggested + 25))
    page.keyboard.press("Enter")
    expect(page.get_by_role("status")).to_have_text("1 quantity saved.")
    expect(first.locator(".was")).to_have_text(f"suggested {suggested:,}")

    # A changed quantity is not lost without a warning.
    box.fill("3")
    warned = []
    page.once("dialog", lambda d: (warned.append(d.type), d.dismiss()))
    page.get_by_role("link", name="Bring files").click()
    page.wait_for_timeout(300)
    assert warned == ["beforeunload"] and DAY in page.url
    box.fill(str(suggested + 25))
    page.get_by_role("button", name="Save quantities").click()
    expect(page.get_by_role("status")).to_have_text("Nothing was changed.")

    # Without a connection the page stays, with what was typed.
    box.fill(str(suggested + 26))
    page.context.set_offline(True)
    page.get_by_role("button", name="Save quantities").click()
    expect(page.get_by_role("alert")).to_contain_text("There is no connection at the moment")
    assert box.input_value() == str(suggested + 26)
    page.context.set_offline(False)
    box.fill(str(suggested + 25))
    page.get_by_role("button", name="Save quantities").click()
    expect(page.get_by_role("status")).to_have_text("Nothing was changed.")

    page.get_by_role("link", name=f"{BUYER[0]}, buyer").click()
    check(page, "Your password")
    page.go_back()

    with page.expect_download() as waiting:
        page.get_by_role("link", name="Download for Excel").click()
    waiting.value.save_as(tmp_path / "list.xlsx")
    book = openpyxl.load_workbook(tmp_path / "list.xlsx")
    head = [c.value for c in book["Order"][1]]
    wanted = [head.index(c) for c in ("Product", "Likely need", "Range from", "Range to", "Reserve", "In stock", "On the way", "Order", "Why")]
    in_excel = [tuple(row[i] for i in wanted) for row in book["Order"].iter_rows(min_row=2, values_only=True)]
    on_page = cells(page)
    assert on_page == in_excel and on_page[0][0] == code and on_page[0][7] == suggested + 25
    print(f"\n{len(on_page):,} lines, {len(on_page) * 9:,} cells of the page are the same in Excel", end="")

    page.goto(f"{address}/mondays/{DAY}/set-aside")
    check(page, "Rows set aside")
    page.goto(f"{address}/nothing-here")
    check(page, "Not found")
    assert [f for f in faults if "404" not in f] == []
    page.close()


def signed_in(browser, address, who):
    page = browser.new_page(viewport=dict(width=1280, height=800))
    page.goto(address)
    page.fill("#name", who[0])
    page.fill("#password", who[2])
    page.click("form.door button")
    page.wait_for_url("**/mondays/**")
    return page


def test_the_buyer_decides(browser, address):
    page = signed_in(browser, address, BUYER)
    faults = []
    page.on("console", lambda m: faults.append(m.text) if m.type == "error" else None)
    page.get_by_role("link", name="Products").click()
    check(page, "Products")
    page.get_by_role("link", name="Shelf may have been empty").click()
    page.locator("table.list a.name").first.click()
    expect(page.get_by_role("heading", name="Was the shelf empty?")).to_be_visible()
    page.get_by_text("All numbers in a table").click()
    check(page, "One product")

    # Both charts are there, for a phone in a narrow form. A bar says its number, and the same stands in the table.
    assert page.locator("svg.wide-only").count() == page.locator("svg.narrow-only").count() == 2
    assert page.locator("svg.wide-only").first.is_visible() and not page.locator("svg.narrow-only").first.is_visible()
    page.locator("svg.wide-only .hit").nth(3).hover()
    said = page.locator("#tip").inner_text()
    week, units = re.fullmatch(r"Week of (\d+ \w+): ([\d,]+) units.*", said).groups()
    row = page.locator("details tbody tr").nth(25 - 3)
    assert row.locator("th").inner_text().startswith(week.split()[0]) and row.locator("td").first.inner_text() == units
    page.set_viewport_size(dict(width=360, height=800))
    assert page.locator("svg.narrow-only").first.is_visible() and not page.locator("svg.wide-only").first.is_visible()
    page.set_viewport_size(dict(width=1280, height=800))

    page.get_by_role("button", name="No, not wanted").click()
    expect(page.get_by_text("What you have said here is not in the numbers yet.")).to_be_visible()
    check(page, "One product with an answer")
    page.get_by_role("button", name="Make the list again").click()
    expect(page.get_by_label("Find a product")).to_be_visible(timeout=240_000)

    page.get_by_role("link", name="Large orders", exact=True).click()
    check(page, "Large orders")
    row = page.locator("tr", has_text="22423").first
    row.locator("input[name=units]").fill("250")
    row.get_by_role("button", name="Add to order").click()
    expect(page.get_by_text("250 added")).to_be_visible()
    check(page, "Large orders with a decision")
    page.get_by_role("link", name="This Monday").click()
    expect(page.get_by_text("1 added to the order")).to_be_visible()
    page.goto(f"{address}/mondays/{DAY}/take-back")
    check(page, "Take back")
    page.goto(f"{address}/week")
    check(page, "Bring files with older lists")
    assert faults == []
    page.close()


def test_the_owner_changes_the_assumptions(browser, address):
    page = signed_in(browser, address, OWNER)
    page.get_by_role("link", name="Costs").click()
    check(page, "Costs, not worked out yet")
    page.get_by_label("Margin").fill("45")
    page.get_by_role("button", name="Work out again").click()
    expect(page.get_by_role("status")).to_contain_text("being worked out")
    check(page, "Costs, being worked out")
    # The page notices by itself when it is ready.
    expect(page.get_by_text("The plan of this tool")).to_be_visible(timeout=240_000)
    page.get_by_label("A day in the week").fill("2011-12-28")
    page.get_by_role("button", name="Mark as shut").click()
    expect(page.get_by_text("Week of 26 December 2011")).to_be_visible()
    check(page, "Costs")
    page.get_by_role("link", name="This Monday").click()
    expect(page.get_by_text("the owner has set other assumptions")).to_be_visible()
    page.close()


BEHIND_THE_BAR = """() => {
  const now = document.activeElement, bar = document.querySelector(".under");
  if (!bar || now === document.body || now.closest(".under")) return false;
  const place = now.getBoundingClientRect(), edge = bar.getBoundingClientRect();
  return place.bottom > edge.top + 1 && place.top < edge.bottom;
}"""


def test_every_control_can_be_reached_with_the_tab_key(browser, address):
    page, wanted = signed_in(browser, address, OWNER), "a[href], button, summary, input:not([type=hidden])"
    for name, where in (("order list", f"/mondays/{DAY}"), ("products", "/products"), ("one product", f"/mondays/{DAY}/products/35809A"),
                        ("large orders", "/large-orders"), ("costs", "/costs"), ("bring files", "/week"), ("take back", f"/mondays/{DAY}/take-back")):
        page.goto(address + where)
        controls, reached = page.locator(wanted).count(), set()
        for _ in range(controls * 2 + 5):       # a box for a date takes several steps
            page.keyboard.press("Tab")
            reached.add(page.evaluate("s => [...document.querySelectorAll(s)].indexOf(document.activeElement)", wanted))
            assert not page.evaluate(BEHIND_THE_BAR), (name, page.evaluate("document.activeElement.outerHTML"))
        assert reached - {-1} == set(range(controls)), name
        print(f"\n{name}: {controls} links, buttons and boxes, all reached with Tab", end="")
    page.close()
