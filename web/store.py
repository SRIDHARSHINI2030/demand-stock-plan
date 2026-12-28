"""Everything that is kept: sales rows with the day they came, stock counts, the assumptions, and the list of every Monday."""
import datetime
import hashlib
import json
import pathlib
import sqlite3
from contextlib import closing

import pandas as pd

from planner.bench import Assumptions
from planner.decide import RESERVES
from planner.groups import GROUPS
from planner.known import SHUT, WEEK, following, monday_of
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
        with db:
            if not db.execute("select count(*) from setting").fetchone()[0]:
                # The two weeks without a sale in the file of the shop. The owner adds the next ones.
                db.executemany("insert into shut (week, at) values (?, ?)", ((text(week), now()) for week in SHUT))
                usual = Assumptions()
                db.execute("insert into setting (at, ready_at, state, margin, storage, delivery, lost, smallest, reserves) "
                           "values (?, ?, 'ready', ?, ?, ?, ?, ?, ?)", (now(), now(), usual.margin, usual.storage, usual.delivery, usual.lost,
                                                                        usual.smallest, json.dumps(RESERVES)))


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


def shut_weeks(db):
    return frozenset(pd.Timestamp(r["week"]) for r in db.execute("select week from shut"))


def add_shut(db, person, day):
    """The week of this day. Only a week whose sales have not come yet can be marked."""
    week = monday_of(pd.Series([pd.Timestamp(day)]))[0]
    if week < next_week(db):
        raise FileProblem(f"The week of {words(week)} is already over. Only a coming week can be marked.")
    if week > next_week(db) + 104 * WEEK:
        raise FileProblem(f"The week of {words(week)} is more than two years away. Please check the date.")
    with db:
        db.execute("insert or ignore into shut values (?, ?, ?)", (text(week), person, now()))
    return week


def remove_shut(db, week):
    """A week that is over stays as it was."""
    coming = db.execute("select 1 from shut where week = ? and week > ?", (week, last_week(db))).fetchone()
    if coming:
        with db:
            db.execute("delete from shut where week = ?", (week,))
    return bool(coming)


def last_week(db):
    last = db.execute("select max(at) from sale").fetchone()[0]
    return text(monday_of(pd.Series([pd.Timestamp(last, unit="s")]))[0]) if last else ""


def next_week(db):
    """The week whose sales have not come yet. Weeks in which the shop was shut are passed over."""
    last = db.execute("select max(at) from sale").fetchone()[0]
    if last is None:
        return None
    return following(monday_of(pd.Series([pd.Timestamp(last, unit="s")]))[0], shut_weeks(db))


def words(first, last=None):
    if last is None:
        return f"{first.day} {first:%B %Y}"
    return f"{first.day} {first:%B} to {last.day} {last:%B %Y}"


def check_week(rows, week, shut=()):
    """The file has to hold exactly the week that comes next."""
    first, last, end = rows["at"].min(), rows["at"].max(), week + WEEK
    wanted = f"The next week is {words(week, end - pd.Timedelta(days=1))}."
    if monday_of(pd.Series([first]))[0] in shut:
        raise FileProblem(f"The shop is marked as shut in the week of {words(monday_of(pd.Series([first]))[0])}. "
                          "If it did sell, the owner can take the mark away on the page Costs.")
    if last < week:
        raise FileProblem(f"The sales in this file, {words(first, last)}, are already in. {wanted}")
    if first >= end:
        raise FileProblem(f"This file has the sales of {words(first, last)}, so a week in between is missing. {wanted}")
    if first < week or last >= end:
        raise FileProblem(f"This file goes from {words(first)} to {words(last)}. It has to hold one week only. {wanted}")


class AlreadyBrought(Exception):
    """The same two files made the newest list. It carries the day of that list."""


