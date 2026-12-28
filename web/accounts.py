"""Passwords, sign-in and sessions."""
import hashlib
import hmac
import pathlib
import secrets
import time

HOURS = 12
TRIES, SPAN = 5, 15 * 60     # wrong tries for one name from one address in 15 minutes
TRIES_HERE = 30              # and for all names together from one address
SHORTEST = 12
# The 4,000 most used passwords with 12 characters or more. As hashes, because many of them are rude.
COMMON = frozenset((pathlib.Path(__file__).parent / "common_passwords.txt").read_text().split())


def scramble(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=2**26)
    return f"{salt.hex()}${key.hex()}"


NOBODY = scramble(secrets.token_hex())


def fits(password, stored):
    salt = bytes.fromhex(stored.split("$")[0])
    return hmac.compare_digest(scramble(password, salt), stored)


def weakness(password):
    """What is wrong with a new password, or None."""
    if len(password) < SHORTEST:
        return f"It needs at least {SHORTEST} characters."
    if hashlib.sha256(password.lower().encode()).hexdigest()[:16] in COMMON:
        return "It is one of the most used passwords in the world. Please think of another one."
    return None


def add_person(db, name, role, password):
    if weakness(password):
        raise ValueError(weakness(password))
    with db:
        db.execute("insert into person (name, role, password) values (?, ?, ?)", (name, role, scramble(password)))


def key_of(cookie):
    return hashlib.sha256(cookie.encode()).hexdigest()


def sign_in(db, name, password, address):
    """A new cookie, None if name or password are wrong, or "wait" after too many wrong tries."""
    now = int(time.time())
    with db:
        db.execute("delete from attempt where at < ?", (now - SPAN,))
        same, all_names = db.execute("select count(*) filter (where name = ?), count(*) from attempt where address = ?", (name, address)).fetchone()
        if same >= TRIES or all_names >= TRIES_HERE:
            return "wait"
        db.execute("insert into attempt values (?, ?, ?)", (name, address, now))
    person = db.execute("select id, password from person where name = ?", (name,)).fetchone()
    # An unknown name takes as long as a wrong password, so nobody can find out names by the clock. The same for somebody who was stopped.
    if not fits(password, person["password"] if person and person["password"] else NOBODY):
        return None
    cookie = secrets.token_urlsafe(32)
    with db:
        db.execute("delete from attempt where name = ? and address = ?", (name, address))
        db.execute("delete from session where until < ?", (now,))
        db.execute("insert into session values (?, ?, ?)", (key_of(cookie), person["id"], now + HOURS * 3600))
    return cookie


def who(db, cookie):
    if not cookie:
        return None
    return db.execute("select person.id, person.name, person.role from session join person on person.id = session.person "
                      "where session.key = ? and session.until > ?", (key_of(cookie), int(time.time()))).fetchone()


def change_password(db, person, old, new, address):
    """Changes the password and signs the person out everywhere. Returns a new cookie, None if the old one is wrong, or "wait"."""
    cookie = sign_in(db, person["name"], old, address)
    if cookie in (None, "wait"):
        return cookie
    with db:
        db.execute("update person set password = ? where id = ?", (scramble(new), person["id"]))
        db.execute("delete from session where person = ? and key <> ?", (person["id"], key_of(cookie)))
    return cookie


def sign_out(db, cookie):
    with db:
        db.execute("delete from session where key = ?", (key_of(cookie),))
