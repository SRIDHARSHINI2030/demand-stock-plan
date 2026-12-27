"""The owner's page: assumptions, reserves that fit them, the cost of each rule, and weeks in which the shop is shut."""
import json
import re
from contextlib import closing
from dataclasses import replace
from datetime import date

import numpy as np
import pandas as pd
import pytest

from planner.bench import Assumptions, Past, goals, replay, total, waits
from planner.costing import work_out
from planner.decide import decide
from planner.groups import groups
from planner.known import Sales
from planner.plan import plan
from scripts.demo_files import generated_stock
from tests.office import DAY, OWNER, WEEK_OF, as_files, moved, wait_for
from tests.plain import costs as plain_costs
from tests.test_addresses import everything
from tests.test_decisions import line, make_again
from tests.test_pages import client, come_in, past_store, path, week  # noqa: F401
from web import store

GOOD = dict(margin="50", storage="25", delivery="2", lost="100", smallest="0")


def wait_for_costs(client):  # noqa: F811
    for _ in range(2400):
        state = client.get("/costs/state").json()["state"]
        if state != "working":
            return state
        import time
        time.sleep(0.1)
    raise AssertionError("The costs were not ready in time")


def last_setting(path):  # noqa: F811
    with closing(store.connect(path)) as db:
        return dict(db.execute("select * from setting order by id desc").fetchone())


def test_new_assumptions_count_from_the_next_list_on(client, path, week):  # noqa: F811
    come_in(client, OWNER).post("/week", files=as_files(*week))
    wait_for(client)
    before = line(path, "22423")
    client.post(f"/mondays/{DAY}", data={"q-22423": "11"})
    assert "not been worked out yet" in client.get("/costs").text
    answer = client.post("/costs", data=GOOD | dict(margin="40 %", delivery="4", smallest="5"))
    assert "being worked out" in answer.text or wait_for_costs(client)
    assert wait_for_costs(client) == "ready"
    setting = last_setting(path)
    assert (setting["margin"], setting["storage"], setting["delivery"], setting["lost"], setting["smallest"]) == (0.4, 0.25, 4, 1.0, 5.0)

    # The page shows what the planner works out for the same sales.
    with closing(store.connect(path)) as db:
        sales = Sales(store.sales_before(db, DAY), DAY)
    result = work_out(sales, Assumptions(margin=0.4, delivery=4, smallest=5.0))
    assert json.loads(setting["result"]) == json.loads(json.dumps(result)) and tuple(json.loads(setting["reserves"])) == result["reserves"]
    page = client.get("/costs").text
    for row in result["rows"]:
        assert row["name"] in page and f"£{row['total']:,.0f}" in page

    # The list of today stays as it is until somebody asks for a new one.
    assert line(path, "22423") == before | dict(quantity=11)
    assert "the owner has set other assumptions" in client.get(f"/mondays/{DAY}").text
    make_again(client)
    after = line(path, "22423")
    assert after["quantity"] == 11 and after["need"] > 1.5 * before["need"] and after["buy"] == pytest.approx(before["buy"] * 1.2, abs=0.01)
    assert "Likely need, 5 weeks" in client.get(f"/mondays/{DAY}").text and "Make the list again" not in client.get(f"/mondays/{DAY}").text


@pytest.mark.parametrize("wrong", ["margin 0", "margin 96", "margin half", "storage -1", "storage 201", "delivery 0", "delivery 1.5", "delivery 13",
                                   "lost 101", "lost ", "smallest 1001", "smallest 1e2"])
def test_wrong_assumptions_change_nothing(client, path, wrong):  # noqa: F811
    come_in(client, OWNER)
    before, (name, value) = everything(path), wrong.split(" ")
    answer = client.post("/costs", data=GOOD | {name: value})
    assert answer.status_code == 422 and "Nothing was changed" in answer.text and everything(path) == before


def test_two_changes_at_once_and_a_failure(client, path, monkeypatch):  # noqa: F811
    come_in(client, OWNER)
    monkeypatch.setattr(client.app.state.worker, "work_out", lambda number: None)
    client.post("/costs", data=GOOD | dict(margin="40"))
    answer = client.post("/costs", data=GOOD | dict(margin="30"))
    assert answer.status_code == 422 and "still being worked out" in answer.text
    # While it is being worked out and after a failure the old assumptions count.
    monkeypatch.setattr("web.work.work_out", lambda *a, **k: 1 / 0)
    from web.work import cost
    cost(path, last_setting(path)["id"])
    assert "could not be worked out" in client.get("/costs").text
    with closing(store.connect(path)) as db:
        assert store.in_force(db)["margin"] == 0.5


