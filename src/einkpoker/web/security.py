"""Public-site security: the app secret, CSRF tokens, the Origin check and response headers.

- The secret is 32 random bytes generated into `$EINKPOKER_DATA/secret.key` (mode 0600) on first run.
- CSRF: each device's token is its device cookie's hash run through an HMAC, so it needs no storage. Every POST
  must carry it in the `csrf` form field. If an Origin header is sent it must match the Host, except that Origin
  "null" (which the Kindle browser sometimes sends) and a missing Origin are allowed: the token is what counts.
- `SecurityMiddleware` parses the device cookie once per request (`device_token`; a request with two `ep_t`
  cookies is refused with a 400) and puts it in `request.state.device_token`, which is the only place
  accounts.py reads it. It checks CSRF on every unsafe method against that same token, adds headers, and sets the
  device cookie when a request created a new guest or the cookie is due a refresh (see accounts.py).
- Rate limits count by `ip_bucket`: the IPv4 address, or the IPv6 /64.
"""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import os
import re
import secrets
import tempfile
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


SECRET_BYTES = 32
TOKEN_RE = re.compile(r"[A-Za-z0-9_-]{43}")  # new_token(): 32 bytes, urlsafe base64 without padding
CSRF_RE = re.compile(r"[0-9a-f]{32}")  # csrf_token()


def _read_secret(path: str) -> bytes:
    with open(path, "rb") as f:
        key = f.read()
    if len(key) < SECRET_BYTES:
        raise RuntimeError(f"{path} holds {len(key)} bytes, not {SECRET_BYTES}: it is damaged. Delete it to make a "
                           "new one (that signs every device out of its CSRF tokens, not out of its account).")
    return key


def load_secret(directory: str | None = None) -> bytes:
    """Read `secret.key`, or create it. Safe when several processes start at once on a fresh data dir: the key is
    written to a temporary file which is then hard-linked into place, so `secret.key` is never seen half-written,
    and whoever loses the race reads the winner's key."""
    d = directory or data_dir()
    path = os.path.join(d, "secret.key")
    try:
        return _read_secret(path)
    except FileNotFoundError:
        pass
    fd, tmp = tempfile.mkstemp(prefix=".secret-", dir=d)  # mode 0600
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(secrets.token_bytes(SECRET_BYTES))
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(tmp, path)  # fails if another process got there first; never replaces a key
        except FileExistsError:
            pass
    finally:
        os.unlink(tmp)
    return _read_secret(path)


def new_token() -> str:
    return secrets.token_urlsafe(32)  # 256 bits


def hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


def csrf_token(secret: bytes, token_hash: bytes) -> str:
    return hmac.new(secret, b"csrf:" + token_hash, hashlib.sha256).hexdigest()[:32]


def ip_bucket(ip: str) -> str:
    """The unit rate limits count by: an IPv4 address, or an IPv6 address's /64 (one household or phone usually
    gets a whole /64, so per-address limits on IPv6 are no limit at all)."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if addr.version == 6:
        if addr.ipv4_mapped:
            return str(addr.ipv4_mapped)
        return str(ipaddress.ip_network(f"{addr}/64", strict=False))
    return str(addr)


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


class DuplicateCookie(Exception):
    pass


def device_token(headers: Headers) -> str | None:
    """The device cookie, parsed once for the whole request. Several `ep_t` cookies (a cookie planted from another
    subdomain, say) raise DuplicateCookie rather than picking one: picking differently in two places is how a
    planted cookie gets past CSRF. A value that isn't shaped like one of our tokens counts as no cookie."""
    found = []
    for part in headers.get("cookie", "").split(";"):
        k, _, v = part.strip().partition("=")
        if k.strip() == COOKIE:
            found.append(v.strip())
    if len(found) > 1:
        raise DuplicateCookie
    return found[0] if found and TOKEN_RE.fullmatch(found[0]) else None


def csrf_ok(secret: bytes, token: str | None, given) -> bool:
    if not token or not isinstance(given, str) or not CSRF_RE.fullmatch(given):
        return False
    return hmac.compare_digest(given, csrf_token(secret, hash_token(token)))


class SecurityMiddleware:
    def __init__(self, app, secret: bytes):
        self.app = app
        self.secret = secret

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        state = scope.setdefault("state", {})
        headers = Headers(scope=scope)
        try:
            token = device_token(headers)
        except DuplicateCookie:
            return await self._send_with_headers(
                refused_page(400, "Refused: your browser sent two sign-in cookies. Clear this site's cookies and "
                                  "try again."), scope, receive, send)
        state["device_token"] = token  # accounts.current_account reads this, and only this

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
                if not csrf_ok(self.secret, token, fields.get(CSRF_FIELD)):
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

