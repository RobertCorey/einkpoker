"""The Short Deck: liar's dice, its bots, the pages of the book, and playing Melville's world to the end over HTTP."""
import html
import random
import re

import pytest
from starlette.testclient import TestClient

from einkpoker import dice
from einkpoker.store import Store
from einkpoker.web import books, deck
from einkpoker.web.app import create_app
from einkpoker.web.security import COOKIE, hash_token, new_token
from test_fit import check, k  # noqa: F401 - k is a fixture


# --- the game ------------------------------------------------------------------------------------------------------
def test_raises_go_one_higher_and_no_further():
    assert dice.raises(None, 6, False)[0] == (1, 1) and dice.raises(None, 6, False)[-1] == (2, 6)
    assert dice.raises((2, 4), 6, False) == [(2, 5), (2, 6), (3, 1), (3, 2), (3, 3), (3, 4), (3, 5), (3, 6)]
    assert dice.raises((2, 4), 8, True) == [(2, 5), (2, 6), (3, 2), (3, 3), (3, 4), (3, 5), (3, 6)]
    assert dice.raises((6, 6), 6, False) == []


def test_counting_and_odds():
    assert dice.count([1, 1, 4], 4, False) == 1 and dice.count([1, 1, 4], 4, True) == 3
    assert dice.stands((3, 4), [1, 4, 5], [4, 2, 2], True) and not dice.stands((3, 4), [1, 4, 5], [4, 2, 2], False)
    assert dice.chance(0, 3, False) == pytest.approx(1) and dice.chance(1, 1, True) == pytest.approx(1 / 3)
    assert dice.chance(4, 3, False) == 0


def test_the_merchant_never_lies_and_the_gentleman_does():
    rng = random.Random(3)
    lies = {"trusting": 0, "swindler": 0}
    for style in lies:
        for _ in range(500):
            own, bid = dice.roll(3, rng), rng.choice([None, (1, 3), (2, 2), (2, 5)])
            move = dice.decide(own, 3, bid, False, style, rng)
            assert move is None or move in dice.raises(bid, 6, False)
            lies[style] += bool(move) and dice.is_bluff(own, move, False) and any(d > (bid or (0, 0))[1] for d in own)
    assert lies["trusting"] == 0 and lies["swindler"] > 50


def test_the_tell_is_exact_and_his_dice_stay_hidden():
    rng = random.Random(4)
    seen = 0
    for _ in range(300):
        g = deck.new_game(1, rng)
        deck.deal(g, "him", rng)
        line = next(x for x in books.PLAIN + books.SWEET if g["said"] == x.format(b=deck.cap(deck.say(*g["bid"])),
                                                                                  l=deck.say(*g["bid"])))
        assert (line in books.SWEET) == dice.is_bluff(g["his"], g["bid"], True)
        seen += line in books.SWEET
        v = deck.view(g)
        assert v["his"] == [0] * 4 and "result" not in v
    assert seen > 20


def test_losing_a_doubt_costs_a_die():
    g = deck.new_game(0, random.Random(1))
    g.update(bid=[2, 5], by="him", mine=[1, 2, 5], his=[3, 4, 5])
    assert deck.act(g, "doubt", None)
    assert g["loser"] == "you" and (g["you"], g["him"]) == (2, 3) and g["phase"] == "result"
    assert deck.view(g)["result"][1] == "There are two fives. You lose a die."
    assert not deck.act(g, "doubt", None)


def test_pages_keep_every_word_and_a_page_is_never_overfull():
    for chapter in books.MELVILLE["chapters"]:
        whole = " ".join(t for kind, t in chapter if kind != "cut")
        for size in range(4):
            pages = books.pages(chapter, size)
            assert all(pages)
            assert " ".join(t for p in pages for kind, t in p if kind != "cut") == whole


# --- over HTTP -----------------------------------------------------------------------------------------------------
@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(str(tmp_path)), base_url="http://testserver") as c:
        c.get("/")
        yield c


def who(c):
    store = c.app.state.store
    return store, store.token_account(hash_token(c.cookies[COOKIE]))[0]


