"""The buyer's week: bring files, the order list, very large orders, and taking a week back."""
import re
from itertools import accumulate
from urllib.parse import urlencode

import pandas as pd
from fastapi import APIRouter, Depends, Form, Request, UploadFile
from fastapi.responses import JSONResponse, Response

from planner.reading import FileProblem, read_sales, read_stock, sort_rows
from web import store
from web.common import MATCH, ON_A_PAGE, database, find_monday, go, like, open_monday, ready_monday, sent_form, show, signed_in, turn
from web.excel import order_list

LARGEST_FILE = 20 * 1024 * 1024
SHOW = {"order": "(quantity > 0 or suggested > 0 or extra > 0)", "enough": "(sells and quantity = 0 and suggested = 0 and extra = 0)",
        "rest": "(not sells and quantity = 0 and extra = 0)"}
MOST_VALUE_FIRST = "order by (suggested + extra) * buy desc, goal * buy desc, product"
router = APIRouter(dependencies=[Depends(signed_in)])


def read_upload(upload, read, what):
    """The rows of a brought file. The problem names the file, so the buyer knows which of the two to correct."""
    if not upload.filename:
        raise FileProblem(f"{what}: please choose a file.")
    if not upload.filename.lower().endswith(".xlsx"):
        raise FileProblem(f"{what}: “{upload.filename[:60]}” is not an Excel workbook. Please save it as .xlsx.")
    raw = upload.file.read(LARGEST_FILE + 1)
    if len(raw) > LARGEST_FILE:
        raise FileProblem(f"{what}: this file is larger than 20 MB.")
    try:
        return upload.filename, raw, read(raw)
    except FileProblem as problem:
        raise FileProblem(f"{what}: {problem}") from problem


@router.get("/")
def start(db=Depends(database)):
    last = store.newest(db)
    return go(f"/mondays/{last}" if last else "/week")


def week_page(request, db, problems=(), status=200):
    week = store.next_week(db)
    mondays = db.execute("select monday.day, monday.state, person.name as brought_by, "
                         "(select count(*) from line where line.day = monday.day and quantity + extra > 0) as to_order "
                         "from monday join file on file.id = monday.sales_file left join person on person.id = file.person "
                         "order by monday.day desc limit 60").fetchall()
    back = db.execute("select taken_back.*, person.name from taken_back join person on person.id = person "
                      "order by taken_back.at desc limit 5").fetchall()
    return show(request, "week.html", status, problems=problems, mondays=mondays, back=back,
                week=week and store.words(week, week + pd.Timedelta(days=6)),
                monday=week and store.words(store.following(week, store.shut_weeks(db))))


@router.get("/week")
def week(request: Request, db=Depends(database)):
    return week_page(request, db)


@router.post("/week")
def bring(request: Request, sales: UploadFile, stock: UploadFile, person=Depends(signed_in), db=Depends(database)):
    problems, read = [], []
    for upload, reader, what in ((sales, lambda raw: sort_rows(read_sales(raw)), "Sales"), (stock, read_stock, "Stock count")):
        try:
            read.append(read_upload(upload, reader, what))
        except FileProblem as problem:
            problems.append(str(problem))
    if not problems:
        try:
            day = store.add_monday(db, person["id"], *read)
        except store.AlreadyBrought as same:         # a double click, or the page was sent again
            return go(f"/mondays/{same}")
        except FileProblem as problem:
            problems.append(f"Sales: {problem}")
    if problems:
        return week_page(request, db, problems, 422)
    request.app.state.worker.add(day)
    return go(f"/mondays/{day}")


@router.get("/mondays/{day}/state")
def state(monday=Depends(find_monday)):
    return JSONResponse({"state": monday["state"]})


