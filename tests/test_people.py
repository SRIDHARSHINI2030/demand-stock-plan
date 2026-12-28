"""Looking after the program: who may sign in, and copies of the store."""
import getpass
from contextlib import closing

import pytest

from tests.office import BUYER, OWNER
from tests.test_pages import client, come_in, count, past_store, path  # noqa: F401
from web import store
from web.backup import back_up
from web.people import main

NEW = "a-new-long-password"


@pytest.fixture
def answers(monkeypatch):
    """What somebody types at the questions of the program."""
    def give(*typed, name="Asha Nair"):
        typed = iter(typed)
        monkeypatch.setattr(getpass, "getpass", lambda words: next(typed))
        monkeypatch.setattr("builtins.input", lambda words: name)
    return give


def signs_in(client, name, password):  # noqa: F811
    client.cookies.clear()
    return client.post("/sign-in", data=dict(name=name, password=password)).url.path != "/sign-in"


def test_a_new_buyer(client, path, answers, capsys):  # noqa: F811
    answers("too-short", NEW, "something else", NEW, NEW)
    main(path, ["add", "buyer"])
    assert signs_in(client, "Asha Nair", NEW)
    answers(NEW, NEW, name=BUYER[0].upper())
    with pytest.raises(SystemExit, match="is there already"):
        main(path, ["add", "owner"])
    capsys.readouterr()
    main(path, [])
    assert sorted(capsys.readouterr().out.splitlines()) == sorted([f"{BUYER[0]}, buyer", f"{OWNER[0]}, owner", "Asha Nair, buyer"])


def test_a_new_password_ends_every_session(client, path, answers):  # noqa: F811
    come_in(client)
    answers(NEW, NEW)
    main(path, ["password", BUYER[0]])
    assert client.get("/week").url.path == "/sign-in"
    assert not signs_in(client, BUYER[0], BUYER[2])
    assert signs_in(client, BUYER[0], NEW)


def test_somebody_who_left(client, path, capsys):  # noqa: F811
    come_in(client)
    main(path, ["stop", BUYER[0]])
    assert client.get("/week").url.path == "/sign-in"
    assert not any(signs_in(client, BUYER[0], password) for password in (BUYER[2], "", " "))
    assert signs_in(client, OWNER[0], OWNER[2])
    capsys.readouterr()
    main(path, [])
    assert f"{BUYER[0]}, buyer, stopped" in capsys.readouterr().out


@pytest.mark.parametrize("words, answer", [
    (["stop", "Nobody"], "There is nobody called Nobody"), (["password", "Nobody"], "There is nobody"), (["add", "boss"], "python -m web.people")])
def test_a_wrong_word_changes_nothing(path, words, answer):  # noqa: F811
    before = path.read_bytes()
    with pytest.raises(SystemExit, match=answer):
        main(path, words)
    assert path.read_bytes() == before


def test_no_store_is_made_by_mistake(tmp_path):
    for use in (lambda: main(tmp_path / "none.db", []), lambda: back_up(tmp_path / "none.db", tmp_path)):
        with pytest.raises(SystemExit, match="There is no store"):
            use()
    assert not list(tmp_path.iterdir())


def test_a_copy_while_somebody_is_writing(client, path, tmp_path):  # noqa: F811
    come_in(client)
    before = count(path)
    with closing(store.connect(path)) as busy:
        busy.execute("begin immediate")
        busy.execute("delete from sale")            # not finished, so it must not be in the copy
        copy = back_up(path, tmp_path / "copies", "2011-08-29")
        busy.rollback()
    assert copy.name == "planner-2011-08-29.db" and count(copy) == before
    back_up(path, tmp_path / "copies", "2011-08-29")            # a second time on the same day
    assert [f.name for f in (tmp_path / "copies").iterdir() if f.suffix != ".db-wal" and f.suffix != ".db-shm"] == ["planner-2011-08-29.db"]
