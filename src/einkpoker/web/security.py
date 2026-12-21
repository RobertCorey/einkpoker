"""Public-site security: the app secret, CSRF tokens, the Origin check and response headers.

- The secret is 32 random bytes generated into `$EINKPOKER_DATA/secret.key` (mode 0600) on first run.
- CSRF: each device's token is its device cookie's hash run through an HMAC, so it needs no storage. Every POST
  must carry it in the `csrf` form field. If an Origin header is sent it must match the Host, except that Origin
  "null" (which the Kindle browser sometimes sends) and a missing Origin are allowed: the token is what counts.
- `SecurityMiddleware` enforces that for every unsafe method, adds headers, and sets the device cookie when a
  request created a new guest (see accounts.py).
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from urllib.parse import parse_qsl, urlsplit

from starlette.datastructures import Headers, MutableHeaders
from markupsafe import escape
from starlette.responses import HTMLResponse

from einkpoker.store import data_dir

COOKIE = "ep_t"
COOKIE_MAX_AGE = 400 * 86400  # Chromium caps cookie lifetimes at 400 days
CSRF_FIELD = "csrf"
MAX_FORM_BYTES = 16 * 1024
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}

# 'unsafe-inline' styles: the Kindle test harness (tests/kindle.py) injects its stand-in font as a <style> element,
# and inline style is low risk. Scripts stay 'self' only: no inline <script>, no on*="" attributes.
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self'; "
       "connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")
HEADERS = {
    "content-security-policy": CSP,
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "same-origin",
    "cross-origin-opener-policy": "same-origin",
    "permissions-policy": "camera=(), microphone=(), geolocation=(), payment=()",
}


def load_secret(directory: str | None = None) -> bytes:
    path = os.path.join(directory or data_dir(), "secret.key")
    try:
        with open(path, "rb") as f:
            key = f.read()
        if len(key) >= 32:
            return key
    except FileNotFoundError:
        pass
    key = secrets.token_bytes(32)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(key)
    return key


def new_token() -> str:
    return secrets.token_urlsafe(32)  # 256 bits


def hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def csrf_token(secret: bytes, token_hash: bytes) -> str:
    return hmac.new(secret, b"csrf:" + token_hash, hashlib.sha256).hexdigest()[:32]


def ip_hash(secret: bytes, ip: str) -> bytes:
    return hmac.new(secret, b"ip:" + ip.encode(), hashlib.sha256).digest()[:16]


def origin_ok(headers: Headers) -> bool:
    origin = headers.get("origin")
    if origin is None or origin == "null":
        return True
    host = headers.get("host", "")
    return bool(host) and urlsplit(origin).netloc.lower() == host.lower()


def cookie_header(token: str, secure: bool) -> str:
    v = f"{COOKIE}={token}; Max-Age={COOKIE_MAX_AGE}; Path=/; HttpOnly; SameSite=Lax"
    return v + "; Secure" if secure else v


def is_secure(scope) -> bool:
    return scope.get("scheme") == "https" or os.environ.get("EINKPOKER_SECURE_COOKIES") == "1"


async def _read_body(receive) -> bytes | None:
    body = b""
    while True:
        msg = await receive()
        body += msg.get("body", b"")
        if len(body) > MAX_FORM_BYTES:
            return None
        if not msg.get("more_body"):
            return body


class SecurityMiddleware:
    def __init__(self, app, secret: bytes):
        self.app = app
        self.secret = secret

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        state = scope.setdefault("state", {})
        headers = Headers(scope=scope)

        if scope["method"] in UNSAFE:
            refusal = None
            body = await _read_body(receive)
            if body is None:
                refusal = (413, "Form too large.")
            elif not origin_ok(headers):
                refusal = (403, "Refused: this form came from another site.")
            else:
                ctype = headers.get("content-type", "").split(";")[0].strip().lower()
                fields = dict(parse_qsl(body.decode("latin-1"))) if ctype == "application/x-www-form-urlencoded" \
                    else {}
                token = _cookie(headers, COOKIE)
                want = csrf_token(self.secret, hash_token(token)) if token else None
                if not want or not hmac.compare_digest(fields.get(CSRF_FIELD, ""), want):
                    refusal = (403, "Refused: this page is out of date. Go back, reload it, and try again.")
            if refusal:
                return await self._send_with_headers(refused_page(*refusal), scope, receive, send)
            receive = _replay(body, receive)

        async def send_wrapper(msg):
            if msg["type"] == "http.response.start":
                h = MutableHeaders(scope=msg)
                for k, v in HEADERS.items():
                    h.setdefault(k, v)
                if is_secure(scope):
                    h.setdefault("strict-transport-security", "max-age=31536000")
                if "cache-control" not in h:
                    h["cache-control"] = "no-store"
                tok = state.get("set_token")
                if tok:
                    h.append("set-cookie", cookie_header(tok, is_secure(scope)))
            await send(msg)

        await self.app(scope, receive, send_wrapper)

    async def _send_with_headers(self, response, scope, receive, send):
        for k, v in HEADERS.items():
            response.headers[k] = v
        response.headers["cache-control"] = "no-store"
        await response(scope, receive, send)


def refused_page(status: int, message: str) -> HTMLResponse:
    """A bare page (no account lookup, no templates) with a way home."""
    return HTMLResponse(
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width, initial-scale=1"><title>Refused</title></head>'
        '<body style="font:22px/1.4 Bookerly,Georgia,serif;margin:16px">'
        f'<p>{escape(message)}</p><p style="text-align:right"><a class="pri" href="/" style="display:inline-block;'
        'border:3px solid #000;padding:12px 18px;color:#000;text-decoration:none">Home</a></p></body></html>',
        status_code=status)


def _replay(body: bytes, upstream):
    done = False

    async def receive():
        nonlocal done
        if not done:
            done = True
            return {"type": "http.request", "body": body, "more_body": False}
        return await upstream()  # later reads wait for the real disconnect
    return receive


def _cookie(headers: Headers, name: str) -> str | None:
    for part in headers.get("cookie", "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == name and v:
            return v
    return None
