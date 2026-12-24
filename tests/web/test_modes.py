"""The single-player modes: goals, helpers, progress, and playing every mode over HTTP without touching your chips."""
import html
import random
import re

import pytest
from starlette.testclient import TestClient

from einkpoker.poker import bots, engine
from einkpoker.poker.cards import fmt
from einkpoker.web import feedback, game, match, modes
from einkpoker.web import tableview as tv
from einkpoker.web.app import create_app
from einkpoker.web.security import COOKIE, hash_token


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
    return c.post(path, data={"csrf": token, **data})


def ids(g):
    return {"game": g["id"], "hand": g["hand_no"], "seq": engine.Hand.from_dict(g["hand"]).seq}


def saved(c, mode):
    store, aid = who(c)
    return store.load_game(aid, match.kind_of(mode))


def play_match(c, mode, rng):
    """Play the running match to its end with a decent bot's choices. Returns the finished match."""
    for _ in range(3000):
        g = saved(c, mode)
        if g["phase"] == "over":
            return g
        h = engine.Hand.from_dict(g["hand"])
        if g["phase"] == "result":
            assert post(c, f"/{mode}/next", **ids(g)).status_code == 200
            continue
        page = c.get(f"/{mode}").text
        for s in range(1, h.n):  # face up shows one card of each, and never the second
            assert not h.hole[s] or tv.cards_text(h.hole[s]) not in page
            assert not h.hole[s] or (f"{fmt(h.hole[s][0])} ??" in page) == g["face_up"]
        kind, to = bots.decide(h, 0, "lag", rng, g["memory"])
        post(c, f"/{mode}/act", a=f"r{to}" if kind == "raise" else kind, **ids(g))
    raise AssertionError("the match never ended")


def finish_now(c, mode, won):
    """End the running match the quick way."""
    store, aid = who(c)
    with store.transaction():
        g = store.load_game(aid, match.kind_of(mode))
        g["won"] = won
        match._end(store, aid, g)
        store.save_game(aid, match.kind_of(mode), g)
    page = c.get(f"/{mode}").text
    assert f'data-match-over="{"won" if won else "lost"}"' in page
    post(c, f"/{mode}/done", game=g["id"])
    assert saved(c, mode) is None
    return page


def state(c):
    return match.progress(*who(c))


# --- goals ---------------------------------------------------------------------------------------------------------
def table(goal, stacks, hand_no=1, count=0, helpers=()):
    g = match.new_match("mix", "t", {"styles": ["tag"] * (len(stacks) - 1), "stacks": stacks, "level": 0, "every": 5,
                                     "goal": goal}, helpers=helpers, step="fast")
    g["hand_no"], g["count"] = hand_no, count
    return g


@pytest.mark.parametrize("goal,stacks,hand_no,count,want", [
    ({"t": "win"}, [100, 100], 99, 0, None),
    ({"t": "win"}, [200, 0], 9, 0, True),
    ({"t": "chips", "n": 500, "hands": 10}, [500, 100], 10, 0, True),
    ({"t": "chips", "n": 500, "hands": 10}, [499, 100], 10, 0, False),
    ({"t": "chips", "n": 500, "hands": 10}, [499, 100], 9, 0, None),
    ({"t": "outlast", "n": 2}, [10, 900, 900], 5, 0, None),
    ({"t": "outlast", "n": 2}, [10, 900, 0], 5, 0, True),
    ({"t": "pots", "n": 2, "hands": 10}, [100, 100, 100], 10, 2, True),
    ({"t": "pots", "n": 2, "hands": 10}, [100, 100, 100], 10, 1, False),
    ({"t": "steals", "n": 5, "hands": 10}, [300, 0, 0], 3, 1, True),
])
def test_verdict(goal, stacks, hand_no, count, want):
    assert match.verdict(table(goal, stacks, hand_no, count)) is want


def test_busting_together_can_still_outlast():
    g = table({"t": "outlast", "n": 2}, [0, 0, 900])
    g["busted"] = [[0, 7, 400], [1, 7, 300]]  # you had more when that hand began, so you're second
    assert match.verdict(g) is True
    g["busted"] = [[0, 7, 200], [1, 7, 300]]
    assert match.verdict(g) is False


