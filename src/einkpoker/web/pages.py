"""The screens around the game: home, profile, settings, about/rules, the beacon endpoint and /healthz."""
from __future__ import annotations

import math
import threading
import time
from datetime import datetime, timezone

from starlette.responses import PlainTextResponse, RedirectResponse, Response
from starlette.routing import Route

from einkpoker.web import career, cash, deck, match
from einkpoker.web import home as menu
from einkpoker.web.accounts import client_ip, current_account, require_account
from einkpoker.web.render import NIGHT_COOKIE, PREF_MAX_AGE, SIZE_COOKIE, SIZES, render
from einkpoker.web.security import ip_bucket, is_secure


# Guest accounts are created only by home, the game routes, and the two pages that need a device: profile (shows
# the account) and settings (its form needs the device's CSRF token). About, rules, 404s, robots.txt and the
# beacon never create one: render() looks the visitor up without creating.
def home(request):
    acct = current_account(request)
    store = request.app.state.store
    return render(request, "home.html", account=acct, **menu.context(store, acct.id if acct else None),
                  career=career.summary(store, acct.id) if acct else None)


PROFILE_PAGES = ("Overview", "Cash", "Sit and go", "Trophies", "Modes")


def profile(request):
    acct = require_account(request)
    store = request.app.state.store
    since = datetime.fromtimestamp(acct.created_at, timezone.utc).strftime("%-d %b %Y")
    try:
        p = int(request.query_params.get("p", "1"))
    except ValueError:
        p = 1
    p = min(max(p, 1), len(PROFILE_PAGES))
    return render(request, "profile.html", account=acct, since=since, page=p, pages=PROFILE_PAGES,
                  signed=career.signed,
                  records=match.records(store, acct.id) + deck.records(store, acct.id) + cash.records(store, acct.id),
                  **career.profile(store, acct.id))


async def settings(request):
    if request.method == "POST":
        form = await request.form()
        resp = RedirectResponse("/settings", status_code=303)
        secure = is_secure(request.scope)
        if form.get("night") in ("0", "1"):
            resp.set_cookie(NIGHT_COOKIE, form["night"], max_age=PREF_MAX_AGE, httponly=True, samesite="lax",
                            secure=secure)
        if form.get("size") in [str(i) for i in range(len(SIZES))]:
            resp.set_cookie(SIZE_COOKIE, form["size"], max_age=PREF_MAX_AGE, httponly=True, samesite="lax",
                            secure=secure)
        return resp
    return render(request, "settings.html", account=require_account(request))


async def about(request):
    return render(request, "about.html")


async def rules(request):
    return render(request, "rules.html")


async def hands(request):
    return render(request, "hands.html")


async def play_placeholder(request):
    require_account(request)
    return render(request, "message.html", heading="Tables", message="The tables are being built. Come back soon.")


# --- analytics beacon -------------------------------------------------------------------------------------------
# Limits: BEACON_PER_MINUTE per network (IPv4 address or IPv6 /64), BEACON_GLOBAL_PER_MINUTE in all, and at most
# BEACON_TRACKED networks counted per minute (beyond that, new networks are dropped until the minute turns, rather
# than everyone's counters being reset). The events table itself is capped by Store.EVENTS_KEEP.
BEACON_INTS = {"load": ("w", "h", "dh"), "tap": ("x", "y")}
BEACON_PER_MINUTE = 120
BEACON_GLOBAL_PER_MINUTE = 3000
BEACON_TRACKED = 10000
_beacon_lock = threading.Lock()
_beacon_minute = -1
_beacon_total = 0
_beacon_counts: dict[str, int] = {}


def _beacon_allowed(ip: str, now: float | None = None) -> bool:
    global _beacon_minute, _beacon_total
    minute = int((time.time() if now is None else now) // 60)
    key = ip_bucket(ip)
    with _beacon_lock:
        if minute != _beacon_minute:  # a fixed window: every counter starts again when the minute turns
            _beacon_minute, _beacon_total = minute, 0
            _beacon_counts.clear()
        if _beacon_total >= BEACON_GLOBAL_PER_MINUTE:
            return False
        n = _beacon_counts.get(key)
        if n is None and len(_beacon_counts) >= BEACON_TRACKED:
            return False
        if (n or 0) >= BEACON_PER_MINUTE:
            return False
        _beacon_counts[key] = (n or 0) + 1
        _beacon_total += 1
        return True


def _float(v):
    """A finite float, or None (for missing, junk, NaN and infinities)."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _int(v):
    f = _float(v)
    return None if f is None else max(-100000, min(100000, int(f)))


async def beacon(request):
    q = request.query_params
    kind = q.get("e")
    if kind in BEACON_INTS and _beacon_allowed(client_ip(request)):
        data = {k: _int(q.get(k)) for k in BEACON_INTS[kind]}
        if kind == "load":
            dpr = _float(q.get("dpr", "1"))
            data["dpr"] = None if dpr is None else round(min(max(dpr, 0.0), 10.0), 2)
        else:
            data["tag"] = q.get("t", "")[:16]
            data["cls"] = q.get("c", "")[:40]
        acct = current_account(request, create=False)
        request.app.state.store.log_event(kind, data, account_id=acct.id if acct else None,
                                          path=q.get("p", "")[:200])
    return Response(status_code=204)


async def healthz(request):
    request.app.state.store.conn.execute("SELECT 1")
    return PlainTextResponse("ok")


async def robots(request):
    return PlainTextResponse("User-agent: *\nAllow: /$\nAllow: /about\nAllow: /rules\nDisallow: /\n",
                             headers={"cache-control": "max-age=86400"})


routes = [
    Route("/", home),
    Route("/profile", profile),
    Route("/settings", settings, methods=["GET", "POST"]),
    Route("/about", about),
    Route("/rules", rules),
    Route("/rules/hands", hands),
    Route("/r", beacon),
    Route("/healthz", healthz),
    Route("/robots.txt", robots),
]