def post(c, path, **data):
    token = re.search(r'name="csrf" value="([^"]+)"', c.get("/settings").text).group(1)
    return c.post(deck.HOME + path, data={"csrf": token, **data})


def saved(c):
    store, aid = who(c)
    return store.load_game(aid, deck.KIND)


def ids(g):
    return {"game": g["id"], "seq": g["seq"]}


def state(c):
    return deck.progress(*who(c))["melville"]


def play(c, win):
    """Play the running game out; `win` picks who runs out of dice, by dealing each round's dice so."""
    store, aid = who(c)
    for _ in range(20):
        g = saved(c)
        if not (g["you"] and g["him"]):
            return post(c, "/next", **ids(g))
        if g["phase"] == "result":
            post(c, "/next", **ids(g))
            continue
        face = 2 if win else 6  # he named sixes: he has none, or all
        g.update(bid=[1, 6], by="him", said="", mine=[2] * g["you"], his=[face] * g["him"])
        store.save_game(aid, deck.KIND, g)
        page = c.get(deck.HOME).text
        assert page.count('aria-label="hidden"') == g["him"] and 'data-hand="' in page
        post(c, "/act", a="doubt", **ids(g))
        assert 'aria-label="hidden"' not in c.get(deck.HOME).text
    raise AssertionError("the game never ended")


def test_melvilles_world_from_the_first_page_to_the_card(client):
    c = client
    assert c.get("/deck").text.count("Go aboard") == 1
    assert c.get(deck.HOME).url.path == deck.HOME + "/book"  # nothing to play before you've read
    post(c, "/start", go="0")
    assert saved(c) is None
    assert c.get(deck.HOME + "/book?c=2").url.path == "/deck"  # and no reading ahead
    first = c.get(deck.HOME + "/book?c=0&p=99").text
    assert "perfect faith in everyone aboard" in first and 'type="submit">Play' in first
    assert "The merchant" in post(c, "/book").text
    post(c, "/start", go="1")
    assert saved(c) is None  # the gentleman isn't next yet
    post(c, "/start", go="0")
    assert 'href="/deck/melville" data-running' in c.get("/").text
    chips = who(c)[0].bankroll(who(c)[1])

    assert "sorry about it" in play(c, win=False).text and state(c)["read"] == 0
    post(c, "/start", go="0")
    assert "strangely can't recall his face" in html.unescape(play(c, win=True).text)
    assert "Ones are in disguise" in c.get(deck.HOME).text
    post(c, "/start", go="1")
    assert saved(c)["you"] == 4
    t = play(c, win=False).text  # a loss to him sends you back to the merchant
    assert "keeps the card" in t and state(c)["at"] == 0 and state(c)["read"] == 1

    for at in ("0", "1"):
        post(c, "/start", go=at)
        t = play(c, win=True).text
    assert "He lifts his hat" in t and "Something further may follow" in html.unescape(
        c.get(deck.HOME + "/book?c=2&p=99").text)
    assert state(c) == {"read": 2, "at": 0, "won": 1, "lost": None} and saved(c) is None
    assert "46 cards" in c.get("/deck").text and "1 of 26 challenges" in c.get("/").text
    assert "Lost cards found" in c.get("/profile?p=5").text
    assert who(c)[0].bankroll(who(c)[1]) == chips


def test_stale_and_illegal_moves_do_nothing(client):
    c = client
    c.get("/deck")
    post(c, "/book")
    post(c, "/start", go="0")
    g = saved(c)
    for bad in ("doubt", "b3.1", "b1.7", "b0.1", "", "fold"):  # nothing to doubt yet, and no bid like these
        post(c, "/act", a=bad, **ids(g))
    post(c, "/act", a="b1.1", game=g["id"], seq=g["seq"] + 1)
    post(c, "/act", a="b1.1", game="nope", seq=g["seq"])
    post(c, "/next", **ids(g))
    assert saved(c) == g
    post(c, "/act", a="b1.1", **ids(g))
    after = saved(c)
    assert after["seq"] == g["seq"] + 1
    post(c, "/act", a="b1.1", **ids(g))  # a double tap
    assert saved(c) == after