def test_which_hands_count():
    def hand(acts, n=3):
        h = engine.new_hand([1000] * n, 0, 10, 20, list(range(52)))
        for kind, to in acts:
            engine.act(h, h.to_act, kind, to)
        assert h.finished
        return h
    shove = hand([("raise", 1000), ("fold", None), ("fold", None)])  # took the blinds: counts for nothing
    assert not any(match.counts(t, shove) for t in ("pots", "steals", "showdowns", "made"))
    bet = hand([("raise", 60), ("call", None), ("fold", None), ("check", None), ("raise", 80), ("fold", None)])
    assert match.counts("pots", bet) and match.counts("steals", bet) and not match.counts("showdowns", bet)


# --- helpers -------------------------------------------------------------------------------------------------------
def your_turn(helpers=(), **kw):
    g = table({"t": "win"}, [1000] * 3, helpers=helpers)
    g.update(kw, button=0)
    h = engine.new_hand(g["stacks"], 0, 10, 20, list(range(52)))  # seat 0 is first to act
    return g, h


def test_swap_takes_cards_from_the_bottom_of_the_deck():
    g, h = your_turn(["swap"])
    old, deck, seq = list(h.hole[0]), list(h.deck), h.seq
    assert match.use_help(g, h, "swap") and h.hole[0] == [51, 50] and h.deck == deck and h.seq == seq + 1
    assert not match.use_help(g, h, "swap")  # once a match
    mine, theirs = engine.public_view(h, 0), engine.public_view(h, 1)
    assert mine["hole"][0] == [51, 50]
    ev = next(e for e in theirs["log"] if e["type"] == "swap")
    assert ev["cards"] is None and ev["old"] is None and theirs["hole"][0] is None
    assert f"You swap {tv.cards_text(old)} for {tv.cards_text([51, 50])}." in tv.history_lines(g, mine)
    assert engine.Hand.from_dict(h.to_dict()) == h
    engine.act(h, 0, "call")
    assert not match.can_help(g, h, "swap")
    with pytest.raises(engine.IllegalAction):
        engine.swap_hole(h, 0)


def test_the_swap_twist_works_once_a_hand():
    g, h = your_turn(swaps=True)
    g["hand_no"] = 1
    assert match.use_help(g, h, "swap") and not match.can_help(g, h, "swap") and g["used"] == []
    g["hand_no"] = 2
    assert match.can_help(g, h, "swap")


def test_peek_shows_one_card_of_one_player_for_one_hand():
    g, h = your_turn(["peek"])
    assert tv.tipped_cards(g, h) == {}
    assert match.use_help(g, h, "peek") and not match.can_help(g, h, "peek")
    assert tv.tipped_cards(g, h) == {2: fmt(h.hole[2][0])}  # the big blind has the most in
    rows = tv.table_context(g, h)["rows"]
    assert rows[2]["shown"] == f"{fmt(h.hole[2][0])} ??" and rows[1]["shown"] == ""
    g["hand_no"] += 1
    assert tv.tipped_cards(g, h) == {}


def test_face_up_tips_everyone():
    g, h = your_turn(face_up=True)
    assert tv.tipped_cards(g, h) == {s: fmt(h.hole[s][0]) for s in (1, 2)}


def test_the_stake_saves_you_once():
    def bust(g):
        h = engine.new_hand([1000, 1000], 0, 10, 20, [0, 51, 5, 50, 49, 48, 20, 25, 30, *[
            c for c in range(52) if c not in (0, 51, 5, 50, 49, 48, 20, 25, 30)]])
        engine.act(h, h.to_act, "raise", 1000)
        engine.act(h, h.to_act, "call")
        return h
    for helpers, over in ((["stake"], False), ([], True)):
        g = table({"t": "win"}, [1000, 1000], helpers=helpers)
        h = bust(g)
        if h.stacks[0]:  # seat 0 must be the loser: swap the seats' hands
            h.stacks.reverse()
        assert match.finish(g, h) is over
        assert g["stacks"][0] == (0 if over else match.STAKE) and g["won"] is (False if over else None)
    g = table({"t": "win"}, [500, 1000], helpers=["stake"])
    g["used"] = ["stake"]
    h = bust(g)
    if h.stacks[0]:
        h.stacks.reverse()
    assert match.finish(g, h) and g["won"] is False


