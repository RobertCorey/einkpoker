"""HTTP tests of the cash tables (einkpoker.web.cash): the lobby, sitting and leaving, the ledger, bots coming and
going, top-ups, stale forms and the session line."""
import random
import re

import pytest
from starlette.testclient import TestClient

from einkpoker.poker import bots, engine
from einkpoker.poker.cards import fmt
from einkpoker.web import betsizes, cash
from einkpoker.web.app import create_app
from einkpoker.web.security import COOKIE, hash_token

HERO = 0


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(str(tmp_path)), base_url="http://testserver") as c:
        yield c


def store_of(c):
    return c.app.state.store


def aid(c):
    return store_of(c).token_account(hash_token(c.cookies[COOKIE]))[0]


def csrf(c):
    return re.search(r'name="csrf" value="([0-9a-f]+)"', c.get("/cash/options").text).group(1)


def saved(c):
    return store_of(c).load_game(aid(c), cash.KIND)


def install(c, g):
    store_of(c).save_game(aid(c), cash.KIND, g)


def bankroll(c):
    return store_of(c).bankroll(aid(c))


def sit(c, bb=4, seats=6):
    c.get("/cash")
    return c.post("/cash/sit", data={"csrf": csrf(c), "seats": str(seats), "bb": str(bb)})


def pri_count(html):
    return len(re.findall(r'class="[^"]*\bpri\b', html))


def forms(html):
    """Every POST form on the page: {action or id: (action, hidden fields)}; and the submit buttons as
    [(form action, name, value, classes)]."""
    out, buttons = {}, []
    for attrs, body in re.findall(r'<form ([^>]*)>(.*?)</form>', html, re.S):
        action = re.search(r'action="([^"]+)"', attrs).group(1)
        fid = re.search(r'id="(\w+)"', attrs)
        hidden = dict(re.findall(r'<input type="hidden" name="(\w+)" value="([^"]*)">', body))
        out[fid.group(1) if fid else action] = (action, hidden)
        own = r'<button class="([^"]*)" type="submit"(?! form=)(?: name="(\w+)" value="(\w+)")?'
        for cls, name, value in re.findall(own, body):
            buttons.append((action, name, value, cls))
    for cls, fid in re.findall(r'<button class="([^"]*)" type="submit" form="(\w+)"', html):
        buttons.append((out[fid][0], "", "", cls))
    return out, buttons


def tap(c, html, pick=None):
    """Press a button: the .pri unless `pick(buttons)` chooses one. Never the header's Leave."""
    fs, buttons = forms(html)
    buttons = [b for b in buttons if "lnk" not in b[3]]
    b = pick(buttons) if pick else next(b for b in buttons if "pri" in b[3].split())
    action, name, value, _ = b
    hidden = next(h for a, h in fs.values() if a == action)
    data = dict(hidden)
    if name:
        data[name] = value
    return c.post(action, data=data)


def leave(c, html=None):
    html = html or c.get("/cash").text
    fs, _ = forms(html)
    return c.post("/cash/leave", data=fs["/cash/leave"][1])


def attr(html, name):
    m = re.search(rf'{name}="(-?\d+)"', html)
    return int(m.group(1)) if m else None


def granted(c):
    rows = store_of(c).ledger(aid(c), limit=100000)
    return sum(r["delta"] for r in rows if r["reason"] in ("start", "bonus", "refill"))


def assert_balanced(c):
    """Bankroll + chips at the table == everything granted + this table's result."""
    g = saved(c)
    assert bankroll(c) + g["stacks"][HERO] == granted(c) + g["net"]
    assert g["house_net"] == -g["net"], "every chip you win is the house's and vice versa"
    rows = store_of(c).ledger(aid(c), limit=10000)
    brought = -sum(r["delta"] for r in rows if r["reason"] == "cash_buyin" and r["ref"] == g["id"])
    assert brought == g["buyin"]


