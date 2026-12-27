"""The pages of the buyer and the owner."""
import pathlib
import re
from contextlib import asynccontextmanager, closing
from itertools import accumulate
from urllib.parse import urlencode, urlsplit

import pandas as pd
from fastapi import Depends, FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as AnyHTTPException

from planner.reading import FileProblem, read_sales, read_stock, sort_rows
from web import accounts, store
from web.excel import order_list
from web.work import Worker

HERE = pathlib.Path(__file__).parent
LARGEST_FILE = 20 * 1024 * 1024
ON_A_PAGE = 50
SHOW = {"order": "(quantity > 0 or suggested > 0)", "enough": "(sells and quantity = 0 and suggested = 0)", "rest": "(not sells and quantity = 0)"}
MOST_VALUE_FIRST = "order by suggested * buy desc, goal * buy desc, product"
HEADERS = {
    "Content-Security-Policy": "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self'; "
                               "form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
    "X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin", "Cache-Control": "no-store"}

pages = Jinja2Templates(HERE / "templates")
pages.env.filters["number"] = lambda n: f"{n:,}".replace("-", "−")
pages.env.filters["pounds"] = lambda n: f"{'−' if round(n) < 0 else ''}£{abs(n):,.0f}"
pages.env.filters["day"] = lambda d: store.words(pd.Timestamp(d))


class NotSignedIn(Exception):
    pass


def database(request: Request):
    with closing(store.connect(request.app.state.path)) as db:
        yield db


def signed_in(request: Request, db=Depends(database)):
    person = accounts.who(db, request.cookies.get("session"))
    if person is None:
        raise NotSignedIn
    request.state.person = person
    return person


def find_monday(day: str, db=Depends(database)):
    monday = db.execute("select * from monday where day = ?", (day,)).fetchone()
    if monday is None:
        raise HTTPException(404, "There is no list for this day.")
    return monday


async def sent_form(request: Request):
    return await request.form()


def show(request, template, status=200, **values):
    return pages.TemplateResponse(request, template, values | dict(person=getattr(request.state, "person", None)), status_code=status)


def go(address):
    return RedirectResponse(address, 303)


def read_upload(upload, read, what):
    """The rows of a brought file. The problem names the file, so the buyer knows which of the two to correct."""
    if not upload.filename:
        raise FileProblem(f"{what}: please choose a file.")
    raw = upload.file.read(LARGEST_FILE + 1)
    if len(raw) > LARGEST_FILE:
        raise FileProblem(f"{what}: this file is larger than 20 MB.")
    try:
        return upload.filename, raw, read(raw)
    except FileProblem as problem:
        raise FileProblem(f"{what}: {problem}") from problem


