"""Work that takes longer than a page may: the list of a Monday, and what each rule would have cost. One thing at a time."""
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from planner.costing import work_out
from planner.decide import RULE
from planner.known import Sales
from planner.plan import large_orders, plan
from web import store

log = logging.getLogger("uvicorn.error")


def make_list(path, day):
    with closing(store.connect(path)) as db:
        try:
            setting, shut, not_wanted = store.in_force(db), store.shut_weeks(db), store.unwanted(db, day)
            sales = Sales(store.sales_before(db, day), day, shut=shut, shelf=store.shelf_answers(db, day))
            _, until, lines = plan(sales, store.stock_of(db, day), store.assumptions(setting), store.Models(db), json.loads(setting["reserves"]))
            store.save_plan(db, day, until, lines, large_orders(sales), store.names_before(db, day), RULE, setting, shut, not_wanted)
        except Exception:
            log.exception("The list for %s could not be made", day)
            with db:
                before = db.execute("select 1 from line where day = ?", (day,)).fetchone()
                db.execute("update monday set state = ?, trouble = ? where day = ?",
                           ("ready", "The list could not be made again. This is the one from before.", day) if before else ("failed", None, day))


def cost(path, number):
    with closing(store.connect(path)) as db:
        try:
            setting = db.execute("select * from setting where id = ?", (number,)).fetchone()
            day = store.newest(db)
            sales = Sales(store.sales_before(db, day), day, shut=store.shut_weeks(db), shelf=store.shelf_answers(db, day))
            store.save_result(db, number, work_out(sales, store.assumptions(setting), store.Models(db)))
        except Exception:
            log.exception("The costs could not be worked out")
            with db:
                db.execute("update setting set state = 'failed' where id = ?", (number,))


class Worker:
    def __init__(self, path):
        self.path = path
        self.pool = ThreadPoolExecutor(max_workers=1)

    def add(self, day):
        self.pool.submit(make_list, self.path, day)

    def work_out(self, number):
        self.pool.submit(cost, self.path, number)

    def go_on(self):
        """What was being worked on when the program stopped is done again."""
        with closing(store.connect(self.path)) as db:
            for row in db.execute("select day from monday where state = 'working' order by day").fetchall():
                self.add(row["day"])
            for row in db.execute("select id from setting where state = 'working' order by id").fetchall():
                self.work_out(row["id"])
