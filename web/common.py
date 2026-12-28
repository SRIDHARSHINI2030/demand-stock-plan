"""What all pages share: who is signed in, which Monday is meant, and how a page is shown."""
import pathlib
from contextlib import closing
from urllib.parse import quote

import pandas as pd
from fastapi import Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from web import accounts, store

HERE = pathlib.Path(__file__).parent
ON_A_PAGE = 50

pages = Jinja2Templates(HERE / "templates")
pages.env.filters["number"] = lambda n: f"{n:,}".replace("-", "−")
pages.env.filters["pounds"] = lambda n: f"{'−' if round(n) < 0 else ''}£{abs(n):,.0f}"
pages.env.filters["pence"] = lambda n: f"£{n:,.2f}"
pages.env.filters["percent"] = lambda n, places=0: f"{n * 100:.{places}f} %"
pages.env.filters["day"] = lambda d: store.words(pd.Timestamp(d))
pages.env.filters["short"] = lambda d: f"{pd.Timestamp(d).day} {pd.Timestamp(d):%b}"
pages.env.filters["path"] = lambda s: quote(s, safe="")


class NotSignedIn(Exception):
    pass


def database(request: Request):
    with closing(store.connect(request.app.state.path)) as db:
        yield db


def cookie_name(request):
    """Over https the browser itself makes sure that a cookie with this name came from here and only over https."""
    return "__Host-session" if request.url.scheme == "https" else "session"


def signed_in(request: Request, db=Depends(database)):
    person = accounts.who(db, request.cookies.get(cookie_name(request)))
    if person is None:
        raise NotSignedIn
    request.state.person = person
    return person


def owner_only(person=Depends(signed_in)):
    if person["role"] != "owner":
        raise HTTPException(403, "Only the owner can change this.")
    return person


def find_monday(day: str, db=Depends(database)):
    monday = db.execute("select * from monday where day = ?", (day,)).fetchone()
    if monday is None:
        raise HTTPException(404, "There is no list for this day.")
    return monday


def ready_monday(monday=Depends(find_monday)):
    if monday["state"] != "ready":
        raise HTTPException(404, "This list is not ready yet.")
    return monday


def open_monday(monday=Depends(ready_monday), db=Depends(database)):
    """Only the newest list can be changed. The older ones show what was decided then."""
    if monday["day"] != store.newest(db):
        raise HTTPException(409, "There is a newer list. This one shows what was decided then and cannot be changed any more.")
    return monday


async def sent_form(request: Request):
    return await request.form()


def show(request, template, status=200, **values):
    return pages.TemplateResponse(request, template, values | dict(person=getattr(request.state, "person", None)), status_code=status)


def go(address):
    return RedirectResponse(address, 303)


def like(find):
    """The pattern for a search in code or name. What the person types has no special signs."""
    return "%" + find.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


MATCH = "day = ? and (product like ? escape '\\' or name like ? escape '\\')"


def turn(count, page):
    """The page that is shown and the number of the last one."""
    last = max(1, -(-count // ON_A_PAGE))
    return min(max(page, 1), last), last
