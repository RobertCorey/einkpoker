"""HTTP-level tests of the web foundation: guests, cookies, CSRF, headers, settings, beacon."""
import os
import re
import stat

import pytest
from starlette.testclient import TestClient

from einkpoker.store import Store
from einkpoker.web.app import create_app
from einkpoker.web.security import COOKIE, hash_token


@pytest.fixture
def data(tmp_path):
    return str(tmp_path)


@pytest.fixture
def client(data):
    with TestClient(create_app(data), base_url="http://testserver") as c:
        yield c


def csrf(c, path="/settings"):
    return re.search(r'name="csrf" value="([0-9a-f]+)"', c.get(path).text).group(1)


def store_of(c) -> Store:
    return c.app.state.store


def test_first_visit_creates_a_guest_with_chips_and_a_cookie(client):
    r = client.get("/")
    assert r.status_code == 200
    sc = r.headers["set-cookie"]
    assert sc.startswith(f"{COOKIE}=") and "HttpOnly" in sc and "Max-Age=34560000" in sc
    token = client.cookies[COOKIE]
    assert len(token) >= 43  # 256 bits, urlsafe base64
    m = re.search(r'<p class="who">([A-Za-z]+ [A-Za-z]+ \d+)</p>', r.text)
    assert m, "home shows a word-list name"
    assert "2,500 chips" in r.text
    s = store_of(client)
    aid = s.token_account(hash_token(token))[0]
    assert s.account(aid).name == m.group(1) and s.bankroll(aid) == 2500

    r2 = client.get("/profile")
    assert "set-cookie" not in r2.headers and m.group(1) in r2.text and "Net won" in r2.text


def test_only_the_token_hash_is_stored(client, data):
    client.get("/")
    token = client.cookies[COOKIE]
    with open(os.path.join(data, "einkpoker.sqlite3"), "rb") as f:
        raw = f.read()
    for suffix in ("-wal",):
        p = os.path.join(data, "einkpoker.sqlite3" + suffix)
        if os.path.exists(p):
            raw += open(p, "rb").read()
    assert token.encode() not in raw
    assert hash_token(token) in raw


def test_secret_is_generated_into_the_data_dir_and_kept(data):
    create_app(data)
    p = os.path.join(data, "secret.key")
    assert stat.S_IMODE(os.stat(p).st_mode) == 0o600
    key = open(p, "rb").read()
    create_app(data)
    assert open(p, "rb").read() == key and len(key) == 32


def test_unknown_cookie_gets_a_new_guest(client):
    r = client.get("/", headers={"cookie": f"{COOKIE}=made-up"})
    assert r.headers["set-cookie"].startswith(COOKIE + "=") and "made-up" not in r.headers["set-cookie"]


def test_guest_creation_is_rate_limited_per_ip(data, monkeypatch):
    monkeypatch.setenv("EINKPOKER_SIGNUPS_PER_HOUR", "3")
    app = create_app(data)
    for _ in range(3):
        with TestClient(app) as c:
            assert "set-cookie" in c.get("/").headers
    with TestClient(app) as c:
        r = c.get("/")
        assert r.status_code == 200 and "set-cookie" not in r.headers  # home still renders, without an account
        r = c.get("/profile")
        assert r.status_code == 429 and "Try again" in r.text


# --- CSRF and Origin ----------------------------------------------------------------------------------------------
def test_post_without_csrf_token_is_refused(client):
    client.get("/")
    r = client.post("/settings", data={"night": "1"})
    assert r.status_code == 403
    assert "ep_night" not in r.headers.get("set-cookie", "") and "out of date" in r.text and 'class="pri"' in r.text


def test_post_with_wrong_token_or_no_cookie_is_refused(client, data):
    tok = csrf(client)
    assert client.post("/settings", data={"night": "1", "csrf": "0" * 32}).status_code == 403
    with TestClient(create_app(data)) as stranger:  # a valid token from someone else's page
        assert stranger.post("/settings", data={"night": "1", "csrf": tok}).status_code == 403


@pytest.mark.parametrize("origin,ok", [(None, True), ("null", True), ("http://testserver", True),
                                       ("https://evil.example", False), ("http://testserver.evil.example", False)])
