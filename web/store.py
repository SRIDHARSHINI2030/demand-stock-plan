"""Everything that is kept: sales rows with the day they came, stock counts, and the list of every Monday."""
import datetime
import hashlib
import pathlib
import sqlite3
from contextlib import closing

import pandas as pd

from planner.known import WEEK, following, monday_of
from planner.reading import CANCELLATION, SALE, FileProblem

TABLES = pathlib.Path(__file__).with_name("tables.sql")
SALE_COLUMNS = ["file", "sheet", "line", "invoice", "code", "product", "name", "units", "at", "price", "customer", "country", "use"]
LARGEST_ORDER = 1_000_000


def connect(path):
    # A request may move from one thread to another, but never uses its connection in two at once.
    db = sqlite3.connect(path, timeout=30, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("pragma foreign_keys = on")
    return db


def create(path):
    with closing(connect(path)) as db:
        db.execute("pragma journal_mode = wal")
        db.executescript(TABLES.read_text(encoding="utf-8"))


def now():
    return datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")


def text(day):
    return pd.Timestamp(day).date().isoformat()


def add_file(db, kind, name, raw, person, count):
    return db.execute("insert into file (kind, name, sha256, person, brought_at, row_count) values (?, ?, ?, ?, ?, ?)",
                      (kind, name[:200], hashlib.sha256(raw).hexdigest(), person, now(), count)).lastrowid


def add_sales(db, file, rows):
    rows = rows.assign(file=file, at=rows["at"].astype("datetime64[s]").astype("int64"))
    marks = ", ".join("?" * len(SALE_COLUMNS))
    values = rows[SALE_COLUMNS].astype(object).itertuples(index=False, name=None)
    db.executemany(f"insert into sale ({', '.join(SALE_COLUMNS)}) values ({marks})", values)


def next_week(db):
    """The week whose sales have not come yet. Weeks in which the shop was shut are passed over."""
    last = db.execute("select max(at) from sale").fetchone()[0]
    if last is None:
        return None
    return following(monday_of(pd.Series([pd.Timestamp(last, unit="s")]))[0])


def words(first, last=None):
    if last is None:
        return f"{first.day} {first:%B %Y}"
    return f"{first.day} {first:%B} to {last.day} {last:%B %Y}"


def check_week(rows, week):
    """The file has to hold exactly the week that comes next."""
    first, last, end = rows["at"].min(), rows["at"].max(), week + WEEK
    wanted = f"The next week is {words(week, end - pd.Timedelta(days=1))}."
    if last < week:
        raise FileProblem(f"The sales in this file, {words(first, last)}, are already in. {wanted}")
    if first >= end:
        raise FileProblem(f"This file has the sales of {words(first, last)}, so a week in between is missing. {wanted}")
    if first < week or last >= end:
        raise FileProblem(f"This file goes from {words(first)} to {words(last)}. It has to hold one week only. {wanted}")


def add_monday(db, person, sales, stock):
    """Saves both files of a week, or nothing. `sales` and `stock` are (file name, bytes, rows)."""
    week = next_week(db)
    check_week(sales[2], week)
    day = text(following(week))
    with db:
        sales_file = add_file(db, "sales", sales[0], sales[1], person, len(sales[2]))
        add_sales(db, sales_file, sales[2])
        stock_file = add_file(db, "stock", stock[0], stock[1], person, len(stock[2]))
        db.execute("insert into monday (day, state, sales_file, stock_file) values (?, 'working', ?, ?)", (day, sales_file, stock_file))
        db.executemany("insert into stock values (?, ?, ?, ?)",
                       ((day, r.product, int(r.in_stock), int(r.on_the_way)) for r in stock[2].itertuples()))
    return day


def sales_before(db, day):
    """The rows that the planner needs, as they were known on the morning of this day."""
    end = int(pd.Timestamp(day).timestamp())
    rows = pd.read_sql_query("select invoice, product, units, at, price, customer, use from sale where at < ? and use in (?, ?) order by rowid",
                             db, params=(end, SALE, CANCELLATION))
    rows["at"] = pd.to_datetime(rows["at"], unit="s")
    return rows


def names_before(db, day):
    """The latest name of each product."""
    end = int(pd.Timestamp(day).timestamp())
    found = db.execute("select product, name, max(at) from sale where use = ? and name <> '' and at < ? group by product", (SALE, end))
    return {r["product"]: r["name"] for r in found}


def stock_of(db, day):
    return pd.read_sql_query("select product, in_stock, on_the_way from stock where day = ?", db, params=(day,))


class Models:
    """Trained models, kept from one Monday to the next."""

    def __init__(self, db):
        self.db = db

    def get(self, key):
        found = self.db.execute("select words from model where key = ?", (key,)).fetchone()
        return found and found[0]

    def __setitem__(self, key, words):
        with self.db:
            self.db.execute("insert or ignore into model values (?, ?, ?)", (key, words, now()))


def units(number):
    return None if pd.isna(number) else int(number)


def save_plan(db, day, until, lines, large, names, assume, rule, reserve):
    with db:
        for table in ("line", "large_order"):
            db.execute(f"delete from {table} where day = ?", (day,))
        db.executemany(f"insert into line values ({', '.join('?' * 17)})", (
            (day, r.product, names.get(r.product, ""), round(r.price * (1 - assume.margin), 2), int(r.sells), int(r.counted),
             r.in_stock, r.on_the_way, r.group, r.need, units(r.low), units(r.high), r.reserve, r.goal,
             r.suggested, r.suggested, r.why) for r in lines.itertuples()))
        db.executemany("insert into large_order values (?, ?, ?, ?, ?, ?)", (
            (day, r.product, names.get(r.product, ""), r.units, r.usual, r.customer) for r in large.itertuples()))
        db.execute("update monday set state = 'ready', until = ?, made_at = ?, rule = ?, reserve = ?, "
                   "margin = ?, storage = ?, delivery = ?, lost = ? where day = ?",
                   (text(until), now(), rule, reserve, assume.margin, assume.storage, assume.delivery, assume.lost, day))


def change_quantities(db, day, person, wanted):
    """Saves the changed quantities and keeps what was there before. Returns how many were changed."""
    count = 0
    with db:
        for product, quantity in wanted.items():
            was = db.execute("select quantity from line where day = ? and product = ?", (day, product)).fetchone()
            if was is None or was[0] == quantity:
                continue
            db.execute("update line set quantity = ? where day = ? and product = ?", (quantity, day, product))
            db.execute("insert into change values (?, ?, ?, ?, ?, ?)", (day, product, person, now(), was[0], quantity))
            count += 1
    return count
