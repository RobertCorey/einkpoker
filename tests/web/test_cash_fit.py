"""The cash screens fit both Kindles, by day and by night, at normal and at the largest text size, in the worst states
we can build (cash_states.py), plus the lobby (with a last-session line), the options page and the last hand."""
import pytest

import cash_states
import states
from einkpoker.store import Store
from einkpoker.web import cash, game
from einkpoker.web.accounts import longest_name
from einkpoker.web.security import COOKIE, hash_token, new_token
from test_table_fit import check, check_lines, check_more, check_raise_row

pytestmark = pytest.mark.browser
TALLEST = {}


@pytest.fixture(scope="module")
def rich(server, data_dir):
    """An account with a seven-digit bankroll (every stake open) and a long last-session line."""
    s = Store(f"{data_dir}/einkpoker.sqlite3")
    aid = s.create_account(longest_name())
    s.add_chips(aid, 9_997_500, "bonus")
    s.save_game(aid, cash.STATS_KIND, {"max_bb": 50, "autotopup": True, "last": {
        "stake": "25/50", "n": 6, "hands": 1234, "net": -123450, "bb": 50, "out": 1234567,
        "line": cash.session_line({"hands": 1234, "net": -123450, "bb": 50})}})
    tok = new_token()
    s.add_token(aid, hash_token(tok))
    yield s, aid, tok
    s.close()


@pytest.fixture
def k(kindle):
    def fresh(size):
        kindle.ctx.close()
        kindle.errors.clear()
        return kindle.new_context(size)
    kindle.fresh = fresh
    yield kindle
    fresh("pw5")


@pytest.mark.parametrize("size", ["pw5", "reader"])
@pytest.mark.parametrize("night,zoom", [("0", "0"), ("1", "0"), ("0", "3"), ("1", "3")])
def test_cash_screens_fit(server, rich, k, size, night, zoom):
    store, aid, tok = rich
    k.fresh(size)
    k.ctx.add_cookies([{"name": COOKIE, "value": tok, "url": server.url},
                       {"name": "ep_night", "value": night, "url": server.url},
                       {"name": "ep_size", "value": zoom, "url": server.url}])
    tag = f"{size}-n{night}-z{zoom}"
    store.delete_game(aid, cash.KIND)
    for path, name in [("/cash", "lobby"), ("/cash?seats=2", "lobby-hu"), ("/cash/options", "options"),
                       ("/play/autofold?back=/cash", "autofold"),
                       ("/cash/last", "last-none")]:
        k.goto(server.url + path)
        check(k, f"{tag} {name}")
        k.shot(f"cash-{tag}-{name}")
    assert k.page.locator(".pri").count() == 1
    stats = store.load_game(aid, cash.STATS_KIND)
    for which, build in cash_states.STATES.items():
        store.save_game(aid, cash.STATS_KIND, dict(stats, autotopup=which != "cash-short"))  # Top up shows
        cash_states.install(store, aid, build())
        k.goto(server.url + "/cash")
        nat = check(k, f"{tag} {which}")
        check_lines(k, f"{tag} {which}")
        assert k.page.locator(".leave").count() >= 1
        if which == "cash-short":
            assert k.page.locator("button", has_text="Top up").count() == 1
            assert k.page.locator(".rz").count() >= 2  # the raise row as well
        if which == "cash-four-raises":
            check_raise_row(k, f"{tag} {which}", 4 if zoom == "3" else 6)
            check_more(k, server.url + "/cash", zoom, f"{tag} {which}", 6)
        if which == "cash-short":  # home with both games running
            states.install(store, aid, states.your_turn_flop())
            k.goto(server.url + "/")
            check(k, f"{tag} home")
            assert k.page.locator("[data-running]").count() == 2
            assert k.page.evaluate("() => [...document.querySelectorAll('.tile b, .tl')]"
                                   ".filter(e => e.scrollWidth > e.clientWidth).length") == 0, "a tile's words are cut"
            k.shot(f"cash-{tag}-home")
            store.delete_game(aid, game.KIND)
            k.goto(server.url + "/cash")
        if which == "cash-last-hand":
            assert k.page.locator(".pri").inner_text() == "Cash out"
        if which == "cash-busted":
            assert "Rebuy" in k.page.locator(".pri").inner_text()
        TALLEST[(size, zoom)] = max(TALLEST.get((size, zoom), (0, "")), (nat, which))
        print(f"{tag} {which}: natural height {nat}")
        k.shot(f"cash-{tag}-{which}")
    store.save_game(aid, cash.STATS_KIND, stats)
    for whole, beat, first in ((True, True, True), (True, True, False), (True, False, False), (False, False, False)):
        store.save_game(aid, cash.STATS_KIND, dict(stats, won={"50": 1}, last=dict(
            stats["last"], whole=whole, beat=beat, first=first)))
        g = store.load_game(aid, cash.KIND)
        store.delete_game(aid, cash.KIND)
        k.goto(server.url + "/cash/over")
        assert k.page.locator("[data-night-over]").count() == 1
        check(k, f"{tag} night over")
        k.shot(f"cash-{tag}-over")
        cash_states.install(store, aid, g)
    store.save_game(aid, cash.STATS_KIND, stats)
    k.goto(server.url + "/cash/last")
    p = 1
    while True:
        check(k, f"{tag} last hand page {p}")
        nxt = k.page.locator("a", has_text="Next page").or_(k.page.locator("a", has_text="Deck check"))
        if not nxt.count():
            break
        with k.page.expect_navigation(wait_until="load"):
            nxt.first.click()
        p += 1
    assert p >= 2
    print(f"{tag} tallest cash table screen: {TALLEST[(size, zoom)]}")
