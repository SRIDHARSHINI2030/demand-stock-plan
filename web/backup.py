"""Copies the store into another folder, also while somebody works with the pages.

python -m web.backup D:/copies

The copy has the day in its name. To go back to it, stop the program, delete planner.db-wal and planner.db-shm in the folder
data if they are there, and put the copy in the place of planner.db.
"""
import os
import pathlib
import sqlite3
import sys
from contextlib import closing
from datetime import date


def back_up(path, folder, day=None):
    if not os.path.exists(path):
        raise SystemExit(f"There is no store at {path}.")
    folder = pathlib.Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    copy = folder / f"planner-{day or date.today()}.db"
    part = copy.with_suffix(".part")
    part.unlink(missing_ok=True)
    with closing(sqlite3.connect(path)) as db, closing(sqlite3.connect(part)) as new:
        db.backup(new)
        if new.execute("pragma integrity_check").fetchone()[0] != "ok":
            raise SystemExit("The copy is damaged. Please look at the disk.")
    part.replace(copy)
    return copy


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    copy = back_up(os.environ.get("DATABASE", "data/planner.db"), sys.argv[1])
    print(f"{copy}, {copy.stat().st_size / 2**20:.0f} MB")
