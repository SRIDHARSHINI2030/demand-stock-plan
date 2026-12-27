"""What the buyer decides: very large orders, shelves that may have been empty, making a list again, and taking a week back."""
import re
from contextlib import closing

import numpy as np
import pandas as pd
import pytest

from planner.history import shelf_marks
from planner.known import WEEK, Sales
from planner.reading import COLUMNS
from scripts.demo_files import as_in_the_file
from tests.office import BUYER, DAY, OWNER, WEEK_OF, as_files, wait_for, with_large_orders
from tests.test_addresses import everything
from tests.test_pages import client, come_in, excel, past_store, path, week  # noqa: F401
from web import store
from web.products import past_of

GAP, GAP_WEEK = "22061", "2011-08-01"      # sold nearly every week, then nothing from 1 August on


@pytest.fixture
def busy(week):  # noqa: F811
    return with_large_orders(week[0]), week[1]


def line(path, product, day=DAY):  # noqa: F811
    with closing(store.connect(path)) as db:
        return dict(db.execute("select * from line where day = ? and product = ?", (day, product)).fetchone())


def make_again(client, day=DAY):  # noqa: F811
    client.post(f"/mondays/{day}/again")
    assert wait_for(client, day) == "ready"


def test_large_orders_are_added_or_left_out_and_reach_excel(client, path, busy):  # noqa: F811
    come_in(client).post("/week", files=as_files(*busy))
    assert wait_for(client) == "ready"
    assert "very large orders last week" in client.get(f"/mondays/{DAY}").text
    page = client.get("/large-orders").text
    assert page.count("Add to order") >= 2 and "14646" in page and "Unknown customer" in page
    planned = line(path, "22423")
    where = f"/mondays/{DAY}/large-orders"
    client.post(where, data=dict(invoice="800001", product="22423", units="300", what="add"))
    client.post(where, data=dict(invoice="800003", product="22423", units="700", what="leave"))
    now = line(path, "22423")
    # The suggestion and the quantity stay what they were. The extra units stand beside them.
    assert now | dict(extra=0) == planned and now["extra"] == 300
    page = client.get(f"/mondays/{DAY}?find=22423").text
    assert "+ 300 for large orders" in page and "1 added to the order" in page
    book, rows = excel(client)
    row = next(r for r in rows if r["Product"] == "22423")
    assert row["Order"] == planned["quantity"] + 300 and row["For large orders"] == 300 and row["Suggested"] == planned["suggested"]
    assert "300 added" in client.get(where).text and "Left out" in client.get(where).text and "300 added to the order" in client.get(
        f"/mondays/{DAY}/products/22423").text
    client.post(where, data=dict(invoice="800001", product="22423", units="300", what="leave"))
    assert line(path, "22423") == planned


@pytest.mark.parametrize("units, words", [("-5", "is not a quantity"), ("many", "is not a quantity"), ("", "is not a quantity"),
                                          ("0", "please press “Leave out”"), ("99999999", "is not a quantity")])
def test_wrong_units_for_a_large_order(client, path, busy, units, words):  # noqa: F811
    come_in(client).post("/week", files=as_files(*busy))
    wait_for(client)
    before = everything(path)
    answer = client.post(f"/mondays/{DAY}/large-orders", data=dict(invoice="800001", product="22423", units=units, what="add"))
    assert answer.status_code == 422 and words in answer.text and "Nothing was saved" in answer.text
    answer = client.post(f"/mondays/{DAY}/large-orders", data=dict(invoice="111", product="22423", units="5", what="add"))
    assert answer.status_code == 422 and "not in the list" in answer.text
    assert everything(path) == before


def test_not_wanted_counts_as_zero_and_empty_does_not(client, path, week):  # noqa: F811
    come_in(client).post("/week", files=as_files(*week))
    wait_for(client)
    before = line(path, GAP)
    assert before["gap"] == GAP_WEEK and "the shelf may have been empty" in before["why"]
    page = client.get(f"/mondays/{DAY}/products/{GAP}").text
    assert "Was the shelf empty?" in page and "1 August 2011" in page
    where = f"/mondays/{DAY}/products/{GAP}/shelf"
    # Yes is what the plan assumes anyway, so nothing has to be made again.
    assert "Yes, it was empty" in client.post(where, data=dict(empty="yes")).text
    assert "Make the list again" not in client.get(f"/mondays/{DAY}").text
    client.post(where, data=dict(empty="no"))
    assert "was said to be not wanted" in client.get(f"/mondays/{DAY}").text
    other = line(path, "22423")
    first = client.get(f"/mondays/{DAY}").text
    changed = next(p for p in re.findall(r'name="q-(\w+)"', first) if p != "22423")
    client.post(f"/mondays/{DAY}", data={f"q-{changed}": "77"})
    make_again(client)
    after = line(path, GAP)
    assert after["need"] < before["need"] / 2 and after["gap"] is None and "shelf" not in after["why"]
    assert line(path, "22423") == other
    assert line(path, changed)["quantity"] == 77          # what the buyer changed stays
    assert "nobody wanted it" in client.get(f"/mondays/{DAY}/products/{GAP}").text
    assert client.post(where, data=dict(empty="yes")).status_code == 404