# --- the lobby -----------------------------------------------------------------------------------------------------
def test_lobby_stakes_are_buttons_and_locked_stakes_say_what_they_need(client):
    t = client.get("/cash").text
    assert "<select" not in t and pri_count(t) == 1
    assert re.search(r'class="btn pri wide two" type="submit" name="bb" value="2">Sit at 1/2', t)  # never sat
    assert re.search(r'class="btn rz" type="submit" name="bb" value="4">2/4<br><span class="amt">400<', t)
    for need in ("5/10 needs 5,000", "10/20 needs 10,000", "25/50 needs 25,000"):
        assert need in t
    assert 'value="10"' not in t
    assert 'name="seats" value="6"' in t and 'href="/cash?seats=2"' in t
    assert 'name="seats" value="2"' in client.get("/cash?seats=2").text


def test_default_stake_is_the_lowest_until_you_have_sat_then_the_highest_affordable_capped_at_5_10():
    assert cash.default_stake(999) is None
    assert cash.default_stake(1000) == (1, 2) and cash.default_stake(2500) == (1, 2)  # never sat: 1/2
    assert cash.default_stake(1_000_000) == (1, 2)
    assert cash.default_stake(999, max_bb_played=2) is None
    assert cash.default_stake(2500, max_bb_played=2) == (2, 4)  # sat once: today's rule
    assert cash.default_stake(5000, max_bb_played=2) == (5, 10)
    assert cash.default_stake(1_000_000, max_bb_played=4) == (5, 10)
    assert cash.default_stake(1_000_000, max_bb_played=20) == (10, 20)
    assert cash.default_stake(1_000_000, max_bb_played=50) == (25, 50)
    assert cash.default_stake(12_000, max_bb_played=50) == (10, 20)


def test_a_rich_player_sees_every_stake_and_once_seated_higher_defaults_there(client):
    client.get("/")
    store_of(client).add_chips(aid(client), 100_000, "bonus")
    t = client.get("/cash").text
    assert "Sit at 1/2" in t and 'value="50">25/50' in t and "needs" not in t and "<select" not in t  # never sat
    sit(client, bb=20)
    leave(client)
    assert "Sit at 10/20" in client.get("/cash").text


def test_too_poor_to_sit(client):
    client.get("/")
    store_of(client).add_chips(aid(client), -1600, "sng_buyin")
    t = client.get("/cash").text
    assert "You need 1,000 chips to sit at 1/2" in t and pri_count(t) == 1 and "/cash/sit" not in t
    sit(client, bb=2)
    assert saved(client) is None and bankroll(client) == 900


# --- sitting and leaving -------------------------------------------------------------------------------------------
def test_sitting_debits_one_buyin_and_shows_the_table(client):
    sit(client)
    sit(client)  # a double tap sits nobody twice
    rows = store_of(client).ledger(aid(client))
    g = saved(client)
    assert [(r["delta"], r["reason"], r["ref"]) for r in rows] == [(-400, "cash_buyin", g["id"]),
                                                                   (2500, "start", None)]
    assert g["n"] == 6 and g["stacks"] == [400] * 6 or g["hand_no"] > 1
    assert all(n in bots.BOT_NAMES for n in g["names"][1:]) and len(set(g["names"][1:])) == 5
    assert len(set(g["styles"][1:])) == 5 and set(g["styles"][1:]) <= set(bots.STYLES)
    t = client.get("/cash").text
    h = engine.Hand.from_dict(g["hand"])
    assert f'data-hand="{g["hand_no"]}" data-seq="{h.seq}"' in t
    assert attr(t, "data-buyin") == 400 and attr(t, "data-stack") == h.stacks[HERO]
    assert pri_count(t) == 1 and 'class="lnk leave"' in t
    assert t.count('<td class="nm">') == 6 and "Bot · " not in t and sum(n in t for n in g["names"][1:]) == 5
    assert "/cash/sit" not in t  # seated: /cash is the table, not the lobby


def test_heads_up(client):
    sit(client, seats=2)
    g = saved(client)
    assert g["n"] == 2 and client.get("/cash").text.count('<td class="nm">') == 2


