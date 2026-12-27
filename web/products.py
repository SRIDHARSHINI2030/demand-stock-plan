"""One product: its past, the range of the forecast, how the order came about, and weeks in which the shelf may have been empty."""
from urllib.parse import urlencode

import pandas as pd
from fastapi import APIRouter, Depends, Form, HTTPException, Request

from planner.history import shelf_marks
from planner.known import WEEK, Sales
from planner.reading import CANCELLATION, SALE
from web import store
from web.chart import range_chart, weeks_chart
from web.common import MATCH, ON_A_PAGE, database, go, like, open_monday, ready_monday, show, signed_in, turn

WEEKS = 26
SHOW = {"selling": "sells", "shelf": "gap is not null", "rest": "not sells"}
router = APIRouter(dependencies=[Depends(signed_in)])


@router.get("/products")
def newest_products(db=Depends(database)):
    last = store.newest(db)
    return go(f"/mondays/{last}/products" if last else "/week")


@router.get("/mondays/{day}/products")
def products(request: Request, part: str = "selling", find: str = "", page: int = 1, found=Depends(ready_monday), db=Depends(database)):
    part, find = part if part in SHOW else "selling", find[:100]
    day, word = found["day"], like(find)
    counts = {k: db.execute(f"select count(*) from line where {MATCH} and {rule}", (day, word, word)).fetchone()[0] for k, rule in SHOW.items()}
    page, last = turn(counts[part], page)
    lines = db.execute(f"select * from line where {MATCH} and {SHOW[part]} order by need * buy desc, goal * buy desc, product limit ? offset ?",
                       (day, word, word, ON_A_PAGE, (page - 1) * ON_A_PAGE)).fetchall()
    return show(request, "products.html", monday=found, lines=lines, counts=counts, part=part, find=find, page=page, last=last,
                here=lambda **change: "?" + urlencode(dict(part=part, find=find, page=page) | change))


def past_of(db, monday, product):
    """The last weeks of one product as they were known on this Monday, with the calendar and the rules of the planner."""
    day = monday["day"]
    end = int(pd.Timestamp(day).timestamp())
    rows = pd.read_sql_query("select invoice, product, units, at, price, customer, use from sale where product = ? and at < ? and use in (?, ?) "
                             "order by rowid", db, params=(product, end, SALE, CANCELLATION))
    rows["at"] = pd.to_datetime(rows["at"], unit="s")
    first = db.execute("select min(at) from sale where use = ?", (SALE,)).fetchone()[0]
    since = pd.Timestamp(first, unit="s").normalize()
    sales = Sales(rows, day, shut=store.shut_weeks(db), since=since - pd.Timedelta(days=since.day_of_week), shelf=store.shelf_answers(db, day))
    t = len(sales.weeks)
    ordinary, everything = sales.known(t, ordinary=True)[0], sales.known(t)[0]
    marks = shelf_marks(sales, t)[0]
    return [dict(week=sales.weeks[j], units=int(ordinary[j]), large=int(everything[j] - ordinary[j]), gap=bool(marks[j]))
            for j in range(max(0, t - WEEKS), t)]


def short(day):
    return f"{day.day} {day:%b}"


def in_pieces(weeks, span):
    """The past in pieces as long as the forecast, the last one up to yesterday."""
    out = []
    for end in range(len(weeks), span - 1, -span):
        piece = weeks[end - span:end]
        last = piece[-1]["week"] + WEEK - pd.Timedelta(days=1)
        out.insert(0, dict(words=f"to {short(last)}", whole=store.words(piece[0]["week"], last), units=sum(w["units"] for w in piece)))
    return out[-8:]


@router.get("/mondays/{day}/products/{product}")
def one_product(request: Request, product: str, found=Depends(ready_monday), db=Depends(database)):
    day = found["day"]
    line = db.execute("select * from line where day = ? and product = ?", (day, product)).fetchone()
    if line is None:
        raise HTTPException(404, "There is no product with this code in the list.")
    weeks, span = past_of(db, found, product), found["delivery"] + 1
    for week in weeks:
        week["first"] = short(week["week"])
    pieces = in_pieces(weeks, span)
    said = f"Likely need {line['need']:,}" + (f", in 8 of 10 cases {line['low']:,} to {line['high']:,}" if line["high"] is not None else "")
    highest = max(weeks, key=lambda w: w["units"])
    chart = weeks_chart(weeks, f"Units sold in each of the last {len(weeks)} weeks. Most were {highest['units']:,} in the week of "
                               f"{highest['first']}, last week {weeks[-1]['units']:,}. All numbers are in the table below.")
    words = f"{span} weeks together. {said}. The past is in the table below."
    future = range_chart(pieces, line["need"], line["low"], line["high"], words) if line["goal"] else None
    gap = [w for w in weeks if w["gap"]]
    answers = db.execute("select shelf.*, person.name from shelf join person on person.id = person where product = ? and day <= ? order by week desc",
                         (product, day)).fetchall()
    changes = db.execute("select change.*, person.name from change join person on person.id = person where day = ? and product = ? "
                         "order by change.rowid desc", (day, product)).fetchall()
    large = db.execute("select units, customer, extra from large_order where day = ? and product = ? order by units desc", (day, product)).fetchall()
    return show(request, "product.html", monday=found, line=line, weeks=weeks, chart=chart, future=future, pieces=pieces, span=span, large=large,
                gap=gap, answered=next((a for a in answers if a["week"] == line["gap"]), None), answers=answers, changes=changes,
                newest=day == store.newest(db), again=bool(store.changed_since(db, found)) and day == store.newest(db))


@router.post("/mondays/{day}/products/{product}/shelf")
def shelf(product: str, empty: str = Form(pattern="^(yes|no)$"), person=Depends(signed_in), found=Depends(open_monday), db=Depends(database)):
    line = db.execute("select gap from line where day = ? and product = ?", (found["day"], product)).fetchone()
    if line is None or line["gap"] is None:
        raise HTTPException(404, "There are no weeks without a sale to say something about.")
    store.answer(db, person["id"], found["day"], product, line["gap"], empty == "yes")
    return go(f"/mondays/{found['day']}/products/{product}#shelf")