def test_origin_check(client, origin, ok):
    tok = csrf(client)
    headers = {"origin": origin} if origin else {}
    r = client.post("/settings", data={"night": "1", "csrf": tok}, headers=headers, follow_redirects=False)
    assert (r.status_code == 303) == ok, r.text
    if not ok:
        assert r.status_code == 403


def test_settings_post_sets_device_cookies_and_redirects(client):
    tok = csrf(client)
    r = client.post("/settings", data={"night": "1", "size": "3", "csrf": tok}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/settings"
    page = client.get("/settings").text
    assert "night.css" in page and 'class="pg z3"' in page
    assert re.search(r'value="1" checked', page)
    r = client.post("/settings", data={"night": "0", "size": "9", "csrf": tok}, follow_redirects=False)
    page = client.get("/").text
    assert "night.css" not in page and 'class="pg z3"' in page  # bad size ignored


def test_security_headers(client):
    h = client.get("/").headers
    assert "script-src 'self'" in h["content-security-policy"]
    assert "frame-ancestors 'none'" in h["content-security-policy"]
    assert h["x-content-type-options"] == "nosniff"
    assert h["x-frame-options"] == "DENY"
    assert h["referrer-policy"] == "same-origin"
    assert h["cache-control"] == "no-store"
    s = client.get("/static/base.css").headers
    assert "max-age" in s["cache-control"] and s["x-content-type-options"] == "nosniff"


def test_every_form_carries_the_csrf_field(client):
    for path in ["/", "/profile", "/settings", "/about", "/rules", "/rules/hands", "/play"]:
        html = client.get(path).text
        for form in re.findall(r"<form\b.*?</form>", html, re.S):
            if 'method="post"' in form:
                assert 'name="csrf"' in form, path


# --- pages -------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("path", ["/", "/profile", "/settings", "/about", "/rules", "/rules/hands", "/play"])
def test_pages_follow_the_kindle_rules(client, path):
    html = client.get(path).text
    assert len(re.findall(r'class="[^"]*\bpri\b', html)) <= 1
    assert "<select" not in html and "<details" not in html and "<img" not in html
    assert not re.search(r'<input(?![^>]*type="(hidden|radio)")', html), "no typing"
    assert not re.search(r"[\u2660-\u2667]", html), "cards as letters, not suit symbols"


def test_about_has_the_chips_notice_and_18_plus(client):
    t = client.get("/about").text
    for phrase in ["no monetary value", "cannot be bought, sold", "transferred or redeemed", "bots are always labelled",
                   "18 or older"]:
        assert phrase in t


def test_home_links(client):
    t = client.get("/").text
    assert 'class="btn pri wide" href="/play"' in t
    for p in ["/profile", "/settings", "/about"]:
        assert f'href="{p}"' in t


def test_404_is_a_page(client):
    r = client.get("/nowhere")
    assert r.status_code == 404 and 'class="btn pri"' in r.text


def test_healthz(client):
    assert client.get("/healthz").text == "ok"


# --- beacon ------------------------------------------------------------------------------------------------------
def test_beacon_stores_numbers_not_text(client):
    client.get("/")
    aid = store_of(client).token_account(hash_token(client.cookies[COOKIE]))[0]
    assert client.get("/r?e=load&w=618&h=716&dh=700&dpr=2&p=/").status_code == 204
    assert client.get("/r?e=tap&x=590&y=650.4&t=a&c=btn%20pri&p=/&text=secret").status_code == 204
    assert client.get("/r?e=bogus&w=1").status_code == 204
    assert client.get("/r?e=load&w=<script>").status_code == 204
    ev = store_of(client).events()
    assert [e["kind"] for e in ev] == ["load", "tap", "load"]
    assert ev[1]["data"] == {"x": 590, "y": 650, "tag": "a", "cls": "btn pri"}
    assert ev[1]["account_id"] == aid and ev[1]["path"] == "/"
    assert ev[0]["data"]["w"] is None
    assert "secret" not in str(ev)


def test_beacon_never_creates_accounts(client):
    client.get("/r?e=load&w=1&h=1&dh=1&dpr=1")
    assert COOKIE not in client.cookies
    assert store_of(client).conn.execute("SELECT COUNT(*) FROM accounts").fetchone()[0] == 0


def test_game_routes_hook_uses_placeholder_until_game_exists(client):
    import importlib.util
    if importlib.util.find_spec("einkpoker.web.game") is None:
        assert "being built" in client.get("/play").text
