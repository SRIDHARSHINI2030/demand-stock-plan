"""The owner's page: what each rule would have cost, and the assumptions behind it. The buyer can read it and not change it."""
import datetime
import json
import re

import pandas as pd
from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import JSONResponse

from planner.bench import Assumptions
from planner.groups import GROUPS
from planner.reading import FileProblem
from web import store
from web.common import database, go, owner_only, show, signed_in

# name, words, unit, smallest, largest, how many of it make 1 in the planner
FIELDS = (("margin", "Margin", "% of the price", 1, 95, 100), ("storage", "Storage", "% of the purchase value a year", 0, 200, 100),
          ("delivery", "Delivery time", "weeks", 1, 12, 1), ("lost", "Missed sales that are lost", "%", 0, 100, 100),
          ("smallest", "Smallest order", "£ for one product", 0, 1000, 1))
router = APIRouter(dependencies=[Depends(signed_in)])


def costs_page(request, db, problems=(), typed=None, status=200):
    setting = store.in_force(db)
    last = db.execute("select setting.*, person.name from setting left join person on person.id = person order by setting.id desc limit 1").fetchone()
    history = db.execute("select setting.*, person.name from setting left join person on person.id = person where setting.state = 'ready' "
                         "order by setting.id desc limit 10").fetchall()
    # The last costs that were worked out may belong to older assumptions. The page says which.
    shown = typed or {name: f"{last[name] * per:g}" for name, *_, per in FIELDS}
    today = store.last_week(db)
    shut = [r["week"] for r in db.execute("select week from shut where week > ? order by week", (today,))]
    reserves = {row["id"]: list(zip(GROUPS, json.loads(row["reserves"]), strict=True)) for row in history}
    return show(request, "costs.html", status, setting=setting, last=last, history=history, reserves=reserves, fields=FIELDS, typed=shown,
                result=json.loads(setting["result"]) if setting["result"] else None, shut=shut, problems=problems, ready=bool(today))


@router.get("/costs")
def costs(request: Request, db=Depends(database)):
    return costs_page(request, db)


@router.get("/costs/state")
def state(db=Depends(database)):
    return JSONResponse({"state": db.execute("select state from setting order by id desc limit 1").fetchone()[0]})


@router.post("/costs")
def change(request: Request, margin: str = Form("", max_length=20), storage: str = Form("", max_length=20),
           delivery: str = Form("", max_length=20), lost: str = Form("", max_length=20), smallest: str = Form("", max_length=20),
           person=Depends(owner_only), db=Depends(database)):
    typed = dict(margin=margin, storage=storage, delivery=delivery, lost=lost, smallest=smallest)
    typed = {name: value.strip().removesuffix("%").strip() for name, value in typed.items()}
    problems, values = [], {}
    for name, words, _, least, most, per in FIELDS:
        whole = name == "delivery"
        if not re.fullmatch(r"[0-9]{1,4}" if whole else r"[0-9]{1,4}(\.[0-9]{1,2})?", typed[name]) or not least <= float(typed[name]) <= most:
            problems.append(f"{words}: please write a {'whole ' if whole else ''}number from {least} to {most:,}.")
        else:
            values[name] = int(typed[name]) if whole else round(float(typed[name]) / per, 4)
    if not store.last_week(db):
        problems.append("There are no sales in the store yet.")
    if db.execute("select 1 from setting where state = 'working'").fetchone():
        problems.append("The last change is still being worked out. Please wait until it is ready.")
    if problems:
        return costs_page(request, db, [*problems, "Nothing was changed."], typed, 422)
    request.app.state.worker.work_out(store.add_setting(db, person["id"], Assumptions(**values)))
    return go("/costs")


@router.post("/costs/shut")
def shut(request: Request, week: str = Form("", max_length=20), person=Depends(owner_only), db=Depends(database)):
    try:
        if not store.last_week(db):
            raise FileProblem("There are no sales in the store yet.")
        store.add_shut(db, person["id"], pd.Timestamp(datetime.date.fromisoformat(week)))
    except (FileProblem, ValueError) as problem:
        words = str(problem) if isinstance(problem, FileProblem) else "Please choose a day in the week."
        return costs_page(request, db, [words, "Nothing was changed."], status=422)
    return go("/costs#shut")


@router.post("/costs/shut/remove")
def open_again(week: str = Form(max_length=20), person=Depends(owner_only), db=Depends(database)):
    if not store.remove_shut(db, week):
        raise HTTPException(404, "This week is not marked, or it is already over.")
    return go("/costs#shut")
