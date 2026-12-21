"""The screens around the game: home, profile, settings, about/rules, the beacon endpoint and /healthz."""
from __future__ import annotations

import threading
import time
from datetime import datetime, timezone

from starlette.responses import PlainTextResponse, RedirectResponse, Response
from starlette.routing import Route

from einkpoker.web.accounts import client_ip, current_account, require_account
from einkpoker.web.render import NIGHT_COOKIE, PREF_MAX_AGE, SIZE_COOKIE, SIZES, render
from einkpoker.web.security import is_secure


async def home(request):
    return render(request, "home.html")


async def profile(request):
    acct = require_account(request)
    store = request.app.state.store
    since = datetime.fromtimestamp(acct.created_at, timezone.utc).strftime("%-d %b %Y")
    return render(request, "profile.html", account=acct, net_won=store.net_won(acct.id), since=since)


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
    return render(request, "settings.html")


async def about(request):
    return render(request, "about.html")


async def rules(request):
    return render(request, "rules.html")


async def hands(request):
    return render(request, "hands.html")


async def play_placeholder(request):
    return render(request, "message.html", heading="Tables", message="The tables are being built. Come back soon.")


# --- analytics beacon -------------------------------------------------------------------------------------------
BEACON_INTS = {"load": ("w", "h", "dh"), "tap": ("x", "y")}
BEACON_PER_MINUTE = 120
_beacon_lock = threading.Lock()
_beacon_counts: dict[str, list] = {}


def _beacon_allowed(ip: str) -> bool:
    minute = int(time.time() // 60)
    with _beacon_lock:
        if len(_beacon_counts) > 10000:
            _beacon_counts.clear()
        m, n = _beacon_counts.get(ip, (minute, 0))
        n = n + 1 if m == minute else 1
        _beacon_counts[ip] = [minute, n]
        return n <= BEACON_PER_MINUTE


def _int(v):
    try:
        return max(-100000, min(100000, int(float(v))))
    except (TypeError, ValueError):
        return None


async def beacon(request):
    q = request.query_params
    kind = q.get("e")
    if kind in BEACON_INTS and _beacon_allowed(client_ip(request)):
        data = {k: _int(q.get(k)) for k in BEACON_INTS[kind]}
        if kind == "load":
            try:
                data["dpr"] = round(min(max(float(q.get("dpr", "1")), 0), 10), 2)
            except ValueError:
                data["dpr"] = None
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
