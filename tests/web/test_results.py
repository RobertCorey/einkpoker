"""A hand you were in ends on its result page, showdown or not (rob, 2026-12-21: "sometimes they fold in river then
I've auto-folded to new hand, should see results"). Hands you folded before the flop without putting chips in
stay one-line notes."""
import random

import pytest

from einkpoker.poker import engine
from einkpoker.web import cash, game
from einkpoker.web import tableview as tv

KINDS = {"f": "fold", "c": "call", "k": "check", "r": "raise"}
NAMES = {"names": [None, "Mabel", "Otis", "Juniper", "Hugo", "Pearl"]}


def play(acts, button=0, stacks=None):
    """A 6-max hand at 10/20 after `acts`; seat 0 is you."""
    h = engine.new_hand(stacks or [2000] * 6, button, 10, 20, list(range(52)))
    toks = acts.split()
    while toks:
        k = KINDS[toks.pop(0)]
        to = int(toks.pop(0)) if k == "raise" else None
        engine.act(h, h.to_act, k, to)
    return engine.public_view(h, 0)


def test_you_called_then_folded_on_the_river():
    # Button (you) calls UTG's open; the blinds fold; checks to the river, where UTG bets and you fold.
    v = play("r 50 f f c f f k k k k r 100 f")
    assert v["finished"] and tv.played(v)
    assert tv.result_lines(NAMES, v) == ["Juniper wins 130, you folded on the river."]


def test_everyone_folded_to_your_raise():
    v = play("f f f r 50 f f")
    assert v["finished"] and tv.played(v)
    assert tv.result_lines(NAMES, v) == ["Everyone folded, you win 50."]


def test_big_blind_who_saw_a_flop_was_in_it():
    # UTG limps, everyone else folds, you check the big blind, then fold to a flop bet.
    v = play("c f f f f k k r 40 f", button=4)
    assert v["finished"] and tv.played(v)
    assert tv.result_lines(NAMES, v) == ["Mabel wins 50, you folded on the flop."]


def test_a_free_fold_before_the_flop_is_only_a_note():
    v = play("f f f f f", button=3)  # you fold under the gun
    assert v["finished"] and not tv.played(v)
    v = play("r 50 f f f f f", button=1)  # you fold the cutoff to an open
    assert v["finished"] and not tv.played(v)
    v = play("f f f f f", button=4)  # everyone folds to your big blind: a walk, nothing put in voluntarily
    assert v["finished"] and not tv.played(v)


def test_showdown_you_folded_says_so():
    # You call UTG's open on the button, fold to a flop bet; UTG and the big blind go to showdown.
    v = play("r 50 f f c f c k r 40 f c k k k k")
    assert v["finished"] and any(e["type"] == "show" for e in v["log"])
    lines = tv.result_lines(NAMES, v)
    assert lines[-1] == "You folded on the flop." and " wins " in lines[0]


class NoWallet:
    autotopup = False

    def bankroll(self):
        return 0

    def top_up(self, g):
        return 0


def hero_move(h):
    """Call before the flop (chips in voluntarily), then check or fold."""
    lg = engine.legal(h)
    if h.street == "preflop":
        return "check" if lg.can_check else "call"
    return "check" if lg.can_check else "fold"


RESULTS_WANTED = 8
MAX_STEPS = 5000


