"""Prepares the store once: the sales up to a Monday, one buyer and one owner.

python -m web.setup data/online+retail+ii.zip 2011-08-22

The sales from that Monday on are not read into the store. The buyer brings them week by week. Passwords are asked for
and are not shown.
"""
import getpass
import os
import pathlib
import sys
from contextlib import closing

import pandas as pd

from planner.reading import open_file, read_sales, sort_rows
from web import accounts, store


def set_up(path, name, raw, until, people):
    rows = sort_rows(read_sales(raw))
    rows = rows[rows["at"] < pd.Timestamp(until)]
    store.create(path)
    with closing(store.connect(path)) as db:
        if db.execute("select count(*) from file").fetchone()[0]:
            raise SystemExit(f"{path} already has sales. Nothing was changed.")
        with db:
            store.add_sales(db, store.add_file(db, "history", name, raw, None, len(rows)), rows)
        for person in people:
            accounts.add_person(db, *person)
    return len(rows)


def ask_password(name):
    while True:
        password = getpass.getpass(f"Password for {name}, at least {accounts.SHORTEST} characters: ")
        problem = accounts.weakness(password)
        if not problem and password == getpass.getpass("Once more: "):
            return password
        print(problem or "The two are not the same.")


def ask(role):
    while not (name := input(f"Name of the {role}: ").strip()):
        print("A name is needed.")
    return name, role, ask_password(name)


if __name__ == "__main__":
    source, until = sys.argv[1:]
    if pd.Timestamp(until).day_of_week != 0:
        raise SystemExit(f"{until} is not a Monday.")
    people = [ask("buyer"), ask("owner")]
    path = os.environ.get("DATABASE", "data/planner.db")
    count = set_up(path, pathlib.Path(source).name, open_file(source), until, people)
    print(f"{count:,} rows are in {path}. Start the pages with: uvicorn web.main:app")
