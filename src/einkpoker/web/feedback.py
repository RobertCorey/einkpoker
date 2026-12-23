"""The Feedback link: a page reachable from every screen (base.html's top line) where a player taps a reason or two,
optionally types a note, and goes straight back to where they were.

Routes:
  GET  /feedback?from=<path>   the form (the only page besides account pages that may have a text box)
  POST /feedback               save it, then redirect to `from` with ?fb=1 (base.html shows "Thanks, saved.")

What is saved (store.add_feedback): the account, the time, `from`, the reasons and the text, the browser's user
agent, the viewport from the account's last analytics "load" beacon (not counting this page's own), and a
snapshot of each saved table (kinds "sng", "sng_done" when no sit-and-go is running, and any "cash*"): hand number,
seq and the hero's `engine.public_view` of the current or last hand. public_view never holds other seats' hidden
cards or the deck, and nothing else from the saved game (deck, salt, bot memory) is copied.

Read it with `python -m einkpoker.feedback`. There is deliberately no web page that shows feedback.
"""
from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlencode, urlsplit

from starlette.exceptions import HTTPException
from starlette.responses import RedirectResponse
from starlette.routing import Route

from einkpoker.poker import engine
from einkpoker.web.accounts import require_account
from einkpoker.web.render import render

REASONS = (
    ("bot", "Bot did something dumb"),
    ("sizes", "Bet sizes are wrong"),
    ("layout", "Layout / doesn't fit"),
    ("slow", "Too slow"),
    ("bug", "Bug"),
    ("idea", "Idea"),
    ("liked", "I liked this"),
)
REASON_KEYS = {k for k, _ in REASONS}
MAX_TEXT = 2000
MAX_UA = 300
PER_HOUR = 30  # per device
HERO = 0  # the web tables seat the player in seat 0 unless the saved game says otherwise
_FROM_OK = re.compile(r"/[\x21-\x7e]{0,299}")  # printable ASCII, no spaces


def safe_from(v) -> str:
    """A same-site path to go back to: starts with one "/", no scheme or host, not the feedback page itself, and
    without our own ?fb=1. Anything else becomes "/"."""
    if not isinstance(v, str) or not _FROM_OK.fullmatch(v) or v.startswith("//") or "\\" in v:
        return "/"
    parts = urlsplit(v)
    if parts.scheme or parts.netloc or parts.path.startswith("/feedback"):
        return "/"
    q = [(k, x) for k, x in parse_qsl(parts.query, keep_blank_values=True) if k != "fb"]
    return parts.path + ("?" + urlencode(q) if q else "")


def thanks_url(from_path: str) -> str:
    parts = urlsplit(from_path)
    q = parse_qsl(parts.query, keep_blank_values=True) + [("fb", "1")]
    return parts.path + "?" + urlencode(q)


# --- the table snapshot --------------------------------------------------------------------------------------------
def _hero_seat(g: dict, n: int) -> int:
    for key in ("hero", "seat"):
        s = g.get(key)
        if isinstance(s, int) and not isinstance(s, bool) and 0 <= s < n:
            return s
    return HERO


def table_snapshot(kind: str, g) -> dict | None:
    """What was on the table, as the hero saw it, or None if this saved game has no readable hand."""
    if not isinstance(g, dict):
        return None
    d = g.get("hand")
    if not isinstance(d, dict):
        last = g.get("last")
        d = last.get("hand") if isinstance(last, dict) else None
    if not isinstance(d, dict):
        return None
    try:
        h = engine.Hand.from_dict(d)
    except (ValueError, KeyError, TypeError, IndexError):
        return None
    seat = _hero_seat(g, h.n)
    view = engine.public_view(h, seat)
    names = g.get("names")
    return {
        "kind": kind,
        "hand_no": g.get("hand_no"),
        "seq": view["seq"],
        "phase": g.get("phase"),
        "hero": seat,
        "names": [x if isinstance(x, str) else None for x in names] if isinstance(names, list) else None,
        "view": view,
    }


def snapshot(store, account_id: int) -> list[dict]:
    kinds = [k for k in store.game_kinds(account_id) if k == "sng" or k.startswith(("cash", "match_"))]
    if "sng" not in kinds and "sng_done" in store.game_kinds(account_id):
        kinds.append("sng_done")  # the sit-and-go just ended: its last hand is still worth seeing
    out = []
    for kind in kinds:
        snap = table_snapshot(kind, store.load_game(account_id, kind))
        if snap:
            out.append(snap)
    return out


def viewport(store, account_id: int) -> dict | None:
    e = store.last_event(account_id, "load", skip_path="/feedback")  # the page they came from, not this one
    if not e:
        return None
    return {**{k: e["data"].get(k) for k in ("w", "h", "dh", "dpr")}, "path": e["path"], "at": e["at"]}


# --- the page ------------------------------------------------------------------------------------------------------
def _page(request, acct, from_path, chosen=(), text="", error=None, status=200):
    return render(request, "feedback.html", status=status, account=acct, from_path=from_path, reasons=REASONS,
                  chosen=set(chosen), text=text, error=error, max_text=MAX_TEXT)


async def feedback(request):
    acct = require_account(request)
    if request.method != "POST":
        return _page(request, acct, safe_from(request.query_params.get("from")))

    store = request.app.state.store
    form = await request.form()
    from_path = safe_from(form.get("from"))
    chosen = []
    for r in form.getlist("r"):
        if r in REASON_KEYS and r not in chosen:
            chosen.append(r)
    raw = form.get("text")
    text = raw.replace("\r\n", "\n").strip()[:MAX_TEXT] if isinstance(raw, str) else ""
    if not chosen and not text:
        return _page(request, acct, from_path, error="Tap a reason, or write a note.", status=400)

    device = getattr(request.state, "token_hash", None)
    with store.transaction():
        if device and store.feedback_count(device, store.now() - 3600) >= PER_HOUR:
            raise HTTPException(429, "That's a lot of feedback for one hour. Thank you! Try again later.")
        store.add_feedback(acct.id, device, from_path, chosen, text,
                           user_agent=request.headers.get("user-agent", "")[:MAX_UA] or None,
                           viewport=viewport(store, acct.id), context=snapshot(store, acct.id))
    return RedirectResponse(thanks_url(from_path), status_code=303)


routes = [Route("/feedback", feedback, methods=["GET", "POST"])]