# --- content -------------------------------------------------------------------------------------------------------
def specs():
    yield from modes.CHAPTERS
    for t in modes.TOWERS.values():
        yield from t[1]
    for _, _, spec in modes.TWISTS.values():
        yield spec
    for _, _, styles in modes.CUPS.values():
        assert len(styles) == 7
        yield from (dict(modes.CUP_MATCH, styles=[s]) for s in styles)


def test_every_match_is_well_formed():
    for s in specs():
        assert len(s["styles"]) == len(s["stacks"]) - 1 <= 5 and set(s["styles"]) <= set(bots.STYLES)
        goal = s.get("goal") or modes.WIN
        assert modes.goal_text(goal)
        assert goal["t"] != "chips" or s["stacks"][0] < goal["n"] <= sum(s["stacks"])
        assert goal["t"] != "outlast" or goal["n"] < len(s["stacks"])
        if "names" in s:
            assert len(s["names"]) == len(s["styles"]) and max(map(len, s["names"])) <= 8


# --- the modes over HTTP -------------------------------------------------------------------------------------------
def test_a_match_in_every_mode_leaves_your_chips_alone(client):
    store, aid = who(client)
    before = [tuple(r) for r in store.ledger(aid)]
    rng = random.Random(4)
    post(client, "/cup/start", pick="paper")
    post(client, "/tower/start", pick="light")
    p = state(client)
    for mode, go in (("adventure", "1"), ("cup", match.step_of("cup", p)), ("tower", match.step_of("tower", p)),
                     ("mix", "open")):
        assert 'data-hand="' in post(client, f"/{mode}/start", go=go).text
        g = play_match(client, mode, rng)
        page = client.get(f"/{mode}").text
        assert "data-match-over" in page and page.count("pri wide") == 1
        assert g["after"] or g["won"]
        assert client.get(f"/{mode}/last").status_code == 200
    assert [tuple(r) for r in store.ledger(aid)] == before
    assert store.career(aid)["xp"] > 0


def test_stale_and_illegal_forms_change_nothing(client):
    post(client, "/adventure/start", go="1")
    g = saved(client, "adventure")
    old = ids(g)
    post(client, "/adventure/act", a="r1", **old)
    post(client, "/adventure/help", h="peek", **old)  # no helper yet
    post(client, "/adventure/next", **old)
    post(client, "/adventure/start", go="1")
    post(client, "/adventure/done", game=g["id"])
    post(client, "/adventure/act", a="fold", **{**old, "seq": old["seq"] + 1})
    post(client, "/adventure/act", a="fold", **{**old, "game": "other"})
    assert saved(client, "adventure") == g
    post(client, "/adventure/act", a="fold", **old)
    now = saved(client, "adventure")
    assert now != g
    post(client, "/adventure/act", a="fold", **old)
    assert saved(client, "adventure") == now


def test_you_cant_skip_ahead(client):
    for mode, go in (("adventure", "2"), ("adventure", "99"), ("adventure", "x"), ("cup", "paper0"),
                     ("tower", "light0.3"), ("mix", "nope")):
        post(client, f"/{mode}/start", go=go)
        assert saved(client, mode) is None
    post(client, "/cup/start", pick="silver")
    assert state(client)["cup"]["run"] is None
    assert "Chapter" not in client.get("/adventure?c=5").text


def test_the_whole_story(client):
    assert "Board the train" in client.get("/adventure").text
    for n, c in enumerate(modes.CHAPTERS, 1):
        assert c["place"] in client.get(f"/adventure?c={n}").text
        post(client, "/adventure/start", go=str(n))
        page = finish_now(client, "adventure", True)
        assert c["won"] in html.unescape(page)
        assert ("New helper" in page) == ("helper" in c)
    a = state(client)["adventure"]
    assert a["at"] == 9 and set(a["won"].values()) == {"clean"}
    assert match.helpers_for(state(client)) == ["peek", "swap", "stake"]
    assert client.get("/adventure").url.path == "/adventure/map"
    assert "in your pocket" in client.get("/adventure/map").text
    post(client, "/adventure/start", go="3")  # any chapter again, at no risk
    assert "costs you nothing" in finish_now(client, "adventure", False)
    assert "Chapters won</th><td>8 of 8" in client.get("/profile?p=5").text