def monday_page(request, db, monday, which, find, page, problems=(), typed=None, saved=None, status=200):
    day = monday["day"]
    if monday["state"] != "ready":
        return show(request, "wait.html", monday=monday)
    which = which if which in SHOW else "order"
    word = like(find)
    counts = {k: db.execute(f"select count(*) from line where {MATCH} and {rule}", (day, word, word)).fetchone()[0] for k, rule in SHOW.items()}
    page, last = turn(counts[which], page)
    lines = db.execute(f"select * from line where {MATCH} and {SHOW[which]} {MOST_VALUE_FIRST} limit ? offset ?",
                       (day, word, word, ON_A_PAGE, (page - 1) * ON_A_PAGE)).fetchall()
    whole = db.execute("select sum(quantity + extra > 0) as products, coalesce(sum((quantity + extra) * buy), 0) as value, "
                       "sum(sells and not counted) as missing, sum(gap is not null) as gaps from line where day = ?", (day,)).fetchone()
    values = [r[0] for r in db.execute("select (quantity + extra) * buy as value from line where day = ? and quantity + extra > 0 "
                                       "order by value desc", (day,))]
    half = next((n for n, reached in enumerate(accumulate(values), 1) if reached >= sum(values) / 2), 0)
    aside = db.execute("select count(*) from sale where file = ? and use not in ('sale', 'cancellation')", (monday["sales_file"],)).fetchone()[0]
    large = db.execute("select count(*) as number, sum(extra is null) as open, sum(extra > 0) as added from large_order where day = ?",
                       (day,)).fetchone()
    newest = day == store.newest(db)
    return show(request, "monday.html", status, monday=monday, lines=lines, counts=counts, which=which, find=find, page=page, last=last,
                whole=whole, half=half, aside=aside, large=large, newest=newest, changed=store.changed_since(db, monday) if newest else [],
                here=lambda **change: "?" + urlencode(dict(show=which, find=find, page=page) | change),
                problems=problems, typed=typed or {}, saved=saved)


@router.get("/mondays/{day}")
def monday(request: Request, show: str = "order", find: str = "", page: int = 1, saved: int | None = None,
           found=Depends(find_monday), db=Depends(database)):
    return monday_page(request, db, found, show, find[:100], page, saved=saved)


@router.post("/mondays/{day}")
def change(request: Request, person=Depends(signed_in), found=Depends(open_monday), db=Depends(database), form=Depends(sent_form)):
    which, find, page = str(form.get("show", "order")), str(form.get("find", ""))[:100], str(form.get("page", "1"))
    page, after = (int(p) if re.fullmatch(r"[0-9]{1,6}", p) else 1 for p in (page, str(form.get("go", page))))
    typed = {key[2:]: str(value).strip() for key, value in form.items() if key.startswith("q-")}
    wrong = {k: v for k, v in typed.items() if not is_quantity(v)}
    if wrong:
        problems = [f"{k}: {not_a_quantity(v)}" for k, v in wrong.items()]
        return monday_page(request, db, found, which, find, page, [*problems, "Nothing was saved."], typed, status=422)
    seen = {key[2:]: str(value) for key, value in form.items() if key.startswith("s-")}
    touched = {k: int(v) for k, v in typed.items() if v != seen.get(k)}
    try:
        count = store.change_quantities(db, found["day"], person["id"], touched, seen)
    except store.ChangedMeanwhile as others:
        problems = [f"{o['name']} {o['product']}: {o['who'] or 'The new list'} has set {o['quantity']:,} meanwhile. "
                    f"You wrote {touched[o['product']]:,}." for o in others.args[0]]
        problems += ["Nothing was saved yet. Your numbers are still in the list. Press “Save quantities” again if yours are right."]
        return monday_page(request, db, found, which, find, page, problems, {k: str(v) for k, v in touched.items()}, status=409)
    return go(f"/mondays/{found['day']}?" + urlencode(dict(show=which, find=find, page=after, saved=count)))


def is_quantity(typed):
    return bool(re.fullmatch(r"[0-9]{1,7}", typed)) and int(typed) <= store.LARGEST_ORDER


def not_a_quantity(typed):
    return f"“{typed}” is not a quantity. Please write a whole number from 0 to {store.LARGEST_ORDER:,}."