def add_monday(db, person, sales, stock):
    """Saves both files of a week, or nothing. `sales` and `stock` are (file name, bytes, rows)."""
    with db:
        db.execute("begin immediate")          # two at the same moment take turns, or both would think the week is still missing
        last = db.execute("select day, sold.sha256 as sales, counted.sha256 as stock from monday join file as sold on sold.id = sales_file "
                          "join file as counted on counted.id = stock_file order by day desc limit 1").fetchone()
        if last and (last["sales"], last["stock"]) == tuple(hashlib.sha256(raw).hexdigest() for raw in (sales[1], stock[1])):
            raise AlreadyBrought(last["day"])
        week = next_week(db)
        shut = shut_weeks(db)
        check_week(sales[2], week, shut)
        day = text(following(week, shut))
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


def newest(db):
    """The day of the last list. Only this one can still be changed."""
    return db.execute("select max(day) from monday").fetchone()[0]


def in_force(db):
    """The last assumptions that are worked out."""
    return db.execute("select * from setting where state = 'ready' order by id desc").fetchone()


def assumptions(setting):
    return Assumptions(**{name: setting[name] for name in ("margin", "storage", "delivery", "lost", "smallest")})


def add_setting(db, person, assume):
    """New assumptions. They count as soon as the reserves for them are worked out."""
    with db:
        return db.execute("insert into setting (person, at, state, margin, storage, delivery, lost, smallest, reserves) "
                          "values (?, ?, 'working', ?, ?, ?, ?, ?, ?)",
                          (person, now(), assume.margin, assume.storage, assume.delivery, assume.lost, assume.smallest,
                           in_force(db)["reserves"])).lastrowid


def save_result(db, setting, result):
    with db:
        db.execute("update setting set state = 'ready', ready_at = ?, reserves = ?, result = ? where id = ?",
                   (now(), json.dumps(result["reserves"]), json.dumps(result), setting))


def shelf_answers(db, day):
    """What the buyer said about gaps, for the planner."""
    found = db.execute("select * from shelf where day <= ? order by product, week", (day,))
    return [(r["product"], pd.Timestamp(r["week"]), pd.Timestamp(r["day"]), bool(r["empty"])) for r in found]


def answer(db, person, day, product, week, empty):
    with db:
        db.execute("insert or replace into shelf values (?, ?, ?, ?, ?, ?)", (product, week, int(empty), day, person, now()))


def changed_since(db, monday):
    """What has changed since this list was made, in words. Empty if a new one would be the same."""
    found, setting = [], in_force(db)
    if any(setting[name] != monday[name] for name in ("margin", "storage", "delivery", "lost", "smallest")) or words_of(setting) != monday["reserve"]:
        found.append("the owner has set other assumptions")
    # A shut week matters only if this order has to last through it.
    if shut_until(shut_weeks(db), monday["day"], monday["until"]) != monday["shut"]:
        found.append("the weeks in which the shop is shut have changed")
    if unwanted(db, monday["day"]) != monday["unwanted"]:
        found.append("a product was said to be not wanted in some weeks")
    return found


def shut_until(shut, day, until):
    return " ".join(week for week in sorted(map(text, shut)) if day <= week <= until)


def unwanted(db, day):
    return " ".join(f"{r['product']}:{r['week']}" for r in db.execute(
        "select product, week from shelf where day <= ? and not empty order by product, week", (day,)))


def words_of(setting):
    return ", ".join(f"{group} {times:g}" for group, times in zip(GROUPS, json.loads(setting["reserves"]), strict=True))