@pytest.mark.parametrize("table", ["sng", "cash"])
@pytest.mark.parametrize("style", ["off", "nit"])
def test_every_hand_you_were_in_ends_on_its_result(table, style, monkeypatch):
    """Play (calling before the flop, then check or fold) until RESULTS_WANTED result pages have been seen, starting
    a new table whenever one ends. Every result page must be a hand you were in, and a hand you called in must never
    be skipped. (A cash night's last hand always stays on screen, so there it's the table that ends, as in a
    sit-and-go.) Decks come from a seeded rng so a run is repeatable; the loop, not one game's luck, gives the count."""
    rng = random.Random(4)
    deck_rng = random.Random(9)

    def seeded_deck():
        deck = list(range(52))
        deck_rng.shuffle(deck)
        return deck
    monkeypatch.setattr(tv, "shuffled_deck", seeded_deck)

    def new_table():
        if table == "sng":
            g = game.new_game(6, 250)
            return g, game.deal(g), lambda h: game.advance(g, h, rng, style), lambda: game.deal(g)
        g, w = cash.new_table(6, 1, 2), NoWallet()

        def step(h):
            h = cash.advance(g, h, rng, style, w)
            return h, h.finished and cash.night_over(g)
        return g, cash.deal(g, w), step, lambda: cash.deal(g, w)

    g, h, step, deal = new_table()
    h, over = step(h)
    results = tables = 0
    for _ in range(MAX_STEPS):
        if results >= RESULTS_WANTED:
            break
        if over or g["phase"] == "busted":
            tables += 1
            g, h, step, deal = new_table()
            h, over = step(h)
            continue
        if g["phase"] == "result":
            v = engine.public_view(h, 0)
            assert h.finished and (tv.played(v) or any(e["type"] == "show" and e["seat"] == 0 for e in v["log"]))
            assert g["hand_no"] not in g["autofolded"]
            results += 1
            g["notes"], g["autofolded"], g["skipped"] = [], [], 0
            h, over = step(deal())
            continue
        assert g["phase"] == "act" and h.to_act == 0
        no = g["hand_no"]
        engine.act(h, 0, hero_move(h))
        mine = any(e["type"] == "action" and e["seat"] == 0 and e["action"] == "call" for e in h.log)
        g["notes"], g["autofolded"], g["skipped"] = [], [], 0
        h, over = step(h)
        if mine and not over and g["phase"] != "busted":
            # a hand you put chips into stays on screen until you tap Next: nothing after it is dealt yet
            assert g["hand_no"] == no, "a hand you were in was skipped"
    assert results >= RESULTS_WANTED, (
        f"only {results} result pages in {MAX_STEPS} steps over {tables + 1} tables ({table}, auto-fold {style})")


# --- on the page --------------------------------------------------------------------------------------------------
@pytest.fixture
def client(tmp_path):
    from starlette.testclient import TestClient

    from einkpoker.web.app import create_app
    with TestClient(create_app(str(tmp_path)), base_url="http://testserver") as c:
        yield c


def _aid(c):
    from einkpoker.web.security import COOKIE, hash_token
    return c.app.state.store.token_account(hash_token(c.cookies[COOKIE]))[0]


def test_the_river_fold_result_is_on_the_table(client):
    import states
    client.get("/")
    states.install(client.app.state.store, _aid(client), states.river_fold())
    t = client.get("/play").text
    assert '<p class="res">Marigold wins 1,300, you folded on the river.</p>' in t
    assert 'class="btn pri wide" type="submit">Next hand</button>' in t


def test_the_picker_goes_back_to_the_same_table(client):
    import re

    import cash_states
    client.get("/")
    store = client.app.state.store
    cash_states.install(store, _aid(client), cash_states.short_your_turn())
    before = client.get("/cash").text
    assert 'href="/play/autofold?back=/cash"' in before and "Fold</span>: Off</a>" in before
    page = client.get("/play/autofold?back=/cash").text
    tok = re.search(r'name="csrf" value="([0-9a-f]+)"', page).group(1)
    assert 'name="back" value="/cash"' in page and 'class="btn sty on" type="submit" name="style" value="off"' in page
    r = client.post("/play/autofold", data={"csrf": tok, "style": "tight", "back": "/cash"})
    assert r.url.path == "/cash" and "Fold</span>: Tight</a>" in r.text
    seq = re.compile(r'data-hand="\d+" data-seq="\d+"')
    assert seq.search(r.text).group(0) == seq.search(before).group(0)  # the same hand, the same action number
    assert cash.migrate(store.load_game(_aid(client), cash.KIND))["phase"] == "act"
    r = client.post("/play/autofold", data={"csrf": tok, "style": "loose", "back": "https://example.com/"})
    assert r.url.path == "/play"  # only our own tables are places to go back to