def test_leaving_mid_hand_folds_first_and_credits_chips_behind(client):
    sit(client)
    t = client.get("/cash").text
    g = saved(client)
    h = engine.Hand.from_dict(g["hand"])
    assert not h.finished and h.to_act == HERO
    behind = h.stacks[HERO]
    before = bankroll(client)
    r = leave(client, t)
    assert r.url.path == "/cash/over" and "got up early" in r.text and saved(client) is None
    assert bankroll(client) == before + behind  # the chips already in the pot are lost with the fold
    rows = store_of(client).ledger(aid(client))
    assert (rows[0]["delta"], rows[0]["reason"], rows[0]["ref"]) == (behind, "cash_out", g["id"])
    t = client.get("/cash").text
    assert "Last night, 2/4: 1 hand" in t and f"You left with {behind:,}" in t
    assert "Sit at 2/4" in t


def test_leave_from_another_table_leaves_nothing(client):
    sit(client)
    g = saved(client)
    fs, _ = forms(client.get("/cash").text)
    client.post("/cash/leave", data=dict(fs["/cash/leave"][1], game="feedfacefeedface"))
    assert saved(client) == g


# --- the night -----------------------------------------------------------------------------------------------------
def last_hand(c, net=40):
    """Sit, then make it the night's last hand, already finished, with you `net` ahead."""
    sit(c)
    g = saved(c)
    h = engine.Hand.from_dict(g["hand"])
    cash.finish_for_leaving(g, h, random.Random(0))
    g["hand"], g["phase"], g["hand_no"], g["net"] = h.to_dict(), "result", g["until"], net
    install(c, g)
    return g


def test_a_night_plays_out_and_ends(client):
    """Tap the main button all night: it ends on the night's last hand, and the chips come back."""
    client.get("/")
    store_of(client).add_chips(aid(client), 20_000, "bonus")
    sit(client)
    r = client.get("/cash")
    for _ in range(2000):
        if "data-night-over" in r.text:
            break
        g = saved(client)
        assert g["hand_no"] <= cash.NIGHT_HANDS
        assert (">Cash out<" in r.text) == (g["hand_no"] == cash.NIGHT_HANDS and g["phase"] == "result")
        r = tap(client, r.text)
    assert r.url.path == "/cash/over" and 'data-night-over="whole"' in r.text and saved(client) is None
    last = store_of(client).load_game(aid(client), cash.STATS_KIND)["last"]
    assert last["hands"] == cash.NIGHT_HANDS and last["beat"] == (last["net"] > 0)
    assert bankroll(client) == granted(client) + last["net"]


def test_no_hand_is_dealt_after_the_last(client):
    g = last_hand(client)
    fs, buttons = forms(client.get("/cash").text)
    assert [b[0] for b in buttons if "pri" in b[3].split()] == ["/cash/leave"]
    for path in ("/cash/next", "/cash/topup"):
        client.post(path, data=fs["/cash/leave"][1])
        assert saved(client) == g


def test_busting_on_the_last_hand_ends_the_night_without_a_rebuy(client):
    sit(client)
    g = saved(client)
    h = engine.new_hand([400] * 6, 3, 2, 4, list(range(52)))
    g["until"], g["stacks"], g["hand_no"] = 7, [400] * 6, 7
    for _ in range(6):
        engine.act(h, h.to_act, "raise", 400) if h.to_act == HERO else engine.act(h, h.to_act, "call")
    assert h.finished
    h.stacks[1] += h.stacks[HERO]
    h.stacks[HERO] = 0
    cash.advance(g, h, random.Random(0), "off", cash.Wallet(store_of(client), aid(client), False))
    assert g["phase"] == "result" and g["stacks"][HERO] == 0


def test_a_whole_night_ahead_beats_the_room_once(client):
    last_hand(client)
    t = tap(client, client.get("/cash").text).text
    assert "You finished 40 ahead" in t and "beaten the 2/4 room. That\'s 1 of 5" in t.replace("&#39;", "'")
    assert "1 of 5 beaten" in client.get("/").text and "1 of 5 so far (2/4)" in client.get("/cash").text
    assert "Cash rooms beaten" in client.get("/profile?p=5").text
    last_hand(client)
    assert "2/4 room again" in tap(client, client.get("/cash").text).text
    assert "1 of 5 beaten" in client.get("/").text


def test_a_losing_night_beats_nothing(client):
    last_hand(client, net=-40)
    assert "You finished 40 down" in tap(client, client.get("/cash").text).text
    assert "0 of 5 beaten" in client.get("/").text


