"""Guest accounts with no typing.

The first page view creates an account with a word-list name ("Gray Heron 41"), 2,500 chips through the ledger,
and a device: a random 256-bit token sent back as an HttpOnly cookie, of which only the SHA-256 is stored. More
devices per account are more rows in `device_tokens`; web/link.py moves a device to another account by pairing code.

Use `current_account(request)` from any handler. It returns the visitor's Account, creating a guest if needed, or
None when this network has made too many accounts recently (`require_account` turns that into a 429 page). Only
the home page and the game routes should create guests; other pages pass `create=False` (render() does), so
crawlers and stray 404s don't fill the accounts table.

The device cookie is read once, by SecurityMiddleware (security.device_token), and handed over in
`request.state.device_token`. Nothing else may read it from `request.cookies`: the CSRF check and the account
lookup must agree on which cookie counts.
"""
from __future__ import annotations

import os
import secrets

from starlette.exceptions import HTTPException

from einkpoker.store import Account
from einkpoker.web.security import hash_token, ip_bucket, ip_hash, new_token

SIGNUP_WINDOW = 3600
REFRESH_COOKIE_AFTER = 7 * 86400  # re-send the cookie a week after it was last sent, so it never quietly expires

ADJECTIVES = """Amber Ash Autumn Blue Brave Brisk Bright Calm Cedar Clever Copper Coral Crimson Dusk Early Fern
Gentle Golden Gray Green Hazel Indigo Ivory Jade Jolly Keen Lucky Maple Merry Misty Noble Olive Plum Quiet Rapid
Rosy Ruby Rustic Sage Silver Snowy Steady Sunny Swift Tawny Velvet Wild Winter""".split()
ANIMALS = """Badger Beaver Bison Crane Curlew Deer Dove Eagle Egret Falcon Ferret Finch Fox Gannet Goose Grouse Hare
Hawk Hedgehog Heron Ibis Kestrel Kingfisher Lark Lynx Magpie Marten Mink Moose Newt Osprey Otter Owl Panda Pelican
Plover Puffin Quail Rabbit Raven Robin Salmon Seal Sparrow Stoat Swan Teal Thrush Trout Turtle Vole Walrus Wren
Yak""".split()


def random_name() -> str:
    return f"{secrets.choice(ADJECTIVES)} {secrets.choice(ANIMALS)} {secrets.randbelow(98) + 2}"


def longest_name() -> str:
    """The widest name the lists can produce, for layout tests."""
    return f"{max(ADJECTIVES, key=len)} {max(ANIMALS, key=len)} 99"


def signup_limit() -> int:
    return int(os.environ.get("EINKPOKER_SIGNUPS_PER_HOUR", "20"))


def client_ip(request) -> str:
    # Behind a reverse proxy, run uvicorn with --proxy-headers so this is the visitor's address.
    return request.client.host if request.client else "unknown"


def current_account(request, create: bool = True) -> Account | None:
    st = request.state
    if getattr(st, "account_checked", False) and (st.account or not create):
        return st.account
    store, secret = request.app.state.store, request.app.state.secret
    st.account_checked, st.account, st.token_hash = True, None, None

    token = getattr(st, "device_token", None)  # set by SecurityMiddleware, already validated
    if token:
        th = hash_token(token)
        dev = store.device(th)
        if dev:
            st.account, st.token_hash = store.account(dev.account_id), th
            if store.now() - dev.issued_at >= REFRESH_COOKIE_AFTER:
                st.set_token = token
                store.mark_token_issued(th)
            return st.account
    if not create:
        return None

    ih = ip_hash(secret, ip_bucket(client_ip(request)))
    if store.signups_since(ih, store.now() - SIGNUP_WINDOW) >= signup_limit():
        return None
    token = new_token()
    th = hash_token(token)
    with store.transaction():
        account_id = store.create_account(random_name())
        store.add_token(account_id, th)
        store.record_signup(ih)
    st.account, st.token_hash, st.set_token = store.account(account_id), th, token
    return st.account


def require_account(request) -> Account:
    acct = current_account(request)
    if acct is None:
        raise HTTPException(429, "Too many new players from your network just now. Try again in an hour.")
    return acct
