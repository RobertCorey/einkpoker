"""The career screens fit both Kindles, by day and by night, at normal and at the largest text size: home with the
bonus row and with the refill row, every profile page for a new player and for the widest record we can build, and
the cash table when you're busted and broke (Claim refill as the default, or beside a small rebuy)."""
import time

import pytest

import cash_states
from einkpoker.store import Store
from einkpoker.web import career, cash
from einkpoker.web.accounts import longest_name
from einkpoker.web.security import COOKIE, hash_token, new_token
from test_fit import check

pytestmark = pytest.mark.browser


def _account(s, name=None, chips=None):
    aid = s.create_account(name or longest_name())
    if chips is not None and chips != 2500:
        if chips > 2500:
            s.add_chips(aid, chips - 2500, "bonus")
        else:
            s.add_chips(aid, chips - 2500, "sng_buyin")
    tok = new_token()
    s.add_token(aid, hash_token(tok))
    return aid, tok


@pytest.fixture(scope="module")
def people(server, data_dir):
    s = Store(f"{data_dir}/einkpoker.sqlite3")
    out = {}
    yesterday = career.day_before(career.utc_day(time.time()))
    # Rich, long-named, a 999-day streak and a high level: the widest bonus row and level line.
    aid, out["bonus"] = _account(s, chips=9_999_999)
    s.update_career(aid, bonus_day=yesterday, bonus_streak=998, xp=123_456)
    # Broke: the refill row instead.
    _, out["refill"] = _account(s, chips=0)
    # A new player's profile.
    _, out["new"] = _account(s, name="Gray Heron 41")
    # The widest record: every stake with big numbers, every kind of sit-and-go win, every trophy.
    aid, out["veteran"] = _account(s, chips=9_999_999)
    for sb, bb in cash.STAKES:
        s.add_cash_hands(aid, sb, bb, 123_456, -bb * 99_999)
    for i, (seats, tier) in enumerate((n, t) for n in (2, 3, 6) for t in (100, 250, 500, 1000)):
        for j in range(12):
            s.add_sng_result(aid, f"g{i}-{j}", seats, tier, 1, tier * 2)
    s.add_sng_result(aid, "lost", 6, 1000, 6, 0)
    s.update_career(aid, xp=1_234_567, best_session_bb=12_345.5, big_pot=1_234_567, big_pot_bb=50)
    # Busted at a cash table: with nothing behind (Claim refill is the default) and with 300 (Rebuy, refill row).
    for key, chips in (("broke0", 0), ("broke300", 300)):
        aid, out[key] = _account(s, chips=chips)
        s.save_game(aid, cash.KIND, cash_states.busted())
    s.close()
    return out


@pytest.fixture
def k(kindle):
    def fresh(size):
        kindle.ctx.close()
        kindle.errors.clear()
        return kindle.new_context(size)
    kindle.fresh = fresh
    yield kindle
    fresh("pw5")


def visit(k, server, tok, night, zoom, size):
    k.fresh(size)
    k.ctx.add_cookies([{"name": COOKIE, "value": tok, "url": server.url},
                       {"name": "ep_night", "value": night, "url": server.url},
                       {"name": "ep_size", "value": zoom, "url": server.url}])


@pytest.mark.parametrize("size", ["pw5", "reader"])
@pytest.mark.parametrize("night,zoom", [("0", "0"), ("1", "0"), ("0", "3"), ("1", "3")])
def test_career_screens_fit(server, people, k, size, night, zoom):
    tag = f"{size}-n{night}-z{zoom}"
    shots = [("bonus", "/", "home-bonus"), ("refill", "/", "home-refill"), ("refill", "/cash", "lobby-refill")]
    shots += [(who, f"/profile?p={p}", f"profile-{who}-{p}") for who in ("new", "veteran") for p in range(1, 5)]
    shots += [("broke0", "/cash", "table-broke"), ("broke300", "/cash", "table-broke-rebuy")]
    for who, path, name in shots:
        visit(k, server, people[who], night, zoom, size)
        k.goto(server.url + path)
        nat = check(k, f"{tag} {name}")
        body = k.page.inner_text("body")
        if name == "home-bonus":
            assert "Daily bonus: 2,500 (day 999)" in body and k.page.locator("[data-bonus]").count() == 1
        if name in ("home-refill", "lobby-refill"):
            assert "Refill:" in body and "Daily bonus" not in body
        if name == "table-broke":
            assert "Claim refill" in k.page.locator(".pri").inner_text()
        if name == "table-broke-rebuy":
            assert "Rebuy 300" in k.page.locator(".pri").inner_text() and "Refill: 2,200" in body
        print(f"{tag} {name}: natural height {nat}")
        k.shot(f"career-{tag}-{name}")
