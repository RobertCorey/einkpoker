"""HTTP tests of the career layer: the bonus and refill rows on home and in the cash lobby, claims by POST, XP and
stats booked by real play at both kinds of table, and the profile pages."""
import random
import re

import pytest
from starlette.testclient import TestClient

import test_cash as tc
import test_game as tg
from einkpoker.web import career, cash, game
from einkpoker.web.app import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(str(tmp_path)), base_url="http://testserver") as c:
        yield c


store_of, aid, bankroll, pri_count = tc.store_of, tc.aid, tc.bankroll, tc.pri_count


def offer_form(html, action):
    m = re.search(rf'<form class="rt offer" method="post" action="{action}"[^>]*>(.*?)</form>', html, re.S)
    return dict(re.findall(r'<input type="hidden" name="(\w+)" value="([^"]*)">', m.group(1))) if m else None


def test_home_offers_the_daily_bonus_above_the_pri_and_claims_it_once(client):
    t = client.get("/").text
    assert "Daily bonus: 500 (day 1)" in t and pri_count(t) == 1
    assert "Lv 1 Newcomer" in t
    assert t.index("rt offer") < t.index('class="menu"')  # the bonus row sits right above the menu
    assert re.search(r'<button class="btn" type="submit">Claim</button>', t)  # Claim is not the .pri
    form = offer_form(t, "/bonus")
    r = client.post("/bonus", data=form, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"
    assert bankroll(client) == 3000
    assert client.post("/bonus", data=form).status_code == 200  # the same form again: nothing more
    assert bankroll(client) == 3000
    t = client.get("/").text
    assert "Daily bonus" not in t and "3,000 chips" in t


def test_claims_need_the_csrf_token(client):
    client.get("/")
    assert client.post("/bonus", data={"back": "/"}).status_code == 403
    assert bankroll(client) == 2500


def test_claims_only_send_you_back_to_known_pages(client):
    form = offer_form(client.get("/").text, "/bonus")
    r = client.post("/bonus", data={**form, "back": "https://example.com/"}, follow_redirects=False)
    assert r.headers["location"] == "/"


def test_broke_player_sees_the_refill_first_then_the_bonus(client):
    client.get("/")
    store_of(client).add_chips(aid(client), -2400, "sng_buyin")
    t = client.get("/").text
    assert "Refill: 2,400 free chips" in t and "Daily bonus" not in t and pri_count(t) == 1
    client.post("/refill", data=offer_form(t, "/refill"))
    assert bankroll(client) == 2500
    t = client.get("/").text
    assert "Refill" not in t and "Daily bonus: 500 (day 1)" in t


def test_cash_lobby_offers_the_refill_when_broke(client):
    client.get("/")
    store_of(client).add_chips(aid(client), -2100, "sng_buyin")
    t = client.get("/cash").text
    assert "Refill: 2,100 free chips" in t and "Daily bonus" not in t and pri_count(t) == 1
    r = client.post("/refill", data=offer_form(t, "/refill"), follow_redirects=False)
    assert r.headers["location"] == "/cash"
    assert bankroll(client) == 2500
    assert "Refill" not in client.get("/cash").text


def test_no_refill_while_your_chips_are_at_a_cash_table(client):
    tc.sit(client, bb=4)  # 400 at the table, 2,100 behind
    store_of(client).add_chips(aid(client), -2000, "sng_buyin")  # 100 in the bankroll + 400 at the table
    assert career.refill_offer(store_of(client), aid(client)) == 0
    store_of(client).add_chips(aid(client), -100, "sng_buyin")
    g = tc.saved(client)
    assert career.refill_offer(store_of(client), aid(client)) == 2500 - g["stacks"][0]


@pytest.mark.parametrize("seed", [1, 2])
def test_cash_play_books_hands_xp_and_the_session(client, seed):
    rng = random.Random(seed)
    tc.sit(client, bb=2)
    t = client.get("/cash").text
    for _ in range(40):
        t = tc.tap(client, t, tc.random_pick(rng)).text
    g = tc.saved(client)
    s, a = store_of(client), aid(client)
    booked = s.cash_stakes(a)
    finished = g["hands"]  # hands booked at this table so far
    assert [(r["bb"], r["hands"], r["net"]) for r in booked] == [(2, finished, g["net"])]
    assert s.career(a)["xp"] == finished  # no auto-fold: every hand counts
    mid_hand = g["phase"] == "act"
    tc.leave(client, t)
    g_hands = finished + (1 if mid_hand else 0)
    r = s.cash_stakes(a)[0]
    assert r["hands"] == g_hands
    assert s.career(a)["xp"] == finished  # the hand folded by leaving earns nothing
    assert r["net"] == s.net_won(a)  # every cash chip is in the stake table
    assert s.career(a)["best_session_bb"] == pytest.approx(r["net"] / 2)


def test_auto_folded_hands_earn_no_xp(client, monkeypatch):
    monkeypatch.setattr(cash, "NIGHT_HANDS", 10_000)  # auto-fold gets through a night in a few taps
    client.get("/play/autofold")
    client.post("/play/autofold", data={"csrf": tg.csrf(client), "style": "nit"})
    tc.sit(client, bb=2)
    t = client.get("/cash").text
    for _ in range(15):
        t = tc.tap(client, t, lambda bs: next(b for b in bs if b[2] == "fold") if any(
            b[2] == "fold" for b in bs) else bs[-1]).text
    s, a = store_of(client), aid(client)
    g = tc.saved(client)
    hands = s.cash_stakes(a)[0]["hands"]
    assert hands == g["hands"] and s.career(a)["xp"] < hands


def test_a_sit_and_go_books_xp_and_a_result(client):
    tg.start(client, seats=2, buyin=100)
    tg.play_until_over(client, tg.random_pick(random.Random(3)))
    s, a = store_of(client), aid(client)
    done = s.load_game(a, game.DONE_KIND)
    (row,) = s.sng_results(a)
    assert (row["game"], row["seats"], row["buyin"], row["place"], row["prize"]) == (
        done["id"], 2, 100, done["place"], done["prize"])
    assert s.career(a)["xp"] == min(300, done["hand_no"] + 10 + (20 if done["place"] == 1 else 0))
    assert s.cash_stakes(a) == []
    t = client.get("/profile?p=3").text
    assert re.search(r"<th>Played</th><td>1</td>", t)


def test_profile_pages(client):
    client.get("/")
    s, a = store_of(client), aid(client)
    s.add_cash_hands(a, 1, 2, 300, 1200)
    s.add_cash_hands(a, 5, 10, 200, -500)
    s.add_sng_result(a, "g1", 6, 250, 1, 975)
    s.add_sng_result(a, "g2", 6, 250, 4, 0)
    s.update_career(a, xp=180)
    t1 = client.get("/profile").text
    assert "page 1 of 5" in t1 and "Lv 3 Regular · 120 XP to Lv 4" in t1 and pri_count(t1) == 1
    assert 'href="/profile?p=2">Cash<' in t1
    t2 = client.get("/profile?p=2").text
    # (600 - 50) bb over 500 hands
    assert re.search(r"<th>All</th><td>500</td><td[^>]*>\+110\.0</td>", t2) and "+550.0 bb" in t2
    assert re.search(r"<th>1/2</th><td>300</td><td>\+200\.0</td>", t2)
    assert re.search(r"<th>5/10</th><td>200</td><td>-25\.0</td>", t2)
    t3 = client.get("/profile?p=3").text
    assert re.search(r"<th>In the money</th><td>50%</td>", t3) and re.search(r"<td>\+95%</td>", t3)
    t4 = client.get("/profile?p=4").text
    assert "6-seat wins: 250 ×1" in t4 and "First 100 cash hands" in t4 and ">Back<" in t4
    assert "page 5 of 5" in client.get("/profile?p=99").text and "page 1 of 5" in client.get("/profile?p=x").text


def test_net_won_on_the_profile_ignores_bonus_and_refill(client):
    client.get("/")
    s, a = store_of(client), aid(client)
    career.claim_bonus(s, a)
    s.add_chips(a, -2900, "sng_buyin")
    career.claim_refill(s, a)
    t = client.get("/profile").text
    assert 'data-net-won="-2900"' in t and "<th>Bankroll</th><td>2,500</td>" in t


def test_kinds():
    assert cash.KIND == career.CASH_KIND
