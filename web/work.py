"""Makes the list of a Monday outside of the request, one at a time. It takes up to a minute."""
import logging
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from planner.bench import Assumptions
from planner.decide import RESERVES, RULE
from planner.groups import GROUPS
from planner.known import Sales
from planner.plan import large_orders, plan
from web import store

log = logging.getLogger("uvicorn.error")


def make_list(path, day):
    with closing(store.connect(path)) as db:
        try:
            sales = Sales(store.sales_before(db, day), day)
            assume = Assumptions()
            reserve = ", ".join(f"{group} {times:g}" for group, times in zip(GROUPS, RESERVES, strict=True))
            _, until, lines = plan(sales, store.stock_of(db, day), assume, store.Models(db))
            store.save_plan(db, day, until, lines, large_orders(sales), store.names_before(db, day), assume, RULE, reserve)
        except Exception:
            log.exception("The list for %s could not be made", day)
            with db:
                db.execute("update monday set state = 'failed' where day = ?", (day,))


class Worker:
    def __init__(self, path):
        self.path = path
        self.pool = ThreadPoolExecutor(max_workers=1)

    def add(self, day):
        self.pool.submit(make_list, self.path, day)

    def go_on(self):
        """Lists that were being made when the program stopped are made again."""
        with closing(store.connect(self.path)) as db:
            for row in db.execute("select day from monday where state = 'working' order by day"):
                self.add(row["day"])