def test_a_table_from_before_nights_keeps_its_chips_and_gets_a_whole_night(client):
    sit(client)
    g = saved(client)
    del g["until"]
    g["v"], g["hand_no"] = 2, 312
    install(client, g)
    before = bankroll(client)
    assert "60 to go" in client.get("/cash").text
    m = saved(client)
    assert m["until"] == 372 and m["stacks"] == g["stacks"] and m["hand"] == g["hand"] and bankroll(client) == before


def test_the_night_over_page_needs_a_night(client):
    assert client.get("/cash/over").url.path == "/cash"
    store_of(client).save_game(aid(client), cash.STATS_KIND, {"last": {"stake": "2/4", "line": "x", "out": 1}})
    assert client.get("/cash/over").url.path == "/cash"  # left before there were nights


# --- the ledger over many hands --------------------------------------------------------------------------------------
def random_pick(rng):
    def pick(buttons):
        buttons = [b for b in buttons if b[0] != "/cash/leave"]
        acts = [b for b in buttons if b[0] == "/cash/act"]
        if acts and rng.random() < 0.5:  # mostly passive, so a session lasts; sometimes any button
            return next(b for b in acts if "pri" in b[3].split())
        return rng.choice(buttons)
    return pick


@pytest.mark.parametrize("seed,seats", [(0, 6), (1, 2)])
def test_ledger_balances_over_many_hands(client, monkeypatch, seed, seats):
    """Random taps (raises, top-ups, rebuys included) for 200+ hands: after every tap the bankroll plus your chips at
    the table is what you were given plus what you've won, and leaving settles it exactly."""
    monkeypatch.setattr(cash, "NIGHT_HANDS", 10_000)  # one long night
    client.get("/")
    store_of(client).add_chips(aid(client), 20_000, "bonus")  # random taps shove a lot: room for rebuys
    sit(client, bb=2, seats=seats)
    rng = random.Random(seed)
    names, seqs = set(), []
    pick = random_pick(rng)
    r = client.get("/cash")
    while saved(client)["hands"] < 200:
        g = saved(client)
        assert_balanced(client)
        h = engine.Hand.from_dict(g["hand"])
        assert attr(r.text, "data-stack") == h.stacks[HERO] and attr(r.text, "data-buyin") == g["buyin"]
        assert pri_count(r.text) == 1 and 'class="lnk leave"' in r.text
        for s in range(1, g["n"]):
            if h.hole[s]:  # nobody's cards while the hand runs, everybody's once it's over
                a, b = fmt(h.hole[s][0]), fmt(h.hole[s][1])
                assert (f"{a} {b}" in r.text) == h.finished, "bots' cards show exactly when the hand is over"
        if g["phase"] == "act":
            _, buttons = forms(r.text)
            assert ("/cash/act", "a", "fold") in [b[:3] for b in buttons], "Fold is offered on every turn"
        names.update(g["names"][1:])
        key = (g["hand_no"], h.seq, g["phase"], g["topup"])
        assert key not in seqs, "a tap did nothing"
        seqs.append(key)
        r = tap(client, r.text, pick)
        assert r.status_code == 200
    assert_balanced(client)
    g = saved(client)
    if seats == 6:  # heads-up, one bot that's winning may well sit all session
        assert len(names) > g["n"] - 1, "no bot ever left the table"
    assert f"{g['hands']} hands" in r.text and "to go" in r.text
    end = g["stacks"][HERO]
    h = engine.Hand.from_dict(g["hand"])
    if not h.finished:
        end = h.stacks[HERO]  # leaving folds; what's in the pot stays there
    net_before_leaving = bankroll(client) + end - granted(client)
    leave(client)
    assert bankroll(client) == granted(client) + net_before_leaving
    assert store_of(client).net_won(aid(client)) == bankroll(client) - granted(client)


