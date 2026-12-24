"""Web app entry point: `uvicorn einkpoker.web.app:app` (set EINKPOKER_DATA first).

Behind a reverse proxy, run uvicorn with `--proxy-headers` so rate limits see the visitor's address, and set
EINKPOKER_SECURE_COOKIES=1 if the proxy terminates TLS.
"""
from __future__ import annotations

import importlib

from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from einkpoker.store import Store, data_dir
from einkpoker.web import career, cash, deck, feedback, link, match, pages
from einkpoker.web.render import STATIC, render
from einkpoker.web.security import SecurityMiddleware, load_secret


def _game_routes() -> list:
    """The table session's routes, from einkpoker.web.game if that module exists."""
    try:
        game = importlib.import_module("einkpoker.web.game")
    except ModuleNotFoundError as e:
        if e.name != "einkpoker.web.game":
            raise
        return [Route("/play", pages.play_placeholder)]
    return list(game.routes)


TITLES = {403: "Not allowed", 404: "Not found", 405: "Not allowed", 429: "Busy"}


async def http_error(request, exc: HTTPException):
    msg = exc.detail if exc.status_code == 429 else {404: "There is no page here."}.get(exc.status_code, exc.detail)
    return render(request, "message.html", status=exc.status_code, heading=TITLES.get(exc.status_code, "Error"),
                  message=msg)


class StaticCached(StaticFiles):
    async def get_response(self, path, scope):
        resp = await super().get_response(path, scope)
        resp.headers["cache-control"] = "public, max-age=604800"  # URLs carry ?v=<content hash>
        return resp


def create_app(data: str | None = None) -> Starlette:
    d = data or data_dir()
    secret = load_secret(d)
    store = Store(f"{d}/einkpoker.sqlite3")
    routes = (_game_routes() + cash.routes + match.routes + deck.routes + career.routes + pages.routes + link.routes
              + feedback.routes + [Mount("/static", StaticCached(directory=STATIC), name="static")])
    app = Starlette(routes=routes, middleware=[Middleware(SecurityMiddleware, secret=secret)],
                    exception_handlers={HTTPException: http_error})
    app.state.store, app.state.secret = store, secret
    return app


class _LazyApp:
    """Builds the app on first request, so importing this module doesn't need EINKPOKER_DATA yet."""

    def __init__(self):
        self._app = None

    async def __call__(self, scope, receive, send):
        if self._app is None:
            self._app = create_app()
        await self._app(scope, receive, send)


app = _LazyApp()
