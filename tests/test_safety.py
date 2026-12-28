"""Passwords, cookies, hostile files, and two people or two clicks at the same moment."""
import io
import re
import zipfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

import openpyxl
import pytest
from fastapi.testclient import TestClient

from tests.office import BUYER, DAY, OWNER, as_files, wait_for
from tests.test_pages import HOME, client, come_in, count, past_store, path, week  # noqa: F401
from web import accounts, store

NEW = "three-odd-words-together"


@pytest.fixture
def another(client):  # noqa: F811
    """A second computer with the same office."""
    return TestClient(client.app, headers=HOME)


def change(client, old=BUYER[2], new=NEW, again=NEW):  # noqa: F811
    return client.post("/password", data=dict(old=old, new=new, again=again))


@pytest.mark.parametrize("form, answer", [
    (dict(old="not-the-right-one"), "The password that you use now is not right."), (dict(new="short", again="short"), "at least 12 characters"),
    (dict(again="three-odd-words-apart"), "are not the same"), (dict(new="1qaz2wsx3edc", again="1qaz2wsx3edc"), "one of the most used passwords")])
def test_a_password_that_is_not_changed(client, form, answer):  # noqa: F811
    page = change(come_in(client), **form)
    assert page.status_code == 422 and answer in page.text
    client.cookies.clear()
    come_in(client)


def test_a_changed_password(client, another):  # noqa: F811
    come_in(client), come_in(another)
    assert "Your password is changed" in change(client).text and client.get("/week").url.path == "/week"
    assert another.get("/week").url.path == "/sign-in"
    assert another.post("/sign-in", data=dict(name=BUYER[0], password=BUYER[2])).status_code == 401
    come_in(another, (BUYER[0], "buyer", NEW))


def test_guessing_the_old_password_ends_after_five_tries(client):  # noqa: F811
    come_in(client)
    assert [change(client, old=f"guess-number-{i}").status_code for i in range(6)] == [422] * 5 + [429]
    assert change(client).status_code == 429        # also with the right one


def test_the_list_of_used_passwords_is_long_enough():
    assert len(accounts.COMMON) >= 3000 and accounts.weakness("Password1234") and not accounts.weakness(NEW)


def test_signing_in_again_ends_the_visit_before(client, another):  # noqa: F811
    come_in(client)
    another.cookies.set("session", client.cookies["session"])
    come_in(client)
    assert client.get("/week").url.path == "/week" and another.get("/week").url.path == "/sign-in"


def test_over_https_only(client):  # noqa: F811
    safe = TestClient(client.app, base_url="https://testserver", headers={"origin": "https://testserver"})
    answer = safe.post("/sign-in", data=dict(name=BUYER[0], password=BUYER[2]), follow_redirects=False)
    cookie = answer.headers["set-cookie"]
    assert cookie.startswith("__Host-session=") and "Secure" in cookie and "HttpOnly" in cookie and "Domain" not in cookie
    assert answer.headers["strict-transport-security"] == "max-age=31536000" and safe.get("/week").url.path == "/week"
    assert safe.post("/sign-out", follow_redirects=False).headers["clear-site-data"] and safe.get("/week").url.path == "/sign-in"
    assert "strict-transport-security" not in client.get("/sign-in").headers


def test_one_password_for_many_names(client):  # noqa: F811
    answers = [client.post("/sign-in", data=dict(name=f"Name {i}", password="a-likely-password")).status_code for i in range(32)]
    assert answers == [401] * 30 + [429] * 2


def test_twenty_tries_at_the_same_moment(path):  # noqa: F811
    def one(i):
        with closing(store.connect(path)) as db:
            return accounts.sign_in(db, BUYER[0], f"guess-number-{i}", "10.0.0.9")
    with ThreadPoolExecutor(20) as pool:
        assert sorted(map(str, pool.map(one, range(20)))) == ["None"] * 5 + ["wait"] * 15


def test_a_double_click_brings_the_week_once(client, another, path, week):  # noqa: F811
    come_in(client), come_in(another)
    same = as_files(*week)
    with ThreadPoolExecutor(2) as pool:
        answers = list(pool.map(lambda c: c.post("/week", files=same, follow_redirects=False), (client, another)))
    assert [(a.status_code, a.headers["location"]) for a in answers] == [(303, f"/mondays/{DAY}")] * 2
    assert wait_for(client) == "ready"
    before = count(path)
    assert client.post("/week", files=same, follow_redirects=False).headers["location"] == f"/mondays/{DAY}"
    assert count(path) == before


