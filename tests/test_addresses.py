"""Buyer, owner and a stranger try every address of the program (criterion 13)."""
import re
from contextlib import closing

import pytest

from tests.office import BUYER, DAY, OWNER, as_files, wait_for
from tests.test_pages import HOME, client, come_in, past_store, path, week  # noqa: F401  the same office for all tests with pages
from web import store

OPEN = {("GET", "/sign-in"), ("POST", "/sign-in")}
OLD = "2011-08-01"
# What comes back, for the buyer and for the owner. 422 is a form without its fields: the person may use the address.
ANSWERS = {
    ("POST", "/sign-out"): (303, 303),
    ("GET", "/password"): (200, 200),
    ("POST", "/password"): (422, 422),
    ("GET", "/"): (303, 303),
    ("GET", "/week"): (200, 200),
    ("POST", "/week"): (422, 422),
    ("GET", "/mondays/{day}"): (200, 200),
    ("POST", "/mondays/{day}"): (303, 303),
    ("GET", "/mondays/{day}/state"): (200, 200),
    ("POST", "/mondays/{day}/again"): (303, 303),
    ("GET", "/mondays/{day}/order-list.xlsx"): (200, 200),
    ("GET", "/mondays/{day}/set-aside"): (200, 200),
    ("GET", "/large-orders"): (303, 303),
    ("GET", "/mondays/{day}/large-orders"): (200, 200),
    ("POST", "/mondays/{day}/large-orders"): (422, 422),
    ("GET", "/products"): (303, 303),
    ("GET", "/mondays/{day}/products"): (200, 200),
    ("GET", "/mondays/{day}/products/{product}"): (200, 200),
    ("POST", "/mondays/{day}/products/{product}/shelf"): (422, 422),
    ("GET", "/costs"): (200, 200),
    ("GET", "/costs/state"): (200, 200),
    ("POST", "/costs"): (403, 422),
    ("POST", "/costs/shut"): (403, 422),
    ("POST", "/costs/shut/remove"): (403, 422),
    ("GET", "/mondays/{day}/take-back"): (200, 200),
    ("POST", "/mondays/{day}/take-back"): (303, 303),
}


def addresses(app):
    """Every address and method that the program knows, also those in its parts."""
    found = set()
    for route in app.routes:
        for one in [route, *getattr(getattr(route, "original_router", None), "routes", [])]:
            found |= {(method, one.path) for method in getattr(one, "methods", None) or () if method != "HEAD"}
    return found


def ask(client, method, address, **more):  # noqa: F811
    return client.request(method, address.replace("{day}", DAY).replace("{product}", "22423"), follow_redirects=False, **more)


def everything(path):  # noqa: F811
    """The whole store except who is signed in, to see that nothing has changed."""
    with closing(store.connect(path)) as db:
        names = [r[0] for r in db.execute("select name from sqlite_master where type = 'table' and name not in ('session', 'attempt', 'model')")]
        return {name: [tuple(r) for r in db.execute(f"select * from {name}")] for name in names}


@pytest.fixture
def with_list(client, week):  # noqa: F811
    come_in(client).post("/week", files=as_files(*week))
    assert wait_for(client) == "ready"
    client.post("/sign-out")
    client.cookies.clear()
    return client


def test_no_address_is_missing_in_this_test(client):  # noqa: F811
    assert addresses(client.app) == OPEN | set(ANSWERS)


def test_strangers_get_nothing(with_list, path):  # noqa: F811
    before, tried = everything(path), 0
    for method, address in ANSWERS:
        for cookie in ({}, {"cookie": "session=not-a-real-one"}):
            answer = ask(with_list, method, address, headers=cookie)
            assert answer.status_code == 303 and answer.headers["location"] == "/sign-in", (method, address)
            tried += 1
    assert everything(path) == before
    print(f"\n{tried} tries without a sign-in on {len(ANSWERS)} addresses, all sent to the sign-in page, nothing changed")


@pytest.mark.parametrize("number, who", [(0, BUYER), (1, OWNER)], ids=["buyer", "owner"])
def test_buyer_and_owner_on_every_address(with_list, path, number, who):  # noqa: F811
    come_in(with_list, who)
    for (method, address), answers in ANSWERS.items():
        if address in ("/sign-out", "/mondays/{day}/take-back"):
            continue        # these two end the visit or the list, so they come last
        assert ask(with_list, method, address).status_code == answers[number], (method, address)
    for method, address in (("GET", "/mondays/{day}/take-back"), ("POST", "/mondays/{day}/take-back"), ("POST", "/sign-out")):
        assert ask(with_list, method, address).status_code == ANSWERS[method, address][number], (method, address)
    assert ask(with_list, "GET", "/week").status_code == 303
    print(f"\n{who[1]}: {len(ANSWERS)} addresses, each answered as planned")


def test_the_buyer_cannot_change_what_belongs_to_the_owner(with_list, path):  # noqa: F811
    """With complete and correct forms, not only with empty ones."""
    come_in(with_list)
    before = everything(path)
    forms = {"/costs": dict(margin="10", storage="1", delivery="8", lost="0", smallest="50"), "/costs/shut": dict(week="2011-12-26"),
             "/costs/shut/remove": dict(week="2011-12-26")}
    for address, form in forms.items():
        answer = with_list.post(address, data=form)
        assert answer.status_code == 403 and "Only the owner can change this" in answer.text
    assert everything(path) == before
    page = with_list.get("/costs").text
    assert "Only the owner can change these" in page and 'action="/costs"' not in page and "Mark as shut" not in page


def test_an_incomplete_form_gets_a_page_and_not_technical_words(with_list):
    come_in(with_list, OWNER)
    for method, address in ANSWERS:
        answer = ask(with_list, method, address) if method == "POST" and "take-back" not in address and address != "/sign-out" else None
        if answer is not None and answer.status_code == 422:
            assert answer.headers["content-type"].startswith("text/html") and "loc" not in re.sub("<[^>]*>", "", answer.text), address


def test_no_page_is_shown_in_a_strange_frame_or_kept_by_the_browser(with_list):
    come_in(with_list)
    for method, address in ANSWERS:
        if method == "GET":
            answer = ask(with_list, method, address)
            assert answer.headers["cache-control"] == "no-store" and "frame-ancestors 'none'" in answer.headers["content-security-policy"]
            assert not re.search(r"<script(?![^>]*src=)|\son\w+=|style=", answer.text if "html" in answer.headers.get("content-type", "") else "")