def test_an_answer_counts_only_from_the_monday_it_was_given(rows):
    """The past does not know it. Otherwise it would be a piece of the future in every older forecast."""
    told = pd.Timestamp("2011-08-15")
    plain, said = Sales(rows, "2011-09-05"), Sales(rows, "2011-09-05", shelf=[(GAP, pd.Timestamp(GAP_WEEK), told, False)])
    i, first = plain.products.index(GAP), plain.weeks.index(told)
    for t in range(1, len(plain.weeks) + 1):
        a, b = shelf_marks(plain, t), shelf_marks(said, t)
        if t < first:
            assert (a == b).all()
        else:
            assert a[i].any() and not b[i, plain.weeks.index(pd.Timestamp(GAP_WEEK)):].any()
            assert (np.delete(a, i, axis=0) == np.delete(b, i, axis=0)).all()


def test_the_page_of_a_product_shows_what_the_planner_knew(client, path, busy, rows):  # noqa: F811
    """The page looks at one product alone. It has to find the same weeks, large orders and marks as the plan of the whole shop."""
    come_in(client).post("/week", files=as_files(*busy))
    wait_for(client)
    with closing(store.connect(path)) as db:
        whole = Sales(store.sales_before(db, DAY), DAY)
        t = len(whole.weeks)
        ordinary, everything_, marks = whole.known(t, ordinary=True), whole.known(t), shelf_marks(whole, t)
        monday = db.execute("select * from monday where day = ?", (DAY,)).fetchone()
        for i, product in enumerate(whole.products):
            weeks = past_of(db, monday, product)
            assert [w["week"] for w in weeks] == whole.weeks[-26:]
            assert [w["units"] for w in weeks] == ordinary[i, -26:].tolist() and [w["gap"] for w in weeks] == marks[i, -26:].tolist()
            assert [w["large"] for w in weeks] == (everything_ - ordinary)[i, -26:].tolist()
            assert client.get(f"/mondays/{DAY}/products/{product}").status_code == 200
    print(f"\n{len(whole.products)} pages of products show the same 26 weeks as the planner")


def test_a_week_that_is_taken_back_leaves_nothing_behind(client, path, busy, week):  # noqa: F811
    come_in(client)
    before = everything(path)
    client.post("/week", files=as_files(*busy))
    wait_for(client)
    client.post(f"/mondays/{DAY}/large-orders", data=dict(invoice="800001", product="22423", units="300", what="add"))
    client.post(f"/mondays/{DAY}/products/{GAP}/shelf", data=dict(empty="no"))
    product = re.findall(r'name="q-(\w+)"', client.get(f"/mondays/{DAY}").text)[0]
    client.post(f"/mondays/{DAY}", data={f"q-{product}": "5"})
    page = client.get(f"/mondays/{DAY}/take-back").text
    assert "It cannot be undone" in page and "1 changed quantity" in page and "sales.xlsx" in page
    assert client.post(f"/mondays/{DAY}/take-back").url.path == "/week"
    after = everything(path)
    kept = {name: after.pop(name) for name in ("file", "taken_back")}
    assert after == {name: rows for name, rows in before.items() if name not in kept}
    assert len(kept["taken_back"]) == 1 and "by Priya" in client.get("/week").text
    # The right files of the same week are taken, and the list is the one without the wrong ones.
    client.post("/week", files=as_files(*week))
    assert wait_for(client) == "ready" and line(path, "22423")["extra"] == 0
    assert client.get("/mondays/2011-08-22/take-back").status_code == 404


def test_an_older_list_cannot_be_changed_any_more(client, path, busy, rows):  # noqa: F811
    come_in(client).post("/week", files=as_files(*busy))
    wait_for(client)
    following = rows[rows["at"] >= WEEK_OF + WEEK][list(COLUMNS.values())]
    sales = [[as_in_the_file(v) for v in r] for r in following.itertuples(index=False)]
    client.post("/week", files=as_files(sales, busy[1]))
    assert wait_for(client, "2011-09-05") == "ready"
    before = everything(path)
    page = client.get(f"/mondays/{DAY}").text
    assert "There is a newer list" in page and 'name="q-' not in page
    assert "Add to order" not in client.get(f"/mondays/{DAY}/large-orders").text
    for address, form in ((f"/mondays/{DAY}", {"q-22423": "1"}), (f"/mondays/{DAY}/again", {}), (f"/mondays/{DAY}/take-back", {}),
                          (f"/mondays/{DAY}/large-orders", dict(invoice="800001", product="22423", units="1", what="add")),
                          (f"/mondays/{DAY}/products/{GAP}/shelf", dict(empty="no"))):
        assert client.post(address, data=form).status_code == 409, address
    assert client.get(f"/mondays/{DAY}/take-back").status_code == 409
    assert everything(path) == before


def test_a_list_that_cannot_be_made_again_stays_as_it_was(client, path, week, monkeypatch):  # noqa: F811
    come_in(client).post("/week", files=as_files(*week))
    wait_for(client)
    client.post(f"/mondays/{DAY}/products/{GAP}/shelf", data=dict(empty="no"))
    before = line(path, "22423")
    monkeypatch.setattr("web.work.plan", lambda *a, **k: 1 / 0)
    make_again(client)
    assert line(path, "22423") == before and "could not be made again" in client.get(f"/mondays/{DAY}").text


def test_who_decided_is_kept(client, path, busy):  # noqa: F811
    come_in(client, OWNER).post("/week", files=as_files(*busy))
    wait_for(client)
    client.post(f"/mondays/{DAY}/large-orders", data=dict(invoice="800001", product="22423", units="300", what="add"))
    assert "Martin," in client.get("/large-orders").text and BUYER[0] not in client.get("/large-orders").text