def create_app(path):
    @asynccontextmanager
    async def life(app):
        store.create(path)
        app.state.worker = Worker(path)
        app.state.worker.go_on()
        yield
        app.state.worker.pool.shutdown(cancel_futures=True)

    app = FastAPI(lifespan=life, docs_url=None, redoc_url=None, openapi_url=None, max_body_size=2 * LARGEST_FILE + 10_000)
    app.state.path = path
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")

    @app.middleware("http")
    async def guard(request, call_next):
        if request.method == "POST":
            # A form on another website must not be able to send anything in the name of the buyer.
            if urlsplit(request.headers.get("origin", "")).netloc != request.headers.get("host"):
                return show(request, "problem.html", 403, title="Not allowed", text="This form was not sent from this website.")
        response = await call_next(request)
        for name, value in HEADERS.items():
            response.headers.setdefault(name, value)
        return response

    @app.exception_handler(NotSignedIn)
    async def to_the_door(request, _):
        return go("/sign-in")

    @app.exception_handler(AnyHTTPException)
    async def problem(request, error):
        title, text = {404: ("Not found", "There is nothing at this address."), 413: ("Too large", "The two files together may have 40 MB at most.")
                       }.get(error.status_code, ("This did not work", "The page cannot be used in this way."))
        if error.status_code == 404 and error.detail != "Not Found":
            text = error.detail
        return show(request, "problem.html", error.status_code, title=title, text=text)

    @app.get("/sign-in")
    def door(request: Request):
        return show(request, "sign_in.html", name="")

    @app.post("/sign-in")
    def come_in(request: Request, name: str = Form("", max_length=100), password: str = Form("", max_length=200), db=Depends(database)):
        cookie = accounts.sign_in(db, name.strip(), password, request.client.host)
        if cookie in (None, "wait"):
            words = "Too many wrong tries. Please wait 15 minutes." if cookie else "The name or the password is not right."
            return show(request, "sign_in.html", 429 if cookie else 401, name=name, problem=words)
        response = go("/")
        response.set_cookie("session", cookie, max_age=accounts.HOURS * 3600, httponly=True, samesite="lax", secure=request.url.scheme == "https")
        return response

    @app.post("/sign-out")
    def leave(request: Request, person=Depends(signed_in), db=Depends(database)):
        accounts.sign_out(db, request.cookies["session"])
        response = go("/sign-in")
        response.delete_cookie("session")
        return response

    @app.get("/")
    def start(person=Depends(signed_in), db=Depends(database)):
        last = db.execute("select max(day) from monday").fetchone()[0]
        return go(f"/mondays/{last}" if last else "/week")

    def week_page(request, db, problems=(), status=200):
        week = store.next_week(db)
        mondays = db.execute("select monday.day, monday.state, person.name as brought_by, "
                             "(select count(*) from line where line.day = monday.day and quantity > 0) as to_order "
                             "from monday join file on file.id = monday.sales_file left join person on person.id = file.person "
                             "order by monday.day desc limit 60").fetchall()
        return show(request, "week.html", status, problems=problems, mondays=mondays, week=week and store.words(week, week + pd.Timedelta(days=6)),
                    monday=week and store.words(store.following(week)))

    @app.get("/week")
    def week(request: Request, person=Depends(signed_in), db=Depends(database)):
        return week_page(request, db)

    @app.post("/week")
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
            except FileProblem as problem:
                problems.append(f"Sales: {problem}")
        if problems:
            return week_page(request, db, problems, 422)
        request.app.state.worker.add(day)
        return go(f"/mondays/{day}")

    @app.get("/mondays/{day}/state")
    def state(person=Depends(signed_in), monday=Depends(find_monday)):
        return JSONResponse({"state": monday["state"]})

    def monday_page(request, db, monday, which, find, page, problems=(), typed=None, saved=None, status=200):
        day = monday["day"]
        if monday["state"] != "ready":
            return show(request, "wait.html", monday=monday)
        which = which if which in SHOW else "order"
        like = "%" + find.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        match = "day = ? and (product like ? escape '\\' or name like ? escape '\\')"
        counts = {k: db.execute(f"select count(*) from line where {match} and {rule}", (day, like, like)).fetchone()[0] for k, rule in SHOW.items()}
        last = max(1, -(-counts[which] // ON_A_PAGE))
        page = min(max(page, 1), last)
        lines = db.execute(f"select * from line where {match} and {SHOW[which]} {MOST_VALUE_FIRST} limit ? offset ?",
                           (day, like, like, ON_A_PAGE, (page - 1) * ON_A_PAGE)).fetchall()
        whole = db.execute("select sum(quantity > 0) as products, coalesce(sum(quantity * buy), 0) as value, "
                           "sum(sells and not counted) as missing from line where day = ?", (day,)).fetchone()
        values = sorted((r[0] for r in db.execute("select quantity * buy from line where day = ? and quantity > 0", (day,))), reverse=True)
        half = next((n for n, reached in enumerate(accumulate(values), 1) if reached >= sum(values) / 2), 0)
        aside = db.execute("select count(*) from sale where file = ? and use not in ('sale', 'cancellation')", (monday["sales_file"],)).fetchone()[0]
        large = db.execute("select * from large_order where day = ? order by units desc", (day,)).fetchall()
        return show(request, "monday.html", status, monday=monday, lines=lines, counts=counts, which=which, find=find, page=page, last=last,
                    whole=whole, half=half, aside=aside, large=large,
                    here=lambda **change: "?" + urlencode(dict(show=which, find=find, page=page) | change),
                    problems=problems, typed=typed or {}, saved=saved)

    @app.get("/mondays/{day}")
    def monday(request: Request, show: str = "order", find: str = "", page: int = 1, saved: int | None = None,
               person=Depends(signed_in), found=Depends(find_monday), db=Depends(database)):
        return monday_page(request, db, found, show, find[:100], page, saved=saved)

    @app.post("/mondays/{day}")
    def change(request: Request, person=Depends(signed_in), found=Depends(find_monday), db=Depends(database), form=Depends(sent_form)):
        which, find, page = str(form.get("show", "order")), str(form.get("find", ""))[:100], str(form.get("page", "1"))
        page, after = (int(p) if re.fullmatch(r"[0-9]{1,6}", p) else 1 for p in (page, str(form.get("go", page))))
        typed = {key[2:]: str(value).strip() for key, value in form.items() if key.startswith("q-")}
        wrong = {k: v for k, v in typed.items() if not re.fullmatch(r"[0-9]{1,7}", v) or int(v) > store.LARGEST_ORDER}
        if wrong:
            problems = [f"{k}: “{v}” is not a quantity. Please write a whole number from 0 to {store.LARGEST_ORDER:,}." for k, v in wrong.items()]
            return monday_page(request, db, found, which, find, page, [*problems, "Nothing was saved."], typed, status=422)
        count = store.change_quantities(db, found["day"], person["id"], {k: int(v) for k, v in typed.items()})
        return go(f"/mondays/{found['day']}?" + urlencode(dict(show=which, find=find, page=after, saved=count)))

    @app.get("/mondays/{day}/order-list.xlsx")
    def download(person=Depends(signed_in), found=Depends(find_monday), db=Depends(database)):
        if found["state"] != "ready":
            raise HTTPException(404, "This list is not ready yet.")
        lines = db.execute(f"select * from line where day = ? {MOST_VALUE_FIRST}", (found["day"],)).fetchall()
        return Response(order_list(found, lines, person["name"]), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        headers={"Content-Disposition": f'attachment; filename="order-list-{found["day"]}.xlsx"'})

    @app.get("/mondays/{day}/set-aside")
    def set_aside(request: Request, person=Depends(signed_in), found=Depends(find_monday), db=Depends(database)):
        uses = db.execute("select use, count(*) as rows, sum(units) as units, sum(units * price) as value from sale where file = ? "
                          "group by use order by rows desc", (found["sales_file"],)).fetchall()
        rows = db.execute("select line, invoice, code, name, units, price, use from sale where file = ? and use not in ('sale', 'cancellation') "
                          "order by line limit 500", (found["sales_file"],)).fetchall()
        return show(request, "set_aside.html", monday=found, uses=uses, rows=rows)

    return app