@router.post("/mondays/{day}/again")
def make_again(request: Request, found=Depends(open_monday), db=Depends(database)):
    """Makes the newest list again if something has changed since. Changed quantities stay."""
    if store.changed_since(db, found):
        store.start_again(db, found["day"])
        request.app.state.worker.add(found["day"])
    return go(f"/mondays/{found['day']}")


@router.get("/mondays/{day}/order-list.xlsx")
def download(person=Depends(signed_in), found=Depends(ready_monday), db=Depends(database)):
    lines = db.execute(f"select * from line where day = ? {MOST_VALUE_FIRST}", (found["day"],)).fetchall()
    return Response(order_list(found, lines, person["name"]), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="order-list-{found["day"]}.xlsx"'})


@router.get("/mondays/{day}/set-aside")
def set_aside(request: Request, found=Depends(find_monday), db=Depends(database)):
    uses = db.execute("select use, count(*) as rows, sum(units) as units, sum(units * price) as value from sale where file = ? "
                      "group by use order by rows desc", (found["sales_file"],)).fetchall()
    rows = db.execute("select line, invoice, code, name, units, price, use from sale where file = ? and use not in ('sale', 'cancellation') "
                      "order by line limit 500", (found["sales_file"],)).fetchall()
    return show(request, "set_aside.html", monday=found, uses=uses, rows=rows)


@router.get("/large-orders")
def newest_large_orders(db=Depends(database)):
    last = store.newest(db)
    return go(f"/mondays/{last}/large-orders" if last else "/week")


def large_page(request, db, monday, problems=(), typed=None, status=200):
    orders = db.execute("select large_order.*, person.name as by, line.buy from large_order join line using (day, product) "
                        "left join person on person.id = large_order.person where day = ? "
                        "order by large_order.units * line.buy desc, product, invoice", (monday["day"],)).fetchall()
    return show(request, "large_orders.html", status, monday=monday, orders=orders, newest=monday["day"] == store.newest(db), problems=problems,
                typed=typed or {})


@router.get("/mondays/{day}/large-orders")
def large_orders(request: Request, found=Depends(ready_monday), db=Depends(database)):
    return large_page(request, db, found)


@router.post("/mondays/{day}/large-orders")
def decide(request: Request, invoice: str = Form(max_length=40), product: str = Form(max_length=40), units: str = Form("", max_length=20),
           what: str = Form(pattern="^(add|leave)$"), person=Depends(signed_in), found=Depends(open_monday), db=Depends(database)):
    units = "0" if what == "leave" else units.strip()
    if not is_quantity(units) or (what == "add" and int(units) == 0):
        words = not_a_quantity(units) if not is_quantity(units) else "To add nothing, please press “Leave out”."
        return large_page(request, db, found, [f"{product}: {words}", "Nothing was saved."], {(invoice, product): units}, 422)
    if not store.decide_large(db, person["id"], found["day"], invoice, product, int(units)):
        return large_page(request, db, found, ["This order is not in the list."], status=422)
    return go(f"/mondays/{found['day']}/large-orders#{invoice}-{product}")


@router.get("/mondays/{day}/take-back")
def ask_take_back(request: Request, found=Depends(find_monday), db=Depends(database)):
    if found["day"] != store.newest(db):
        return show(request, "problem.html", 409, title="Too late", text="Only the last week can be taken back.")
    files = db.execute("select kind, name, row_count from file where id in (?, ?) order by kind",
                       (found["sales_file"], found["stock_file"])).fetchall()
    changes = db.execute("select count(*) from change where day = ?", (found["day"],)).fetchone()[0]
    return show(request, "take_back.html", monday=found, files=files, changes=changes)


@router.post("/mondays/{day}/take-back")
def take_back(request: Request, person=Depends(signed_in), found=Depends(find_monday), db=Depends(database)):
    if found["day"] != store.newest(db):
        return show(request, "problem.html", 409, title="Too late", text="Only the last week can be taken back.")
    if found["state"] == "working":
        return show(request, "problem.html", 409, title="One moment", text="The list is being made. Please wait until it is ready.")
    store.take_back(db, person["id"], found["day"])
    return go("/week")
