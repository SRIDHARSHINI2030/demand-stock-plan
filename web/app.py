"""The program: who may come in, and what happens when something goes wrong. The pages are in the other files."""
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Form, Request
from fastapi.exceptions import RequestValidationError
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as AnyHTTPException

from web import accounts, costs, mondays, products, store
from web.common import HERE, NotSignedIn, database, go, show, signed_in
from web.mondays import LARGEST_FILE
from web.work import Worker

HEADERS = {
    "Content-Security-Policy": "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self'; "
                               "form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
    "X-Content-Type-Options": "nosniff", "Referrer-Policy": "same-origin", "Cache-Control": "no-store"}
PROBLEMS = {403: "Not allowed", 404: "Not found", 409: "Too late", 413: "Too large"}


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

    for part in (mondays, products, costs):
        app.include_router(part.router)
    return app
