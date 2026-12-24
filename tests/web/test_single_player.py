"""The single-player pivot (rob, 2026-12-22): everyone's cards when a hand ends (and never before), HUD stats from
public actions, and a landing page that carries on where you were."""
import re

import cash_states
import pytest
import states
from starlette.testclient import TestClient

from einkpoker.poker import engine
from einkpoker.poker.cards import fmt
from einkpoker.web import cash, deck, game, hud, match, modes
from einkpoker.web import tableview as tv
from einkpoker.web.app import create_app
from einkpoker.web.security import COOKIE, hash_token

KINDS = {"f": "fold", "c": "call", "k": "check", "r": "raise"}


def play(acts, button=0, n=6):
    h = engine.new_hand([2000] * n, button, 10, 20, list(range(52)))
    toks = acts.split()
    while toks:
        k = KINDS[toks.pop(0)]
        engine.act(h, h.to_act, k, int(toks.pop(0)) if k == "raise" else None)
    return h


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(str(tmp_path)), base_url="http://testserver") as c:
        yield c


def install(c, build, mod=states):
    c.get("/")
    store = c.app.state.store
    aid = store.token_account(hash_token(c.cookies[COOKIE]))[0]
    mod.install(store, aid, build())
    return store, aid


def holes(h):
    return {s: " ".join(fmt(c) for c in h.hole[s]) for s in range(1, h.n)}


# --- everyone's cards ----------------------------------------------------------------------------------------------
def test_every_hand_is_shown_when_it_ends_and_none_before():
    live = play("r 50 f f c f c")
    assert not live.finished
    view = tv.table_view(live)
    assert view["hole"][0] and view["hole"][1:] == [None] * 5
    done = play("r 50 f f c f c r 40 f f")  # the small blind folded, the big blind bet the flop, everyone gave up
    assert done.finished and not any(e["type"] == "show" for e in done.log)
    assert tv.table_view(done)["hole"] == [list(c) for c in done.hole]


def test_the_result_page_and_the_history_show_folded_hands(client):
    store, aid = install(client, states.river_fold)
    h = engine.Hand.from_dict(store.load_game(aid, game.KIND)["hand"])
    page = client.get("/play").text
    for cards in holes(h).values():
        assert f'<span class="mono">{cards}</span>' in page
    text = "".join(client.get(f"/play/last?p={p}").text for p in (1, 2, 3))
    for cards in holes(h).values():
        assert f"had {cards}" in text
    assert "folded before the flop." in text


def test_a_running_hand_shows_no_bot_cards(client):
    store, aid = install(client, cash_states.four_raises, cash_states)
    h = engine.Hand.from_dict(store.load_game(aid, cash.KIND)["hand"])
    for path in ("/cash", "/cash?more=1", "/cash/stats", "/cash/last", "/"):
        page = client.get(path).text
        assert not any(cards in page for cards in holes(h).values()), path


# --- stats ---------------------------------------------------------------------------------------------------------
def test_stats_count_public_actions():
    # UTG (3) opens, the button (0) re-raises, UTG calls, then calls a flop bet and gives up on the turn
    h = play("r 50 f f r 150 f f c k r 200 c k r 400 f")
    assert h.finished
    st = {}
    hud.observe(st, h)
    assert st["3"] == {"hands": 1, "vpip": 1, "pfr": 1, "tb_can": 0, "tb": 0, "aggr": 0, "calls": 1}
    assert st["0"] == {"hands": 1, "vpip": 1, "pfr": 1, "tb_can": 1, "tb": 1, "aggr": 2, "calls": 0}
    assert st["4"]["tb_can"] == 1 and st["4"]["vpip"] == 0  # folded to the open
    assert st["1"]["tb_can"] == 0  # faced a re-raise, not an open
    assert hud.short(st, 3) == ("100/100", 1) and hud.short({}, 3) == ("", 0)