# --- bots ----------------------------------------------------------------------------------------------------------
def test_bots_leave_when_busted_short_or_done_and_new_ones_sit():
    g = cash.new_table(6, 2, 4)
    g["hand_no"] = 10
    g["stacks"] = [400, 0, 159, 160, 1000, 400]
    g["leave_after"] = [None, None, None, None, None, 12]
    g["bot_hands"] = [0, 5, 5, 5, 5, 12]
    g["memory"] = {str(s): {"hands": 9} for s in range(6)}
    old_names, old_styles = list(g["names"]), list(g["styles"])
    changed = cash.bots_come_and_go(g, random.Random(1))
    assert changed == [1, 2, 5]  # busted, below 40bb (160), and done after 12 hands; 250bb is still fine
    for s in changed:
        assert g["names"][s] not in old_names and g["names"][s] in bots.BOT_NAMES
        assert g["styles"][s] != old_styles[s] and g["styles"][s] in bots.STYLES
        assert g["stacks"][s] == 400 and g["bot_hands"][s] == 0 and str(s) not in g["memory"]
    assert len(set(g["names"][1:])) == 5
    for s in (0, 3, 4):
        assert g["names"][s] == old_names[s] and g["memory"][str(s)] == {"hands": 9}
    assert g["stacks"][3] == 160 and g["stacks"][4] == 1000
    g["stacks"][4] = 1004  # above 250bb: off home with the winnings
    assert cash.bots_come_and_go(g, random.Random(2)) == [4] and g["stacks"][4] == 400


def test_some_bots_stay_and_some_leave_after_a_while():
    r = random.Random(3)
    picks = [cash._leave_after(r) for _ in range(500)]
    stay = [p for p in picks if p is None]
    assert 0.2 < len(stay) / 500 < 0.6
    assert all(cash.BOT_STAYS[0] <= p <= cash.BOT_STAYS[1] for p in picks if p is not None)


def test_last_hand_shows_the_bots_as_they_were(client):
    sit(client)
    g = saved(client)
    h = engine.Hand.from_dict(g["hand"])
    engine.act(h, HERO, "fold")
    from einkpoker.poker import sim
    sim.bot_turns(h, cash.style_map(g, h), random.Random(0), g["memory"])
    cash.book(g, h)
    was = list(g["names"])
    g["names"][1] = "Somebody New"
    g["hand"] = h.to_dict()
    g["phase"] = "result"
    install(client, g)
    text = client.get("/cash/last").text
    assert "Somebody New" not in text and (was[1] in text or "Blinds 2/4" in text)
    assert 'href="/cash"' in text


# --- top-ups -------------------------------------------------------------------------------------------------------
def _short(client, chips_behind):
    """Seat yourself, then make your stack short at the start of a fresh hand where you act first (under the gun,
    no blind posted)."""
    sit(client)
    g = saved(client)
    delta = g["stacks"][HERO] - chips_behind
    g["stacks"][HERO] = chips_behind
    g["net"] -= delta
    g["house_net"] += delta
    g["button"] = 3
    h = engine.new_hand(g["stacks"], g["button"], 2, 4, list(range(52)))
    assert h.to_act == HERO
    g["hand"], g["phase"] = h.to_dict(), "act"
    install(client, g)
    return g


def test_top_up_below_50bb_happens_before_the_next_hand(client):
    g = _short(client, 150)
    t = client.get("/cash").text
    assert 'class="lnk" type="submit" form="tu">Top up</button>' in t
    fs, _ = forms(t)
    before = bankroll(client)
    client.post("/cash/topup", data=fs["tu"][1])
    g = saved(client)
    assert g["topup"] and bankroll(client) == before  # nothing moves mid-hand
    t = client.get("/cash").text
    assert "top-up next hand" in t and 'form="tu"' not in t
    while saved(client)["topup"]:
        t = tap(client, t, lambda b: next(x for x in b if x[2] == "fold") if any(x[2] == "fold" for x in b)
                else next(x for x in b if "pri" in x[3].split())).text
    g = saved(client)
    assert g["buyin"] > 400 and bankroll(client) < before
    assert_balanced(client)


def test_no_top_up_at_50bb_or_more(client):
    _short(client, 200)
    t = client.get("/cash").text
    assert 'form="tu"' not in t
    fs, _ = forms(t)
    g = saved(client)
    client.post("/cash/topup", data=dict(fs["/cash/act"][1]))
    assert saved(client) == g


