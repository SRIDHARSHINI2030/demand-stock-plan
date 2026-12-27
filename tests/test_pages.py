"""The pages without a browser: files, sign-in, quantities, and the Excel list."""
import io
import re
from contextlib import closing

import openpyxl
import pytest
from fastapi.testclient import TestClient

from planner.known import WEEK
from planner.reading import COLUMNS, STOCK_COLUMNS
from scripts.demo_files import as_in_the_file
from tests.office import BUYER, DAY, OWNER, WEEK_OF, as_files, files, good_files, moved, wait_for, workbook
from web import accounts, store
from web.app import create_app

HOME = {"origin": "http://testserver"}


@pytest.fixture(scope="module")
def past_store(rows, tmp_path_factory):
    """Copied for each test, because reading in the past takes longest."""
    path = tmp_path_factory.mktemp("store") / "past.db"
    store.create(path)
    with closing(store.connect(path)) as db:
        with db:
            past = rows[rows["at"] < WEEK_OF]
            store.add_sales(db, store.add_file(db, "history", "past.xlsx", b"", None, len(past)), past)
        for person in (BUYER, OWNER):
            accounts.add_person(db, *person)
        db.execute("pragma wal_checkpoint(truncate)")
    return path


@pytest.fixture
def path(past_store, tmp_path):
    copy = tmp_path / "planner.db"
    copy.write_bytes(past_store.read_bytes())
    return copy


@pytest.fixture
def client(path):
    with TestClient(create_app(path), headers=HOME) as client:
        yield client


def come_in(client, person=BUYER):
    assert client.post("/sign-in", data=dict(name=person[0], password=person[2])).url.path != "/sign-in"
    return client


@pytest.fixture(scope="module")
def week(rows):
    return good_files(rows)


def count(path):
    """How much is in each table. Nobody may leave a trace with a wrong file."""
    with closing(store.connect(path)) as db:
        return {t: db.execute(f"select count(*) from {t}").fetchone()[0] for t in ("file", "sale", "monday", "stock", "line")}


def change(rows, line, column, value):
    rows = [list(r) for r in rows]
    rows[line - 2][column] = value
    return rows