def test_a_week_in_which_the_shop_is_shut(client, path, week):  # noqa: F811
    come_in(client, OWNER)
    # Wednesday, 24 August 2011, lies in the week that comes next. So the week after it is the next one.
    assert "22 August to 28 August 2011" in client.get("/week").text
    assert "Week of 22 August 2011" in client.post("/costs/shut", data=dict(week="2011-08-24")).text
    page = client.get("/week").text
    assert "29 August to 4 September 2011" in page and "Monday, 5 September 2011" in page
    answer = client.post("/week", files=as_files(*week))
    assert answer.status_code == 422 and "marked as shut in the week of 22 August 2011" in answer.text
    assert client.post("/costs/shut/remove", data=dict(week="2011-08-22")).status_code == 200
    client.post("/week", files=as_files(*week))
    assert wait_for(client) == "ready"
    first = line(path, "22423")
    # An order from 29 August has to last until 19 September. A week in between makes that longer, a week in December does not.
    client.post("/costs/shut", data=dict(week="2011-12-26"))
    assert "Make the list again" not in client.get(f"/mondays/{DAY}").text
    client.post("/costs/shut", data=dict(week="2011-09-06"))
    assert "shop is shut have changed" in client.get(f"/mondays/{DAY}").text
    make_again(client)
    assert "last until 26 September 2011" in client.get(f"/mondays/{DAY}").text
    assert line(path, "22423")["need"] == first["need"]       # still three weeks in which the shop sells
    before = everything(path)
    for day, words in (("2011-08-15", "already over"), ("2015-01-01", "more than two years"), ("", "choose a day"), ("yesterday", "choose a day")):
        answer = client.post("/costs/shut", data=dict(week=day))
        assert answer.status_code == 422 and words in answer.text, day
    assert client.post("/costs/shut/remove", data=dict(week="2010-12-27")).status_code == 404      # over long ago
    assert everything(path) == before


def test_a_file_from_a_shut_week_later_on(client, path, week):  # noqa: F811
    come_in(client, OWNER).post("/costs/shut", data=dict(week="2011-08-29"))
    client.post("/week", files=as_files(*week))
    assert wait_for(client, "2011-09-05") == "ready"       # the Monday after 22 August is now 5 September
    answer = client.post("/week", files=as_files(moved(week[0], 7), week[1]))
    assert answer.status_code == 422 and "marked as shut in the week of 29 August 2011" in answer.text


@pytest.mark.parametrize("change", [dict(delivery=1), dict(delivery=4, margin=0.4), dict(smallest=10.0), dict(margin=0.6, storage=0.35, lost=0.5)],
                         ids=lambda c: ", ".join(f"{k} {v}" for k, v in c.items()))
def test_a_list_with_other_assumptions_is_what_the_bench_would_order(rows, sales, change):
    assume, monday, reserves = replace(Assumptions(), **change), pd.Timestamp("2011-06-27"), (0.5, 1.0, 2.25, 3.0)
    known = Sales(rows, monday)
    stock = generated_stock(known, assume)
    lines = plan(known, stock, assume, reserves=reserves)[2]
    past, t = Past(sales), sales.weeks.index(monday)
    whole = decide(sales, past, assume.span, [t], reserves)
    place = [past.products.index(p) for p in lines["product"]]
    on_hand = (lines.in_stock + lines.on_the_way).to_numpy()
    wanted = np.maximum(whole.goal[place, t] - on_hand, 0)
    small = waits(wanted, on_hand, whole.said[place, t], lines.price.to_numpy() * (1 - assume.margin), assume)
    assert (lines.suggested == np.where(small, 0, wanted)).all() and (lines.waits == small).all()
    assert ("waits" in " ".join(lines.why)) == bool(assume.smallest)


def test_a_small_order_waits_only_while_the_need_is_covered():
    """Goal 10, likely need 6, £1 a piece, smallest order £5."""
    assume = Assumptions(smallest=5.0)
    on_hand, order = np.array([8, 6, 5, 4, 0]), np.array([2, 4, 5, 6, 10])
    assert waits(order, on_hand, np.full(5, 6.0), np.ones(5), assume).tolist() == [True, True, False, False, False]
    # At 50 pence the order of 6 is worth £3, but there is less in stock than the likely need. So it does not wait.
    assert waits(np.array([6]), np.array([4]), np.array([6.0]), np.array([0.5]), assume).tolist() == [False]


def test_the_costs_on_the_page_are_those_of_the_second_calculation(rows, sales):
    result = work_out(sales)
    assert (result["first"], result["last"], result["weeks"]) == ("2010-08-30", "2011-08-29", 52)
    habit = result["rows"][0]
    second = plain_costs(rows, date(2011, 9, 5), date(2010, 8, 30), "last", 0.0)
    assert [habit[k] for k in ("missed", "storage", "cleared")] == pytest.approx(second, abs=0.005)
    past = Past(sales)
    whole = decide(sales, past, 3, reserves=result["reserves"])
    start = len(past.weeks) - 52
    assert result["rows"][-1]["total"] == pytest.approx(total(replay(past, whole.goal, start, len(past.weeks))))
    # No other choice of a single reserve is cheaper than the one that was found, group by group.
    group, best = groups(past), result["rows"][-1]["total"]
    for g in range(4):
        for other in (0.0, 1.0, 2.0, 3.0, 4.0):
            times = [other if i == g else r for i, r in enumerate(result["reserves"])]
            assert total(replay(past, goals(past, whole.said, whole.usual * np.array(times)[group], 1), start, len(past.weeks))) >= best - 0.005
    print(f"\nHabit £{habit['total']:,.2f}, twice the same. The plan £{best:,.2f}")


def test_too_little_past_is_said(rows):
    with pytest.raises(ValueError, match="At least 18 weeks"):
        work_out(Sales(rows[rows["at"] < "2010-02-01"], "2010-02-01"))


def test_the_numbers_on_the_page_have_the_right_signs(client):  # noqa: F811
    page = come_in(client, OWNER).get("/costs").text
    assert re.search(r'name="margin" value="50"', page) and re.search(r'name="lost" value="100"', page)
    assert WEEK_OF.day == 22