def save_plan(db, day, until, lines, large, names, rule, setting, shut, not_wanted):
    """Saves the list and what it was made with. If there was one before, the changed quantities and the decisions stay."""
    with db:
        kept = db.execute("select product, quantity from line where day = ? and quantity <> suggested", (day,)).fetchall()
        decided = db.execute("select extra, person, at, day, invoice, product from large_order where day = ? and extra is not null",
                             (day,)).fetchall()
        for table in ("line", "large_order"):
            db.execute(f"delete from {table} where day = ?", (day,))
        db.executemany(f"insert into line values ({', '.join('?' * 19)})", (
            (day, r.product, names.get(r.product, ""), round(r.price * (1 - setting["margin"]), 2), int(r.sells), int(r.counted),
             r.in_stock, r.on_the_way, r.group, r.need, units(r.low), units(r.high), r.reserve, r.goal,
             r.suggested, r.suggested, r.why, None if pd.isna(r.gap) else text(r.gap), 0) for r in lines.itertuples()))
        db.executemany("insert into large_order (day, invoice, product, name, units, usual, customer, before, again, last) "
                       "values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (
            (day, r.invoice, r.product, names.get(r.product, ""), r.units, r.usual, r.customer, r.before, r.again,
             None if pd.isna(r.last) else text(r.last)) for r in large.itertuples()))
        db.executemany("update line set quantity = ? where day = ? and product = ?", ((r["quantity"], day, r["product"]) for r in kept))
        db.executemany("update large_order set extra = ?, person = ?, at = ? where day = ? and invoice = ? and product = ?", map(tuple, decided))
        count_extra(db, day)
        db.execute("update monday set state = 'ready', until = ?, made_at = ?, rule = ?, reserve = ?, "
                   "margin = ?, storage = ?, delivery = ?, lost = ?, smallest = ?, shut = ?, unwanted = ?, trouble = null where day = ?",
                   (text(until), now(), rule, words_of(setting), setting["margin"], setting["storage"], setting["delivery"], setting["lost"],
                    setting["smallest"], shut_until(shut, day, text(until)), not_wanted, day))


def count_extra(db, day):
    db.execute("update line set extra = (select coalesce(sum(extra), 0) from large_order o where o.day = line.day and o.product = line.product) "
               "where day = ?", (day,))


def decide_large(db, person, day, invoice, product, extra):
    """How many units the buyer orders for this very large order on top. Returns whether there is such an order."""
    with db:
        found = db.execute("update large_order set extra = ?, person = ?, at = ? where day = ? and invoice = ? and product = ?",
                           (extra, person, now(), day, invoice, product)).rowcount
        count_extra(db, day)
    return bool(found)


def take_back(db, person, day):
    """Removes the last week: its sales, the stock count, the list and what was changed in it. Who did it stays."""
    with db:
        monday = db.execute("select * from monday where day = ?", (day,)).fetchone()
        changes = db.execute("select count(*) from change where day = ?", (day,)).fetchone()[0]
        db.execute("insert into taken_back values (?, ?, ?, ?, ?, ?)", (day, person, now(), monday["sales_file"], monday["stock_file"], changes))
        for table in ("line", "large_order", "stock", "change", "shelf", "monday"):
            db.execute(f"delete from {table} where day = ?", (day,))
        db.execute("delete from sale where file = ?", (monday["sales_file"],))


class ChangedMeanwhile(Exception):
    """Somebody else has changed the same quantities since the page was opened. It carries the lines."""


def change_quantities(db, day, person, wanted, seen=None):
    """Saves the changed quantities and keeps what was there before. Returns how many were changed.

    `seen` is what stood on the page when it was opened. A quantity that has another value by now is not overwritten unseen.
    """
    count = 0
    with db:
        db.execute("begin immediate")
        others = []
        for product, quantity in wanted.items() if seen else ():
            line = db.execute("select product, name, quantity, (select person.name from change join person on person.id = change.person "
                              "where change.day = line.day and change.product = line.product order by change.rowid desc limit 1) as who "
                              "from line where day = ? and product = ?", (day, product)).fetchone()
            if line and str(line["quantity"]) not in (seen.get(product, ""), str(quantity)):
                others.append(line)
        if others:
            raise ChangedMeanwhile(others)
        for product, quantity in wanted.items():
            was = db.execute("select quantity from line where day = ? and product = ?", (day, product)).fetchone()
            if was is None or was[0] == quantity:
                continue
            db.execute("update line set quantity = ? where day = ? and product = ?", (quantity, day, product))
            db.execute("insert into change values (?, ?, ?, ?, ?, ?)", (day, product, person, now(), was[0], quantity))
            count += 1
    return count


def start_again(db, day):
    with db:
        db.execute("update monday set state = 'working' where day = ?", (day,))