def test_lamps_and_waystations(client):
    for n in range(1, 4):
        post(client, "/adventure/start", go=str(n))
        finish_now(client, "adventure", True)
    post(client, "/adventure/start", go="4")
    finish_now(client, "adventure", True)
    for left in (2, 1):
        post(client, "/adventure/start", go="5")
        assert f"A lamp goes out. {left} left." in finish_now(client, "adventure", False)
    post(client, "/adventure/start", go="5")
    assert "walk back to Signal Box Nine" in finish_now(client, "adventure", False)
    a = state(client)["adventure"]
    assert a["at"] == 4 and a["lamps"] == 3


def test_a_cup_from_the_draw_to_the_trophy(client):
    post(client, "/cup/start", pick="paper")
    for left in (4, 2, 1):
        run = state(client)["cup"]["run"]
        assert len(run["rounds"][-1]) == left and run["rounds"][-1][0][0] == 0
        assert match.cup_opponent(run)[0] in client.get("/cup").text
        post(client, "/cup/start", go=match.step_of("cup", state(client)))
        assert saved(client, "cup")["names"][1] == match.cup_opponent(run)[0]
        page = finish_now(client, "cup", True)
    assert "The Paper Cup is yours." in page and "The Ink Cup is open." in page
    assert state(client)["cup"] == {"won": {"paper": 1}, "run": None}
    post(client, "/cup/start", pick="ink")
    post(client, "/cup/start", go=match.step_of("cup", state(client)))
    assert "out of the Ink Cup in the quarterfinal" in finish_now(client, "cup", False)
    assert state(client)["cup"]["run"] is None


def test_a_tower_climb(client):
    post(client, "/tower/start", pick="light")
    for won in (True, False, True, True, False, True, True):
        post(client, "/tower/start", go=match.step_of("tower", state(client)))
        page = finish_now(client, "tower", won)
    assert "top of the Lighthouse" in page and "Clock Tower is open" in page
    post(client, "/tower/start", pick="clock")
    for _ in range(3):
        post(client, "/tower/start", go=match.step_of("tower", state(client)))
        page = finish_now(client, "tower", False)
    assert "No lives left. You got to floor 1 of 5." in page and state(client)["tower"]["run"] is None


def test_giving_up_asks_first_and_costs_the_match(client):
    post(client, "/adventure/start", go="1")
    g = saved(client, "adventure")
    assert "Keep playing" in client.get("/adventure/quit").text and saved(client, "adventure") == g
    post(client, "/adventure/quit", what="other")
    assert saved(client, "adventure") == g
    assert "A lamp goes out" in post(client, "/adventure/quit", what=g["id"]).text
    assert client.get("/adventure/last").status_code == 200
    post(client, "/adventure/done", game=g["id"])
    assert client.get("/adventure/quit").url.path == "/adventure"
    post(client, "/tower/start", pick="light")
    post(client, "/tower/quit", what=match.step_of("tower", state(client)))
    assert state(client)["tower"]["run"] is None


def test_an_older_saved_match_still_loads(client):
    post(client, "/mix/start", go="fast")
    store, aid = who(client)
    g = saved(client, "mix")
    g["v"] = game.VERSION - 1
    del g["hud"]
    store.save_game(aid, "match_mix", g)
    assert client.get("/mix").status_code == 200 and saved(client, "mix")["hud"] == {}


def test_the_menu_and_the_ways_in(client):
    r = client.get("/modes")  # an old bookmark
    assert r.url.path == "/" and all(f'href="/{m}"' in r.text for m in ("deck", "cup", "tower", "mix"))
    assert 'href="/adventure"' in client.get("/deck").text  # The Silver Button is listed with the Short Deck
    post(client, "/mix/start", go="wild")
    assert "Resume" in client.get("/").text
    back = client.get("/play/autofold?back=/mix").text
    assert 'class="btn pri" href="/mix"' in back
    store, aid = who(client)
    assert [s["kind"] for s in feedback.snapshot(store, aid)] == ["match_mix"]
