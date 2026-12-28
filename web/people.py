"""Who may sign in. For the person who looks after the program.

python -m web.people                          who is there
python -m web.people add buyer                a new buyer, or "add owner"
python -m web.people password "Priya Shah"    a new password, and signed out everywhere
python -m web.people stop "Priya Shah"        no longer gets in. What she changed keeps her name
"""
import os
import sys
from contextlib import closing

from web import accounts, store
from web.setup import ask, ask_password

ROLES = ("buyer", "owner")


def find(db, name):
    person = db.execute("select id, name, role from person where name = ?", (name,)).fetchone()
    if not person:
        raise SystemExit(f"There is nobody called {name}. Nothing was changed.")
    return person


def set_password(db, name, password):
    """With an empty password nobody can sign in."""
    person = find(db, name)
    with db:
        db.execute("update person set password = ? where id = ?", (accounts.scramble(password) if password else "", person["id"]))
        db.execute("delete from session where person = ?", (person["id"],))


def main(path, words):
    if not os.path.exists(path):
        raise SystemExit(f"There is no store at {path}. Start with python -m web.setup.")
    with closing(store.connect(path)) as db:
        match words:
            case []:
                for p in db.execute("select name, role, password from person order by name"):
                    print(f"{p['name']}, {p['role']}" + ("" if p["password"] else ", stopped"))
            case ["add", role] if role in ROLES:
                name, role, password = ask(role)
                if db.execute("select 1 from person where name = ?", (name,)).fetchone():
                    raise SystemExit(f"{name} is there already. Nothing was changed.")
                accounts.add_person(db, name, role, password)
                print(f"{name} can sign in as {role}.")
            case ["password", name]:
                set_password(db, find(db, name)["name"], ask_password(name))
                print(f"{name} has a new password and is signed out everywhere.")
            case ["stop", name]:
                set_password(db, name, "")
                print(f"{name} can no longer sign in. The changes made so far stay.")
            case _:
                raise SystemExit(__doc__)


if __name__ == "__main__":
    main(os.environ.get("DATABASE", "data/planner.db"), sys.argv[1:])
