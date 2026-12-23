"""Link a second device to an account with a pairing code. No email, and no typing on the Kindle.

One device shows a code (`/link`): six characters, good for ten minutes and for one use, and the same thing as a QR
code. The other device opens `/join`, types the code (or scans it), and chooses which of the two accounts both devices
play from then on:

- "Play as X here": this device moves to the account of the device showing the code (a phone joins the Kindle).
- "Use Y on both": the device showing the code moves to this one's account (a Kindle that lost its cookie gets its
  account back from the phone, still without typing).

A device moves by pointing its own `device_tokens` row at the other account, so its cookie never changes and neither
device ever sees the other's token. Accounts are never merged and no chips move between them (docs/design.md, "Honest
chips"): the account a device leaves stays as it was, on whatever other devices have it.

Guessing: wrong codes are counted per network (security.ip_bucket), MISSES_PER_WINDOW in ten minutes. The code travels
in the query string, not the path, because the beacon stores paths.

Both pages create a guest for a browser that has none, like settings: their forms need the device's CSRF token. A
joining phone leaves that unplayed guest behind.
"""
from __future__ import annotations

import secrets

import segno
from markupsafe import Markup
from starlette.exceptions import HTTPException
from starlette.responses import RedirectResponse
from starlette.routing import Route

from einkpoker.web.accounts import client_ip, require_account
from einkpoker.web.render import render
from einkpoker.web.security import ip_bucket, ip_hash

# No 0/O, 1/I, and one each of 2/Z, 5/S and 8/B (typing the missing one still works). No vowels, so no words.
ALPHABET = "23456789CDFGHJKLMNPQRTVWXY"
LOOKALIKES = str.maketrans("ZSB", "258")
CODE_LEN = 6
CODE_TTL = 600
MISS_WINDOW = 600
MISSES_PER_WINDOW = 10


def new_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LEN))


def clean_code(v) -> str:
    """What was typed, as a code: any case, with spaces, dashes and lookalike letters forgiven. "" if it can't be
    one."""
    if not isinstance(v, str) or len(v) > 40:
        return ""
    s = "".join(ch for ch in v.upper() if ch.isalnum()).translate(LOOKALIKES)
    return s if len(s) == CODE_LEN and all(ch in ALPHABET for ch in s) else ""


def spaced(code: str) -> str:
    return f"{code[:3]} {code[3:]}"


def qr_svg(url: str) -> Markup:
    """The URL as an inline SVG, black on white in night mode too (phones don't all read inverted codes)."""
    qr = segno.make(url, error="m", micro=False)
    return Markup(qr.svg_inline(border=4, dark="#000", light="#fff", omitsize=True, svgclass="qr", lineclass=None))


# --- the device showing the code -----------------------------------------------------------------------------------
async def link(request):
    acct = require_account(request)
    store, me = request.app.state.store, request.state.token_hash
    ctx = {"account": acct, "devices": len(store.devices(acct.id)), "state": "start"}
    row = store.pairing_of(me, acct.id)
    if row and row["used_at"]:
        ctx["state"] = "linked"
    elif row:
        base = f"{request.url.scheme}://{request.url.netloc}/join"
        ctx.update(state="code", code=spaced(row["code"]), where=base.split("://", 1)[1],
                   qr=qr_svg(f"{base}?c={row['code']}"), minutes=max(1, -(-(row["expires_at"] - store.now()) // 60)),
                   checked=request.query_params.get("checked") == "1")
    return render(request, "link.html", **ctx)


async def link_code(request):
    """Start (or start again) with a fresh code. A device has one code at a time: a new one ends the old."""
    acct = require_account(request)
    store = request.app.state.store
    store.start_pairing(request.state.token_hash, acct.id, new_code, CODE_TTL)
    return RedirectResponse("/link", status_code=303)


# --- the device entering it ----------------------------------------------------------------------------------------
def _find(request, raw):
    """The live pairing for a typed or scanned code, or None. A miss counts towards this network's limit."""
    store = request.app.state.store
    ih = ip_hash(request.app.state.secret, ip_bucket(client_ip(request)))
    with store.transaction():
        if store.pairing_misses(ih, store.now() - MISS_WINDOW) >= MISSES_PER_WINDOW:
            blocked, row = True, None
        else:
            code = clean_code(raw)
            blocked, row = False, store.live_pairing(code) if code else None
            if row is None:
                store.record_pairing_miss(ih, MISS_WINDOW)
    if blocked:
        raise HTTPException(429, "Too many wrong codes from your network. Try again in ten minutes.")
    return row


def _enter(request, acct, error=None, status=200):
    return render(request, "join.html", status=status, account=acct, error=error)


def _summary(store, account_id: int) -> dict:
    a = store.account(account_id)
    return {"name": a.name, "chips": store.bankroll(account_id), "played": store.has_played(account_id),
            "devices": len(store.devices(account_id))}


NOT_FOUND = "That code isn't right, or it has run out. Check it, or get a new one."
OWN_CODE = "This is the device showing that code. Enter it on the other one."


async def join(request):
    acct = require_account(request)
    store = request.app.state.store
    if request.method == "POST":
        raw = (await request.form()).get("c")
        row = _find(request, raw)
        if row is None:
            return _enter(request, acct, NOT_FOUND, 400)
        return RedirectResponse(f"/join?c={row['code']}", status_code=303)
    raw = request.query_params.get("c")
    if raw is None:
        return _enter(request, acct)
    row = _find(request, raw)
    if row is None:
        return _enter(request, acct, NOT_FOUND, 400)
    if row["device"] == request.state.token_hash:
        return _enter(request, acct, OWN_CODE, 400)
    here, there = _summary(store, acct.id), _summary(store, row["account_id"])
    # The default keeps the account that has been played; with two of those, the one showing the code.
    return render(request, "join_choose.html", account=acct, code=row["code"], here=here, there=there,
                  same=acct.id == row["account_id"], keep_here=here["played"] and not there["played"])


async def join_confirm(request):
    acct = require_account(request)
    store, me = request.app.state.store, request.state.token_hash
    form = await request.form()
    keep = form.get("keep")
    if keep not in ("here", "there"):
        raise HTTPException(400, "Choose which account to keep.")
    with store.transaction():  # so a code can't be used twice, by two devices at once
        row = _find(request, form.get("c"))
        if row is not None and row["device"] != me:
            account_id = acct.id if keep == "here" else row["account_id"]
            store.move_device(row["device"] if keep == "here" else me, account_id)
            store.finish_pairing(row["code"], me, account_id, CODE_TTL)
            return RedirectResponse("/link", status_code=303)
    return _enter(request, acct, NOT_FOUND if row is None else OWN_CODE, 400)


routes = [
    Route("/link", link),
    Route("/link/code", link_code, methods=["POST"]),
    Route("/join", join, methods=["GET", "POST"]),
    Route("/join/confirm", join_confirm, methods=["POST"]),
]
