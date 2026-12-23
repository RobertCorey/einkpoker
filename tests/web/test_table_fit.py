"""The table screens fit both Kindles, by day and by night, at normal and at the largest text size, in the worst
states we can build (six seats with the longest bot names, side pots, skipped-hand notes, a full hand history)."""
import pytest

import states
from einkpoker.store import Store
from einkpoker.web import game
from einkpoker.web.accounts import longest_name
from einkpoker.web.security import COOKIE, hash_token, new_token
from kindle import SIZES, SLACK

pytestmark = pytest.mark.browser
EDGE = 40
NATURAL = ("() => { const b = document.body; const old = b.style.minHeight; b.style.minHeight = '0'; let m = 0;"
           " for (const e of b.querySelectorAll('*')) { const r = e.getBoundingClientRect();"
           " if (r.height && r.bottom > m) m = r.bottom; } b.style.minHeight = old; return Math.ceil(m); }")
TALLEST = {}


@pytest.fixture(scope="module")
def player(server, data_dir):
    s = Store(f"{data_dir}/einkpoker.sqlite3")
    aid = s.create_account(longest_name())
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


def check(k, label):
    f = k.fit()
    w, h = SIZES[k.size]
    assert f.ok, f"{label}: {f.content_height}px tall, {f.scroll_width}px wide"
    nat = k.page.evaluate(NATURAL)
    assert nat <= h - SLACK, f"{label}: natural height {nat}"
    assert not k.errors, f"{label}: {k.errors}"
    pri = k.page.locator(".pri")
    assert pri.count() == 1, f"{label}: {pri.count()} .pri"
    box = pri.bounding_box()
    assert box["x"] + box["width"] >= w - EDGE, f"{label}: .pri not at the right edge"
    assert box["y"] + box["height"] >= h * 0.75, f"{label}: .pri not at the bottom"
    return nat


ROW = ("() => Array.from(document.querySelectorAll('.rz')).map(b => { const r = b.getBoundingClientRect();"
       " const t = document.createRange(); t.selectNodeContents(b.firstChild);"
       " return {left: r.left, right: r.right, over: b.scrollWidth > b.clientWidth + 1,"
       " size_lines: t.getClientRects().length, amt_lines: b.querySelector('.amt').getClientRects().length}; })")


def check_raise_row(k, label, n):
    """The raise row has `n` buttons, each on screen with its size and its amount on one line each."""
    w, _ = SIZES[k.size]
    row = k.page.evaluate(ROW)
    assert len(row) == n, f"{label}: {len(row)} raise buttons"
    for b in row:
        assert 0 <= b["left"] and b["right"] <= w, f"{label}: raise button off screen {b}"
        assert not b["over"] and b["size_lines"] == 1 and b["amt_lines"] == 1, f"{label}: raise button wraps {b}"


def check_more(k, url, zoom, label, n):
    """At the larger text sizes a More button shows every size; it isn't there when they're all on screen."""
    k.goto(url + "?more=1")
    check(k, f"{label} more")
    check_raise_row(k, f"{label} more", n)
    k.shot(f"more-{label.replace(' ', '-')}")
    assert k.page.locator("a.btn", has_text="Less").count() == (zoom == "3")
    k.goto(url)
    assert k.page.locator("a.btn", has_text="More").count() == (zoom == "3")
    k.goto(url + "/stats")
    check(k, f"{label} stats")
    k.shot(f"stats-{label.replace(' ', '-')}")
    k.goto(url)


LINES = ("() => { const q = s => document.querySelector(s); const r = e => e.getBoundingClientRect();"
         " const d = q('.you .hd'); return {you: r(q('.you')).height, board: r(q('.cards')).height,"
         " links: r(q('.tlinks')).top, brand: r(q('.brand')).bottom,"
         " cut: d ? d.scrollWidth > d.clientWidth + 1 : false, words: d ? d.innerText : ''}; }")


def check_lines(k, label):
    """The top line (brand, Last hand, Auto-fold, ...) and the You line (cards, hand words, pot) are one line
    each, and the hand words are never cut short."""
    m = k.page.evaluate(LINES)
    assert m["links"] < m["brand"], f"{label}: the top line wraps {m}"
    assert m["you"] < 1.5 * m["board"], f"{label}: the You line wraps {m}"
    assert not m["cut"], f"{label}: the hand words are cut short {m}"
    return m


def over_state():
    g = states.showdown_side_pots()
    g.update(place=2, prize=525, phase="over")
    return g


@pytest.mark.parametrize("size", ["pw5", "reader"])
@pytest.mark.parametrize("night,zoom", [("0", "0"), ("1", "0"), ("0", "3"), ("1", "3")])
def test_table_screens_fit(server, player, k, size, night, zoom):
    store, aid, tok = player
    k.fresh(size)
    k.ctx.add_cookies([{"name": COOKIE, "value": tok, "url": server.url},
                       {"name": "ep_night", "value": night, "url": server.url},
                       {"name": "ep_size", "value": zoom, "url": server.url}])
    tag = f"{size}-n{night}-z{zoom}"
    store.delete_game(aid, game.KIND)
    for path, name in [("/play", "setup"), ("/play/buyin?seats=6", "buyin"), ("/play/autofold", "autofold")]:
        k.goto(server.url + path)
        check(k, f"{tag} {name}")
        k.shot(f"table-{tag}-{name}")
    for which, build in states.STATES.items():
        states.install(store, aid, build())
        k.goto(server.url + "/play")
        nat = check(k, f"{tag} {which}")
        words = check_lines(k, f"{tag} {which}")["words"]
        if which == "river-words":
            assert words == ("two pair, Q-7" if zoom == "3" else "two pair, queens and sevens"), words
        if which == "four-raises":
            check_raise_row(k, f"{tag} {which}", 4 if zoom == "3" else 7)
            check_more(k, server.url + "/play", zoom, f"{tag} {which}", 7)
        TALLEST[(size, zoom)] = max(TALLEST.get((size, zoom), (0, "")), (nat, which))
        print(f"{tag} {which}: natural height {nat}")
        k.shot(f"table-{tag}-{which}")
    # the showdown state is installed: its history, page by page, then the deck check
    k.goto(server.url + "/play/last")
    p = 1
    while True:
        check(k, f"{tag} last hand page {p}")
        k.shot(f"table-{tag}-last-{p}")
        nxt = k.page.locator("a", has_text="Next page").or_(k.page.locator("a", has_text="Deck check"))
        if not nxt.count():
            break
        with k.page.expect_navigation(wait_until="load"):
            nxt.first.click()
        p += 1
    assert p >= 2 and k.page.locator(".deck").count() == 3
    store.delete_game(aid, game.KIND)
    store.save_game(aid, game.DONE_KIND, over_state())
    k.goto(server.url + "/play/over")
    check(k, f"{tag} over")
    assert k.page.locator("[data-sng-over]").count() == 1
    k.shot(f"table-{tag}-over")
    print(f"{tag} tallest table screen: {TALLEST[(size, zoom)]}")