# --- on the Kindle -------------------------------------------------------------------------------------------------
def screens(store, aid):
    def put(read, at=0, won=0, lost=None, game=None):
        store.save_game(aid, deck.PROGRESS_KIND, {"melville": {"read": read, "at": at, "won": won, "lost": lost}})
        store.delete_game(aid, deck.KIND)
        if game:
            store.save_game(aid, deck.KIND, game)
    put(-1)
    yield "hub-new", "/deck"
    for size_pages in range(1, 1 + max(len(books.pages(books.BOARDING, z)) for z in range(4))):
        yield f"boarding-{size_pages}", f"{deck.HOME}/book?c=0&p={size_pages}"
    put(2, won=1)
    yield "hub-won", "/deck"
    for c in (1, 2):
        for p in range(1, 1 + max(len(books.pages(books.MELVILLE["chapters"][c], z)) for z in range(4))):
            yield f"chapter{c}-{p}", f"{deck.HOME}/book?c={c}&p={p}"
    for at in (0, 1):
        put(1, at=at, lost=0 if at == 0 else None)
        yield f"start-{at}", deck.HOME
    put(1, at=0, lost=1)
    yield "start-lost", deck.HOME
    longest = max(books.SWEET, key=len).format(b="Four threes", l="four threes")
    for at in (0, 1):
        g = deck.new_game(at, random.Random(2))
        put(1, at=at, game=g)
        yield f"open-{at}", deck.HOME
        g.update(bid=[4, 3], by="him", said=longest)
        put(1, at=at, game=g)
        yield f"turn-{at}", deck.HOME
        deck.act(g, "doubt", None)
        put(1, at=at, game=g)
        yield f"over-{at}", deck.HOME


@pytest.mark.browser
@pytest.mark.parametrize("size,night,zoom", [("pw5", "0", "0"), ("pw5", "1", "3"), ("reader", "0", "3"),
                                             ("pw5", "0", "1"), ("pw5", "0", "2")])
def test_deck_screens_fit(server, data_dir, k, size, night, zoom):  # noqa: F811
    s = Store(f"{data_dir}/einkpoker.sqlite3")
    aid = s.create_account("Gray Heron 41")
    tok = new_token()
    s.add_token(aid, hash_token(tok))
    k.fresh(size)
    k.ctx.add_cookies([{"name": COOKIE, "value": tok, "url": server.url},
                       {"name": "ep_night", "value": night, "url": server.url},
                       {"name": "ep_size", "value": zoom, "url": server.url}])
    bad = []
    for name, path in screens(s, aid):
        k.goto(server.url + path)
        k.shot(f"deck-{size}-n{night}-z{zoom}-{name}")
        try:
            nat = check(k, f"{size} z{zoom} {name}")
            over = k.page.evaluate("() => { const r = document.querySelector('.read'); if (!r) return 0; const l = "
                                   "[...r.querySelectorAll('p')].pop(); return l.getBoundingClientRect().bottom - "
                                   "document.querySelector('.bar').getBoundingClientRect().top; }")
            assert over <= 0, f"{size} z{zoom} {name}: text runs {over}px under the buttons"
            print(name, nat)
        except AssertionError as e:
            bad.append(str(e).split("\n")[0])
    s.close()
    assert not bad, "\n".join(bad)


@pytest.mark.browser
def test_tapping_the_page_turns_it(server, k):  # noqa: F811
    """The right of the page goes on and the left third goes back, where rob's thumb lands."""
    k.fresh("pw5")
    k.goto(server.url + "/deck/melville/book?c=0")
    n = "() => +document.querySelector('.read').dataset.page"
    for x, y, want in ((590, 160, 2), (590, 160, 3), (90, 120, 2)):
        with k.page.expect_navigation(wait_until="load"):
            k.page.mouse.click(x, y)
        assert k.page.evaluate(n) == want