def damaged(sales, stock):
    """Twelve files that must be turned down, and what the buyer has to read."""
    good, counted = workbook(COLUMNS, sales), workbook(STOCK_COLUMNS, stock)
    short = [c for c in COLUMNS if c != "InvoiceDate"]
    return [
        ("a column is missing", files(workbook(short, [r[:4] + r[5:] for r in sales]), counted), "Sales: Sheet “Sheet1” has no column InvoiceDate"),
        ("last week again", as_files(moved(sales, -7), stock), "Sales: The sales in this file, 15 August to 21 August 2011, are already in"),
        ("a week is left out", as_files(moved(sales, 7), stock), "so a week in between is missing. The next week is 22 August to 28 August 2011"),
        ("two weeks in one file", as_files(sales + moved(sales, 7), stock), "It has to hold one week only"),
        ("text instead of a quantity", as_files(change(sales, 7, 3, "six"), stock), "Sheet “Sheet1”, line 7: “six” is not a whole number of units"),
        ("text instead of a price", as_files(change(sales, 5, 5, "2,95 GBP"), stock), "Sales: Sheet “Sheet1”, line 5: “2,95 GBP” is not a price"),
        ("a date that is text", as_files(change(sales, 9, 4, "soon"), stock), "Sales: Sheet “Sheet1”, line 9: “soon” is not a date with a time"),
        ("negative stock", as_files(sales, change(stock, 4, 1, -12)), "Stock count: Sheet “Sheet1”, line 4: “-12” cannot be right"),
        ("half a unit in stock", as_files(sales, change(stock, 3, 1, 2.5)), "Sheet “Sheet1”, line 3: “2.5” is not a whole number of units in stock"),
        ("a product counted twice", as_files(sales, [*stock, stock[0]]), "is in the stock count twice"),
        ("not an Excel file", files(b"Invoice;StockCode\n1;2\n", counted), "Sales: This is not an Excel workbook"),
        ("cut off in the middle", files(good[:len(good) // 2], counted), "Sales: This is not an Excel workbook"),
        ("no rows", files(workbook(COLUMNS, []), counted), "Sales: Sheet “Sheet1” has no rows"),
        ("both files swapped", files(counted, good), "Stock count: Sheet “Sheet1” has no column In stock, On the way"),
    ]


def test_damaged_files_change_nothing_and_say_why(client, path, week):
    """Criterion 12."""
    come_in(client)
    before = count(path)
    cases = damaged(*week)
    for what, sent, words in cases:
        answer = client.post("/week", files=sent)
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", answer.text))
        assert answer.status_code == 422 and words in text, what
        assert count(path) == before, what
        print(f"\n{what}: {words}", end="")
    print(f"\n{len(cases)} damaged files, nothing saved")


def test_the_good_files_of_the_week_are_taken_after_that(client, week):
    come_in(client)
    answer = client.post("/week", files=as_files(*week))
    assert answer.url.path == f"/mondays/{DAY}" and wait_for(client) == "ready"
    again = client.post("/week", files=as_files(*week))
    assert again.status_code == 422 and "are already in" in again.text


def excel(client):
    answer = client.get(f"/mondays/{DAY}/order-list.xlsx")
    assert f"order-list-{DAY}.xlsx" in answer.headers["content-disposition"]
    book = openpyxl.load_workbook(io.BytesIO(answer.content))
    head = [c.value for c in book["Order"][1]]
    return book, [dict(zip(head, row)) for s in ("Order", "All products") for row in book[s].iter_rows(min_row=2, values_only=True)]


def test_changed_quantities_are_kept_and_reach_the_excel_list(client, path, week):
    come_in(client)
    client.post("/week", files=as_files(*week))
    wait_for(client)
    page = client.get(f"/mondays/{DAY}").text
    first, second = re.findall(r'name="q-(\w+)"', page)[:2]
    answer = client.post(f"/mondays/{DAY}", data={"show": "order", "page": "1", f"q-{first}": "7", f"q-{second}": "0"})
    assert "2 quantities saved" in answer.text and "suggested" in answer.text
    book, rows = excel(client)
    orders = {r["Product"]: r for r in rows[:book["Order"].max_row - 1]}
    assert orders[first]["Order"] == 7 and second not in orders
    assert client.post(f"/mondays/{DAY}", data={f"q-{first}": "7"}).text.count("Nothing was changed") == 1
    with closing(store.connect(path)) as db:
        kept = db.execute("select product, became, person.name from change join person on person.id = person order by change.rowid").fetchall()
    assert [tuple(r) for r in kept] == [(first, 7, "Priya"), (second, 0, "Priya")]


@pytest.mark.parametrize("typed", ["-3", "12.5", "many", "", "99999999", "1e5", "٣"])
def test_a_wrong_quantity_is_not_saved(client, week, typed):
    come_in(client)
    client.post("/week", files=as_files(*week))
    wait_for(client)
    first, second = re.findall(r'name="q-(\w+)"', client.get(f"/mondays/{DAY}").text)[:2]
    before = excel(client)[1]
    answer = client.post(f"/mondays/{DAY}", data={f"q-{first}": typed, f"q-{second}": "1"})
    assert answer.status_code == 422 and "is not a quantity" in answer.text and "Nothing was saved" in answer.text
    assert excel(client)[1] == before


def test_a_name_that_looks_like_a_formula_stays_text(client, week):
    come_in(client)
    sales, stock = week
    sales = [r[:2] + ["=1+1"] + r[3:] if r[1] == 22423 else r for r in sales]
    client.post("/week", files=as_files(sales, stock))
    wait_for(client)
    book, _ = excel(client)
    cell = next(r[1] for r in book["All products"].iter_rows(min_row=2) if r[0].value == "22423")
    assert cell.value == "=1+1" and cell.data_type == "s"


def test_a_product_missing_in_the_stock_count_is_pointed_out(client, week):
    come_in(client)
    sales, stock = week
    client.post("/week", files=as_files(sales, [r for r in stock if r[0] != 22423]))
    wait_for(client)
    page = client.get(f"/mondays/{DAY}?find=22423").text
    assert "1 product that sells is not in the stock count" in page and "Not in the stock count, so counted as 0. Please check" in page


def test_strangers_get_nothing(client, path, week):
    """Every address of the program, with and without a wrong cookie."""
    come_in(client)
    client.post("/week", files=as_files(*week))
    wait_for(client)
    client.cookies.clear()
    tried = 0
    for route in client.app.routes:
        for method in getattr(route, "methods", None) or []:
            address = route.path.replace("{day}", DAY)
            if address.startswith(("/sign-in", "/static")) or method == "HEAD":
                continue
            for cookie in ({}, {"cookie": "session=not-a-real-one"}):
                answer = client.request(method, address, headers=cookie, follow_redirects=False)
                assert answer.status_code == 303 and answer.headers["location"] == "/sign-in", (method, address)
                tried += 1
    print(f"\n{tried} tries without a sign-in, all sent to the sign-in page")
    assert tried >= 16


def test_a_form_on_another_website_is_refused(client, path, week):
    come_in(client)
    before = count(path)
    for origin in ("https://example.org", "null", ""):
        assert client.post("/week", files=as_files(*week), headers={"origin": origin}).status_code == 403
    assert count(path) == before


def test_after_five_wrong_passwords_the_door_stays_shut_for_a_while(client):
    for _ in range(5):
        assert client.post("/sign-in", data=dict(name="Priya", password="wrong-password")).status_code == 401
    shut = client.post("/sign-in", data=dict(name="priya", password=BUYER[2]))
    assert shut.status_code == 429 and "wait 15 minutes" in shut.text
    come_in(client, OWNER)


def test_signing_out_ends_the_session(client):
    come_in(client)
    cookie = client.cookies["session"]
    client.post("/sign-out")
    client.cookies.set("session", cookie)
    assert client.get("/week").url.path == "/sign-in"


def test_a_list_that_was_interrupted_is_made_again(path, week, monkeypatch):
    """The program stops right after the upload and starts again."""
    with TestClient(create_app(path), headers=HOME) as client:
        monkeypatch.setattr(client.app.state.worker, "add", lambda day: None)
        come_in(client).post("/week", files=as_files(*week))
        assert "The list is being made" in client.get(f"/mondays/{DAY}").text
    with TestClient(create_app(path), headers=HOME) as client:
        assert wait_for(come_in(client)) == "ready"


def test_the_next_monday_uses_the_models_that_are_kept(client, path, rows, week, monkeypatch):
    """A model is trained every four weeks. On the Monday after, nothing has to be trained."""
    def kept():
        with closing(store.connect(path)) as db:
            return db.execute("select count(*) from model").fetchone()[0]

    come_in(client).post("/week", files=as_files(*week))
    assert wait_for(client) == "ready" and kept() > 0
    count = kept()
    monkeypatch.setattr("planner.model.lightgbm.train", lambda *a, **k: 1 / 0)
    following_week = rows[rows["at"] >= WEEK_OF + WEEK][list(COLUMNS.values())]
    sales = [[as_in_the_file(v) for v in r] for r in following_week.itertuples(index=False)]
    client.post("/week", files=as_files(sales, week[1]))
    assert wait_for(client, "2011-09-05") == "ready" and kept() == count


def test_the_range_is_on_the_page_and_in_the_excel_list(client, week):
    come_in(client).post("/week", files=as_files(*week))
    wait_for(client)
    page, rows = client.get(f"/mondays/{DAY}").text, excel(client)[1]
    ordered = [r for r in rows if r["Order"] and r["Range to"] is not None]
    assert ordered and all(0 <= r["Range from"] <= r["Likely need"] <= r["Range to"] for r in ordered)
    assert f'<span class="range">{ordered[0]["Range from"]:,} to {ordered[0]["Range to"]:,}</span>' in page


def test_a_failure_is_said_and_not_hidden(client, week, monkeypatch):
    monkeypatch.setattr("web.work.plan", lambda *a, **k: 1 / 0)
    come_in(client).post("/week", files=as_files(*week))
    assert wait_for(client) == "failed"
    page = client.get(f"/mondays/{DAY}").text
    assert "The list could not be made" in page and "division" not in page


def test_unknown_addresses_and_a_file_that_is_too_large(client):
    come_in(client)
    for address in ("/mondays/2011-01-01", "/mondays/x", "/nothing"):
        assert client.get(address).status_code == 404
    big = client.post("/week", files=files(b"0" * 21_000_000, b"0" * 100))
    assert big.status_code == 422 and "larger than 20 MB" in big.text
    assert client.post("/week", files=files(b"0" * 42_000_000, b"0" * 100)).status_code == 413


def test_the_week_after_the_holiday(path, rows):
    """After the week of 20 December 2010 comes the week of 3 January, because the shop is shut in between."""
    import pandas as pd
    with closing(store.connect(path)) as db:
        with db:
            db.execute("delete from sale where at >= ?", (int(pd.Timestamp("2010-12-27").timestamp()),))
        assert store.next_week(db) == pd.Timestamp("2011-01-03")
        assert store.following(pd.Timestamp("2010-12-20")) - pd.Timestamp("2010-12-20") == 2 * WEEK
