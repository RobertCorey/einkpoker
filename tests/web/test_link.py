"""Linking a second device with a pairing code (web/link.py), over HTTP: two browsers, one account."""
import re

import pytest
from starlette.testclient import TestClient

from einkpoker.web import link
from einkpoker.web.app import create_app
from einkpoker.web.security import COOKIE, hash_token


@pytest.fixture
def app(tmp_path):
    app = create_app(str(tmp_path))
    app.state.now = [1_700_000_000.0]
    app.state.store.clock = lambda: app.state.now[0]
    return app


@pytest.fixture
def browser(app):
    """Makes browsers, each with its own cookies (and its own network if given an address)."""
    opened = []

    def make(ip="192.0.2.1"):
        c = TestClient(app, client=(ip, 5000)).__enter__()
        opened.append(c)
        return c
    yield make
    for c in opened:
        c.__exit__(None, None, None)


def csrf(c):
    return re.search(r'name="csrf" value="([0-9a-f]+)"', c.get("/settings").text).group(1)


def post(c, path, /, **data):
    return c.post(path, data={**data, "csrf": csrf(c)}, follow_redirects=False)


def account(c):
    s = c.app.state.store
    return s.account(s.token_account(hash_token(c.cookies[COOKIE]))[0])


def show_code(c):
    r = post(c, "/link/code")
    assert r.status_code == 303 and r.headers["location"] == "/link"
    return re.search(r"data-code>([^<]+)<", c.get("/link").text).group(1)


def played(c, chips=300):
    """Give this browser's account something to lose."""
    c.get("/")
    c.app.state.store.add_chips(account(c).id, chips, "bonus")
    return account(c)


def choose(c, code, keep):
    r = post(c, "/join", c=code)
    assert r.status_code == 303, r.text
    page = c.get(r.headers["location"])
    assert page.status_code == 200
    return page.text, post(c, "/join/confirm", c=link.clean_code(code), keep=keep)


def test_a_phone_joins_the_kindles_account(browser):
    kindle, phone = browser(), browser("198.51.100.7")
    mine = played(kindle)
    page, r = choose(phone, show_code(kindle), "there")
    assert mine.name in page and "2,800 chips" in page and "lost" not in page
    assert r.status_code == 303 and r.headers["location"] == "/link"
    assert account(phone) == account(kindle) == mine
    assert "2,800 chips" in phone.get("/").text
    for c in (phone, kindle):  # both screens say it worked
        assert "data-linked" in c.get("/link").text
    assert phone.cookies[COOKIE] != kindle.cookies[COOKIE]


def test_both_devices_play_the_same_game_and_an_old_page_does_nothing(browser):
    kindle, phone = browser(), browser()
    played(kindle)
    choose(phone, show_code(kindle), "there")
    post(kindle, "/play/start", seats="2", buyin="100")
    store, aid = kindle.app.state.store, account(kindle).id

    def table(c):  # the table's hidden fields: which game, hand and action the page was drawn for
        return dict(re.findall(r'name="(game|hand|seq)" value="([^"]*)"', c.get("/play").text))
    old = table(phone)
    assert old == table(kindle) and old["game"]
    post(kindle, "/play/act", a="fold", **old)
    before = store.load_game(aid, "sng")
    post(phone, "/play/act", a="fold", **old)  # the phone's page is from before the Kindle's fold
    assert store.load_game(aid, "sng") == before
    assert table(phone) == table(kindle) != old


def test_a_kindle_that_lost_its_account_gets_it_back_from_the_phone(browser):
    """The new Kindle only shows a code: the played account wins by default, and nothing is typed on the Kindle."""
    kindle, phone = browser(), browser()
    mine = played(phone)
    page, _ = choose(phone, show_code(kindle), "here")
    assert re.search(rf'value="here"><button class="btn pri" type="submit">Use {mine.name}<', page)
    assert account(kindle) == account(phone) == mine


def test_two_played_accounts_warn_and_never_merge(browser):
    kindle, phone = browser(), browser()
    a, b = played(kindle, 300), played(phone, 700)
    page, _ = choose(phone, show_code(kindle), "there")
    assert "the one you don't pick is lost" in page and a.name in page and b.name in page
    s = kindle.app.state.store
    assert account(phone) == a
    assert s.bankroll(a.id) == 2800 and s.bankroll(b.id) == 3200  # no chips moved


def test_no_loss_warning_when_another_device_still_has_the_account(browser):
    kindle, phone, laptop = browser(), browser(), browser()
    b = played(phone)
    choose(laptop, show_code(phone), "there")
    a = played(kindle)
    page = phone.get(f"/join?c={link.clean_code(show_code(kindle))}").text
    assert f"No other device has {a.name}" in page and f"No other device has {b.name}" not in page