def _busted(client):
    sit(client)
    g = saved(client)
    h = engine.Hand.from_dict(g["hand"])
    lost = g["stacks"][HERO]
    g["stacks"][HERO] = 0
    g["stacks"][1] += lost
    g["net"] -= lost
    g["house_net"] += lost
    g["phase"] = "busted"
    h.stacks[HERO], h.finished = 0, True
    g["hand"] = h.to_dict()
    install(client, g)


def test_busted_offers_a_rebuy_that_deals_on(client):
    _busted(client)
    t = client.get("/cash").text
    assert re.search(r'class="btn pri wide" type="submit" form="tu">Rebuy 400<', t) and pri_count(t) == 1
    before = bankroll(client)
    tap(client, t)
    g = saved(client)
    assert bankroll(client) == before - 400 and g["buyin"] == 800 and g["phase"] in ("act", "result")
    assert_balanced(client)


def test_busted_and_broke_claims_a_refill_then_rebuys(client):
    _busted(client)
    store_of(client).add_chips(aid(client), -bankroll(client), "sng_buyin")
    t = client.get("/cash").text
    assert "Rebuy" not in t and re.search(r'class="btn pri wide two" type="submit" form="rf">Claim refill', t)
    assert pri_count(t) == 1 and 'form="lv">Leave table' in t
    tap(client, t)
    assert bankroll(client) == 2500
    t = client.get("/cash").text
    assert re.search(r'form="tu">Rebuy 400<', t) and "Claim refill" not in t


def test_busted_with_no_bankroll_and_refill_used_can_only_leave(client):
    from einkpoker.web import career
    _busted(client)
    s = store_of(client)
    s.add_chips(aid(client), -bankroll(client), "sng_buyin")
    s.update_career(aid(client), refill_day=career.utc_day(s.now()))
    t = client.get("/cash").text
    assert "Rebuy" not in t and re.search(r'class="btn pri wide leave" type="submit" form="lv">Leave table', t)
    tap(client, t)
    assert saved(client) is None and bankroll(client) == 0
    assert "You need 1,000 chips" in client.get("/cash").text


def test_auto_top_up(client):
    client.get("/cash/options")
    client.post("/cash/options", data={"csrf": csrf(client), "topup": "1"})
    assert 'name="topup" value="1" checked' in client.get("/cash/options").text
    no = _short(client, 120)["hand_no"]
    t = client.get("/cash").text
    assert 'form="tu"' not in t  # nothing to press: it happens by itself
    while saved(client)["hand_no"] == no:
        t = tap(client, t, lambda b: next((x for x in b if x[2] == "fold"), b[-1])).text
    g = saved(client)
    assert g["buyin"] > 400
    assert_balanced(client)


# --- stale forms ---------------------------------------------------------------------------------------------------
def test_stale_and_replayed_forms_do_nothing(client):
    sit(client)
    t = client.get("/cash").text
    fs, _ = forms(t)
    old = fs["/cash/act"][1]
    tap(client, t)
    g = saved(client)
    for data in [dict(old, a="call"), dict(old, a="fold"), dict(old, hand="999", a="call"), dict(old, seq="x"),
                 {k: v for k, v in old.items() if k != "game"}]:
        for path in ("/cash/act", "/cash/next", "/cash/topup"):
            client.post(path, data=data)
            assert saved(client) == g


def test_a_form_from_an_earlier_table_does_nothing_at_the_next(client):
    """Hand and action numbers restart at every table; the table id in the form tells them apart."""
    sit(client)
    t = client.get("/cash").text
    fs, _ = forms(t)
    old = fs["/cash/act"][1]
    g = saved(client)
    g["id"] = "0123456789abcdef"  # the next table, at the same hand and action numbers
    install(client, g)
    for a in ("fold", "call", "check"):
        client.post("/cash/act", data=dict(old, a=a))
        assert saved(client) == g
    client.post("/cash/leave", data=dict(old))
    assert saved(client) == g
    tap(client, client.get("/cash").text)
    assert saved(client) != g


