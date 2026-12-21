"""`render(request, template, **ctx)`: the one way pages are drawn.

Every template extends `base.html` and gets:
  account      the visitor's Account, or None. render() never creates a guest: a handler that should (home, the
               game routes) calls current_account()/require_account() first and may pass account= in
  bankroll     the account's chips (int), or 0
  csrf_field   a hidden <input> to put inside every POST form (the middleware refuses POSTs without it)
  csrf         the bare token, if you build a form some other way
  prefs        {"night": bool, "size": 0..3} from the device's cookies
  chips(n)     "2,500"
  static(p)    a cache-busted /static URL
"""
from __future__ import annotations

import hashlib
import os

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup, escape
from starlette.responses import HTMLResponse

from einkpoker.web.accounts import current_account
from einkpoker.web.security import CSRF_FIELD, csrf_token

HERE = os.path.dirname(__file__)
TEMPLATES = os.path.join(HERE, "templates")
STATIC = os.path.join(HERE, "static")

NIGHT_COOKIE = "ep_night"
SIZE_COOKIE = "ep_size"
SIZES = [("Normal", 1.0), ("Large", 1.1), ("Larger", 1.2), ("Largest", 1.3)]  # CSS zoom steps
PREF_MAX_AGE = 400 * 86400

env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html"]),
                  trim_blocks=True, lstrip_blocks=True)


def _static_version() -> str:
    h = hashlib.sha256()
    for name in sorted(os.listdir(STATIC)):
        with open(os.path.join(STATIC, name), "rb") as f:
            h.update(name.encode() + f.read())
    return h.hexdigest()[:10]


STATIC_VERSION = _static_version()


def chips(n: int) -> str:
    return f"{n:,}"


def prefs(request) -> dict:
    try:
        size = int(request.cookies.get(SIZE_COOKIE, "0"))
    except ValueError:
        size = 0
    return {"night": request.cookies.get(NIGHT_COOKIE) == "1", "size": size if 0 <= size < len(SIZES) else 0}


def render(request, template: str, status: int = 200, **ctx) -> HTMLResponse:
    store, secret = request.app.state.store, request.app.state.secret
    account = ctx.pop("account", None) or current_account(request, create=False)
    th = getattr(request.state, "token_hash", None)
    token = csrf_token(secret, th) if th else ""
    page = env.get_template(template).render(
        request=request,
        account=account,
        bankroll=store.bankroll(account.id) if account else 0,
        csrf=token,
        csrf_field=Markup(f'<input type="hidden" name="{CSRF_FIELD}" value="{escape(token)}">'),
        prefs=prefs(request),
        sizes=SIZES,
        chips=chips,
        static=lambda p: f"/static/{p}?v={STATIC_VERSION}",
        **ctx,
    )
    return HTMLResponse(page, status_code=status)