def test_a_code_works_once(browser):
    kindle, phone, stranger = browser(), browser(), browser()
    played(kindle)
    code = show_code(kindle)
    choose(phone, code, "there")
    assert post(stranger, "/join", c=code).status_code == 400
    assert post(stranger, "/join/confirm", c=link.clean_code(code), keep="there").status_code == 400
    assert account(stranger) != account(kindle)


def test_a_code_runs_out_after_ten_minutes(browser, app):
    kindle, phone = browser(), browser()
    code = show_code(kindle)
    app.state.now[0] += link.CODE_TTL - 1
    assert post(phone, "/join", c=code).status_code == 303
    app.state.now[0] += 1
    assert post(phone, "/join", c=code).status_code == 400
    assert post(phone, "/join/confirm", c=link.clean_code(code), keep="there").status_code == 400
    assert "data-code" not in kindle.get("/link").text and account(phone) != account(kindle)


def test_a_new_code_ends_the_old_one(browser):
    kindle, phone = browser(), browser()
    old, new = show_code(kindle), show_code(kindle)
    assert old != new
    assert post(phone, "/join", c=old).status_code == 400 and post(phone, "/join", c=new).status_code == 303


def test_a_code_dies_when_its_device_changes_account(browser):
    kindle, phone, third = browser(), browser(), browser()
    played(phone)
    kindle_code = show_code(kindle)
    choose(kindle, show_code(phone), "there")
    assert post(third, "/join", c=kindle_code).status_code == 400
    assert "data-linked" in kindle.get("/link").text


def test_reloading_the_code_page_keeps_the_code(browser):
    kindle = browser()
    code = show_code(kindle)
    page = kindle.get("/link?checked=1").text
    assert f"data-code>{code}<" in page and "Not used yet" in page and "<svg" in page
    assert "Not used yet" not in kindle.get("/link").text


def test_own_code_and_an_already_linked_device(browser):
    kindle, phone = browser(), browser()
    played(kindle)
    r = kindle.get(f"/join?c={link.clean_code(show_code(kindle))}")
    assert r.status_code == 400 and "device showing that code" in r.text
    choose(phone, show_code(kindle), "there")
    assert "already play as" in phone.get(f"/join?c={link.clean_code(show_code(kindle))}").text


def test_guessing_is_limited_per_network(browser, app):
    kindle, guesser, elsewhere = browser(), browser("203.0.113.5"), browser("203.0.113.6")
    code = show_code(kindle)
    tok = csrf(guesser)
    for i in range(link.MISSES_PER_WINDOW):
        if i % 2:  # typing and scanning count together
            assert guesser.get("/join?c=222222").status_code == 400
        else:
            assert guesser.post("/join", data={"c": "nope", "csrf": tok}).status_code == 400
    assert guesser.get(f"/join?c={link.clean_code(code)}").status_code == 429  # even the right one, now
    assert guesser.post("/join/confirm", data={"c": link.clean_code(code), "keep": "there",
                                               "csrf": tok}).status_code == 429
    assert elsewhere.get(f"/join?c={link.clean_code(code)}").status_code == 200
    app.state.now[0] += link.MISS_WINDOW
    assert post(guesser, "/join", c="222222").status_code == 400  # counted afresh


def test_posts_need_the_devices_own_csrf_token(browser):
    kindle, phone = browser(), browser()
    code = link.clean_code(show_code(kindle))
    phone.get("/")
    before = account(phone)
    for tok in ("", csrf(kindle)):
        assert phone.post("/join/confirm", data={"c": code, "keep": "there", "csrf": tok}).status_code == 403
    assert account(phone) == before


def test_opening_links_changes_nothing(browser):
    kindle, phone = browser(), browser()
    code = link.clean_code(show_code(kindle))
    phone.get("/")
    before = account(phone)
    assert phone.get(f"/join?c={code}").status_code == 200
    assert phone.get("/join/confirm").status_code == 405 and phone.get("/link/code").status_code == 405
    assert post(phone, "/join/confirm", c=code, keep="maybe").status_code == 400
    assert account(phone) == before


@pytest.mark.parametrize("typed", ["K7M4XQ", "k7m4xq", " k7m 4xq ", "K7M-4XQ"])
def test_typed_codes_are_forgiving(typed):
    assert link.clean_code(typed) == "K7M4XQ"


def test_lookalikes_and_junk():
    assert link.clean_code("ZSB ZSB") == "258258"
    for bad in [None, "", "K7M4X", "K7M4XQ2", "K7M4XO", "K7M4X1", "é" * 6, "٣" * 6, "K" * 500]:
        assert link.clean_code(bad) == ""
    assert all(link.clean_code(c) == c for c in (link.new_code() for _ in range(200)))


def test_settings_links_here(browser):
    assert 'href="/link">Link a device<' in browser().get("/settings").text