def test_illegal_actions_do_nothing(client):
    sit(client)
    g = saved(client)
    h = engine.Hand.from_dict(g["hand"])
    base = {"csrf": csrf(client), "game": g["id"], "hand": g["hand_no"], "seq": h.seq}
    for a in ["r1", "r999999", "rx", "allin", "", "raise", "r"]:
        client.post("/cash/act", data=dict(base, a=a))
        assert saved(client) == g


# --- saved state, session line, sizes --------------------------------------------------------------------------------
def test_old_shape_table_is_migrated(client):
    sit(client)
    g = saved(client)
    for k in ("v", "id", "bot_hands", "leave_after", "house_net", "topup", "notes", "skipped", "autofolded"):
        g.pop(k)
    install(client, g)
    t = client.get("/cash").text
    m = saved(client)
    assert m["v"] == cash.VERSION and m["id"] and m["bot_hands"] == [0] * 6 and m["topup"] is False
    assert f'name="game" value="{m["id"]}"' in t
    tap(client, t)
    assert saved(client)["id"] == m["id"]
    assert cash.migrate({})["v"] == cash.VERSION


def test_session_line():
    g = {"hands": 1, "net": 0, "bb": 4}
    assert cash.session_line(g) == "1 hand · 0 (0 bb)"
    g = {"hands": 49, "net": -340, "bb": 4}
    assert cash.session_line(g) == "49 hands · -340 (-85 bb)"
    g = {"hands": 120, "net": 2400, "bb": 10}
    assert cash.session_line(g) == "120 hands · +2,400 (+240 bb)"


def test_raise_options_interface():
    h = engine.new_hand([400] * 6, 0, 2, 4, list(range(52)))  # 2/4, 100bb, UTG first in
    view = engine.public_view(h, h.to_act)
    legal = view["legal"]
    opts = betsizes.raise_options(view, legal, 4)
    assert opts == [("All in", 400), ("5bb", 20), ("4bb", 16), ("3.5bb", 14), ("3bb", 12), ("2.5bb", 10), ("2bb", 8)]
    assert all(isinstance(lbl, str) and 8 <= to <= 400 for lbl, to in opts)
    assert len({to for _, to in opts}) == len(opts)
    assert betsizes.raise_options(view, None, 4) == []
    assert betsizes.raise_options(view, dict(legal, min_raise_to=None, max_raise_to=None), 4) == []


def test_home_shows_the_bankroll_and_the_cash_tables(client):
    t = client.get("/").text
    assert 'data-bankroll="2500"' in t and 'href="/cash"' in t
    sit(client)
    assert 'data-bankroll="2100"' in client.get("/").text


def test_history_pages_count_wrapped_rows():
    from einkpoker.web import tableview
    short, long_ = "Flop: Ah Kh Qh", "Bot · Marigold shows As Ah: pair of aces, nine kicker, and more words."
    assert tableview.paginate([short] * 30, 0) == [[short] * 15, [short] * 15]
    pages = tableview.paginate([long_] * 12, 3)  # each wraps to two rows at the largest size
    assert all(len(p) <= 5 for p in pages) and sum(len(p) for p in pages) == 12


def test_deck_hash_on_the_cash_table_is_checked_against_the_same_hand(client, monkeypatch):
    """As on the sit-and-go: the last-hand deck check names the # shown for that hand, or says it wasn't shown."""
    from test_game import check_deck_hashes
    monkeypatch.setattr(cash, "NIGHT_HANDS", 10_000)  # auto-fold gets through a night in a few taps
    client.get("/cash/options")
    client.post("/cash/options", data={"csrf": csrf(client), "topup": "1"})
    client.post("/play/autofold", data={"csrf": csrf(client), "style": "nit", "back": "/cash"})
    sit(client)
    assert "shown" in check_deck_hashes(client, "/cash")


def test_feedback_snapshot_shows_the_cash_table(client):
    from einkpoker.web import feedback
    sit(client)
    g = saved(client)
    snap = feedback.table_snapshot(cash.KIND, g)
    h = engine.Hand.from_dict(g["hand"])
    assert snap["hand_no"] == g["hand_no"] and snap["seq"] == h.seq == g["seq"] and snap["hero"] == HERO
    assert feedback.table_snapshot(cash.STATS_KIND, store_of(client).load_game(aid(client), cash.STATS_KIND)) is None
