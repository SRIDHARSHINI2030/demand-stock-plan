"""The program: who may come in, and what happens when something goes wrong. The pages are in the other files."""
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Form, Request
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as AnyHTTPException

from web import accounts, costs, mondays, products, store
from web.common import HERE, NotSignedIn, cookie_name, database, go, show, signed_in
from web.mondays import LARGEST_FILE
from web.work import Worker

HEADERS = {
    "Content-Security-Policy": "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self'; "
                               "form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
    "X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin", "Cache-Control": "no-store"}
WAIT = "Too many wrong tries. Please wait 15 minutes."
PROBLEMS = {403: "Not allowed", 404: "Not found", 409: "Too late", 413: "Too large"}


def with_cookie(request, response, cookie):
    response.set_cookie(cookie_name(request), cookie, max_age=accounts.HOURS * 3600, httponly=True, samesite="lax",
                        secure=request.url.scheme == "https")
    return response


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
        if response.headers.get("content-type") == "image/svg+xml":
            response.headers["content-type"] += "; charset=utf-8"
        if request.url.scheme == "https":
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response

    @app.exception_handler(NotSignedIn)
    async def to_the_door(request, _):
        return go("/sign-in")

    @app.exception_handler(AnyHTTPException)
    async def problem(request, error):
        text = {404: "There is nothing at this address.", 413: "The two files together may have 40 MB at most."}.get(
            error.status_code, "The page cannot be used in this way.")
        # Our own words say more than those of the framework.
        if error.status_code in (403, 404, 409) and error.detail not in ("Not Found", "Forbidden", "Conflict"):
            text = error.detail
        return show(request, "problem.html", error.status_code, title=PROBLEMS.get(error.status_code, "This did not work"), text=text)

    @app.exception_handler(RequestValidationError)
    async def incomplete(request, _):
        return show(request, "problem.html", 422, title="Something is missing", text="The form was not complete. Please go back and try again.")

    @app.get("/sign-in")
    def door(request: Request):
        return show(request, "sign_in.html", name="")

    @app.post("/sign-in")
    def come_in(request: Request, name: str = Form("", max_length=100), password: str = Form("", max_length=200), db=Depends(database)):
        cookie = accounts.sign_in(db, name.strip(), password, request.client.host)
        if cookie in (None, "wait"):
            words = WAIT if cookie else "The name or the password is not right."
            return show(request, "sign_in.html", 429 if cookie else 401, name=name, problem=words)
        if before := request.cookies.get(cookie_name(request)):
            accounts.sign_out(db, before)
        return with_cookie(request, go("/"), cookie)

    @app.post("/sign-out")
    def leave(request: Request, person=Depends(signed_in), db=Depends(database)):
        accounts.sign_out(db, request.cookies[cookie_name(request)])
        response = go("/sign-in")
        response.delete_cookie(cookie_name(request), secure=request.url.scheme == "https", httponly=True, samesite="lax")
        response.headers["Clear-Site-Data"] = '"cache", "storage"'
        return response

    @app.get("/password")
    def password(request: Request, changed: bool = False, person=Depends(signed_in)):
        return show(request, "password.html", changed=changed)

    @app.post("/password")
    def change_password(request: Request, old: str = Form("", max_length=200), new: str = Form("", max_length=200),
                        again: str = Form("", max_length=200), person=Depends(signed_in), db=Depends(database)):
        problem = accounts.weakness(new) or ("The two new ones are not the same." if new != again else None)
        if problem:
            return show(request, "password.html", 422, problems=[f"New password: {problem}"])
        cookie = accounts.change_password(db, person, old, new, request.client.host)
        if cookie in (None, "wait"):
            words = WAIT if cookie else "The password that you use now is not right."
            return show(request, "password.html", 429 if cookie else 422, problems=[words])
        return with_cookie(request, go("/password?changed=1"), cookie)

    for part in (mondays, products, costs):
        app.include_router(part.router)
    return app