def test_two_people_change_the_same_list(client, another, path, week):  # noqa: F811
    come_in(client).post("/week", files=as_files(*week))
    assert wait_for(client) == "ready"
    come_in(another, OWNER)

    def form(page):
        return dict(re.findall(r'name="(s-\w+)" value="(\d+)"', page.text)) | {
            name: re.search(rf'name="{name}" value="(\d+)"', page.text)[1] for name in re.findall(r'name="(q-\w+)"', page.text)}
    hers, his = form(client.get(f"/mondays/{DAY}")), form(another.get(f"/mondays/{DAY}"))
    first, second, third = [name for name in hers if name.startswith("q-")][:3]
    assert "2 quantities saved" in another.post(f"/mondays/{DAY}", data=his | {first: "111", second: "222"}).text

    # The page of the buyer still shows the old numbers. What she did not touch stays as the owner wrote it.
    assert "1 quantity saved" in client.post(f"/mondays/{DAY}", data=hers | {third: "333"}).text
    now = form(client.get(f"/mondays/{DAY}"))
    assert (now[first], now[second], now[third]) == ("111", "222", "333")

    page = client.post(f"/mondays/{DAY}", data=hers | {first: "555"})
    assert page.status_code == 409 and f"{OWNER[0]} has set 111 meanwhile. You wrote 555." in page.text and form(page)[first] == "555"
    assert form(client.get(f"/mondays/{DAY}"))[first] == "111"
    assert "1 quantity saved" in client.post(f"/mondays/{DAY}", data=form(page)).text          # she has seen it and still wants hers
    assert form(client.get(f"/mondays/{DAY}"))[first] == "555"


def test_text_in_a_file_stays_text(client, week):  # noqa: F811
    """A name in the shop system can hold anything. It may neither run in the browser nor be calculated by Excel."""
    evil = '"><script>alert(1)</script><img src=x onerror=alert(2)>'
    sales, stock = week
    day = sales[-1][4]
    more = [["900001", "22423", evil, 1900, day, 12.75, 14646, evil],
            ["900002", "99999X", '=HYPERLINK("http://x.example","y")', 3, day, 2.5, 14646, evil],
            [evil[:30], "85123A", evil, 4, day, 2.95, None, evil]]
    come_in(client).post("/week", files=as_files([*sales, *more], stock))
    assert wait_for(client) == "ready"
    base = f"/mondays/{DAY}"
    pages = [client.get(a).text for a in (base, f"{base}?find={evil}", f"{base}/products/22423", f"{base}/products?find={evil}",
                                          f"{base}/large-orders", f"{base}/set-aside", f"{base}/products/{evil}", "/week")]
    pages.append(client.post(base, data={"q-22423": evil}).text)
    pages.append(client.post("/week", files={"sales": (evil + ".xls", b"x"), "stock": (evil, b"x")}).text)
    pages.append(client.post("/sign-in", data=dict(name=evil, password="x")).text)
    assert "&lt;script&gt;" in "".join(pages)
    assert not [p for p in pages if "<script>" in p or "<img" in p]
    book = openpyxl.load_workbook(io.BytesIO(client.get(f"{base}/order-list.xlsx").content))
    cells = [c for sheet in book for row in sheet.iter_rows() for c in row]
    assert "f" not in {c.data_type for c in cells} and any(str(c.value).startswith("=HYPERLINK") for c in cells)


def packed(name, raw, times=1):
    for _ in range(times):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr(name, raw)
        raw = out.getvalue()
    return raw


@pytest.mark.parametrize("name, times, answer", [
    ("sales.xlsx", 1500, "no single Excel workbook"), ("sales.zip", 1, "is not an Excel workbook"), ("sales.xls", 0, "is not an Excel workbook"),
    ("", 0, "please choose a file")])
def test_files_that_are_something_else(client, path, week, name, times, answer):  # noqa: F811
    come_in(client)
    before = count(path)
    files = as_files(*week) | {"sales": (name or "x", packed("sales.xlsx", as_files(*week)["sales"][1], times))}
    if not name:
        files["sales"] = ("", b"")
    page = client.post("/week", files=files)
    assert page.status_code == 422 and (answer in page.text or not name) and count(path) == before