def test_blinds_and_a_free_look_are_not_vpip():
    h = play("f f f f c k k k k k k k")
    assert h.finished
    st = {}
    hud.observe(st, h)
    assert st["1"]["vpip"] == 1  # the small blind completed: by choice
    assert st["2"]["vpip"] == 0 and st["2"]["hands"] == 1  # the big blind only checked
    assert hud.short(st, 1) == ("100/0", 1)


def test_stats_survive_saving_and_restart_with_a_new_player(client):
    store, aid = install(client, cash_states.showdown, cash_states)
    g = store.load_game(aid, cash.KIND)
    assert '<span class="hu">100/100' in client.get("/cash").text
    assert "Stats at this table" in client.get("/cash/stats").text
    cash._replace_bot(g, 2, cash._sysrand())
    assert "2" not in g["hud"] and "3" in g["hud"]


def test_an_older_table_gets_stats():
    g = cash_states.short_your_turn()
    del g["hud"]
    g["v"] = 1
    assert cash.migrate(g)["hud"] == {} and game.migrate({})["hud"] == {}


def test_stats_without_a_table_go_back(client):
    client.get("/")
    assert client.get("/cash/stats").url.path == "/cash" and client.get("/play/stats").url.path == "/play"


# --- the landing page ----------------------------------------------------------------------------------------------
def tiles(html):
    """{href: (title, line)} of the menu."""
    found = re.findall(r'<a class="tile[^"]*" href="([^"]+)"[^>]*>.*?<b>([^<]+)</b>'
                       r'<span class="tl[^"]*">(.*?)</span></a>', html, re.S)
    return {href: (title, re.sub("<[^>]+>", "", line)) for href, title, line in found}


def test_home_has_every_way_to_play(client):
    t = client.get("/").text
    assert "Single-player" in t and "All other players are bots" in t
    assert tiles(t) == {"/deck": ("Adventure", "0 of 3 finished"), "/cup": ("Cup", "0 of 3 won"),
                        "/tower": ("Tower", "0 of 3 won"), "/mix": ("Mix it up", "0 of 6 won"),
                        "/cash": ("Cash night", "0 of 5 beaten"), "/play": ("Sit and go", "No wins yet")}
    assert re.findall(r'class="tile pri" href="([^"]+)"', t) == ["/play"]  # the main button is always the sit-and-go


def test_home_offers_to_resume_what_is_running(client):
    install(client, cash_states.short_your_turn, cash_states)
    install(client, states.four_raises_turn)
    t = client.get("/").text
    assert "Single-player" not in t and "0 of 27 challenges beaten" in t and t.count("data-running") == 2
    assert tiles(t)["/cash"][1] == tiles(t)["/play"][1] == "Resume"
    assert tiles(t)["/cup"][1] == "0 of 3 won"


def test_home_says_when_everything_is_beaten(client):
    client.get("/")
    store = client.app.state.store
    aid = store.token_account(hash_token(client.cookies[COOKIE]))[0]
    p = match.progress(store, aid)
    p["adventure"].update(at=9, won={str(i): "won" for i in range(1, 9)})
    for m, keys in (("cup", modes.CUPS), ("tower", modes.TOWERS), ("mix", modes.TWISTS)):
        p[m]["won"] = dict.fromkeys(keys, 1)
    store.save_game(aid, match.PROGRESS_KIND, p)
    store.save_game(aid, deck.PROGRESS_KIND, {w: {"won": 1} for w in deck.GAMES})
    store.save_game(aid, cash.STATS_KIND, {"won": {str(bb): 1 for _, bb in cash.STAKES[:-1]}})
    assert "26 of 27 challenges beaten" in client.get("/").text
    store.save_game(aid, cash.STATS_KIND, {"won": {str(bb): 1 for _, bb in cash.STAKES}})
    t = client.get("/").text
    assert "all 27 challenges" in t and tiles(t)["/deck"][1] == "3 of 3 finished"
