"""The preset raise buttons follow docs/research/bet-sizing.md, section 4: one case per row of its button table,
built from real engine states, plus properties over thousands of random spots. The row is always in size order:
All in, then biggest to smallest (rob, 2026-12-21)."""
import random

import pytest

from einkpoker.poker import engine
from einkpoker.web import betsizes, tableview

KINDS = {"f": "fold", "c": "call", "k": "check", "r": "raise"}
DEEP = [2000] * 6  # 100bb at 10/20


def spot(stacks, acts, button=0, sb=10, bb=20):
    """The view of whoever acts after `acts` (e.g. "f f r 50 c"), button on seat 0 by default: in 6-max seat 1 is
    the small blind, 2 the big blind, 3 UTG, 4 HJ, 5 CO."""
    h = engine.new_hand(stacks, button, sb, bb, list(range(52)))
    toks = acts.split()
    while toks:
        k = KINDS[toks.pop(0)]
        to = int(toks.pop(0)) if k == "raise" else None
        engine.act(h, h.to_act, k, to)
    return engine.public_view(h, h.to_act)


def opts(view):
    return betsizes.raise_options(view, view["legal"], view["bb"])


AI = "All in"
CASES = [
    ("UTG, 100bb", DEEP, "",
     "Allin=2000 5bb=100 4bb=80 3.5bb=70 3bb=60 2.5bb=50 2bb=40"),
    ("button, 100bb", DEEP, "f f f",
     "Allin=2000 5bb=100 4bb=80 3.5bb=70 3bb=60 2.5bb=50 2bb=40"),
    ("SB vs BB, 100bb", DEEP, "f f f f",
     "Allin=2000 5bb=100 4bb=80 3.5bb=70 3bb=60 2.5bb=50 2bb=40"),
    ("UTG, 30bb", [600] * 6, "",
     "Allin=600 4bb=80 3bb=60 2.5bb=50 2bb=40"),
    ("SB vs BB, 30bb", [600] * 6, "f f f f",
     "Allin=600 4bb=80 3bb=60 2.5bb=50 2bb=40"),
    ("UTG, 15bb", [300] * 6, "",
     "Allin=300 3bb=60 2.5bb=50 2bb=40"),
    ("UTG, 8bb", [160] * 6, "",
     "Allin=160"),
    ("heads-up SB, 100bb", [2000] * 2, "",
     "Allin=2000 5bb=100 4bb=80 3.5bb=70 3bb=60 2.5bb=50 2bb=40"),
    ("heads-up SB, 30bb", [600] * 2, "",
     "Allin=600 4bb=80 3bb=60 2.5bb=50 2bb=40"),
    ("SB, deep, BB has 15bb (effective stack)", [2000, 2000, 300, 2000, 2000, 2000], "f f f f",
     "Allin=2000 3bb=60 2.5bb=50 2bb=40"),
    ("button iso, one limper", DEEP, "c f f",
     "Allin=2000 8bb=160 6bb=120 5bb=100 Pot=90 4bb=80 3bb=60"),
    ("button iso, two limpers", DEEP, "c c f",
     "Allin=2000 9bb=180 7bb=140 6bb=120 Pot=110 5bb=100 4bb=80"),
    ("SB iso, one limper", DEEP, "c f f f",
     "Allin=2000 9bb=180 7bb=140 6bb=120 5bb=100 Pot=80"),
    ("BB iso, one limper and the SB", DEEP, "c f f f c",
     "Allin=2000 10bb=200 8bb=160 7bb=140 6bb=120 5bb=100 Pot=80"),
    ("BB vs a completed SB is in position", DEEP, "f f f f c",
     "Allin=2000 8bb=160 6bb=120 5bb=100 4bb=80 Pot=60"),
    ("iso at 15bb", [300] * 6, "c f f",
     "Allin=300 5bb=100 4bb=80"),
    ("button vs UTG open", DEEP, "r 50 f f",
     "Allin=2000 5x=250 4x=200 Pot=180 3x=150 2.5x=130"),
    ("BB vs button open", DEEP, "f f f r 50 f",
     "Allin=2000 5x=250 4x=200 3.5x=180 3x=150 2.5x=130"),
    ("BB vs SB open is in position", DEEP, "f f f f r 60",
     "Allin=2000 5x=300 4x=240 3.5x=210 3x=180 2.5x=150"),
    ("button squeeze, one caller", DEEP, "r 50 f c",
     "Allin=2000 5x=300 4x=250 Pot=230 3x=200 2.5x=180"),
    ("vs a min-raise, 3x is 6bb", DEEP, "r 40 f f",
     "Allin=2000 5x=200 4x=160 3.5x=140 3x=120 2.5x=100"),
    ("facing an open at 25bb", [500] * 6, "r 50 f f",
     "Allin=500 3x=150 2.5x=130"),
    ("UTG opener vs button 3-bet (OOP)", DEEP, "r 50 f f r 150 f f",
     "Allin=2000 3x=450 2.5x=380 2.2x=330"),
    ("button opener vs SB 3-bet (IP)", DEEP, "f f f r 50 r 200 f",
     "Allin=2000 3x=600 2.5x=500 2.2x=440"),
    ("facing a 3-bet at 50bb", [1000] * 6, "r 50 f f r 150 f f",
     "Allin=1000 2.2x=330"),
    ("facing a 4-bet", DEEP, "r 50 f f r 150 f f r 380",
     "Allin=2000 2.2x=840"),
    ("flop c-bet", DEEP, "f f f r 50 f c k",
     "Allin=1950 200%=220 150%=170 Pot=110 75%=80 50%=60 33%=40 25%=30"),
    ("turn barrel", DEEP, "f f f r 50 f c k r 80 c k",
     "Allin=1870 200%=540 150%=400 Pot=280 75%=200 50%=140 33%=90 25%=70"),
    ("river bet, 200bb", [4000] * 6, "f f f r 50 f c k r 80 c k r 200 c k",
     "Allin=3670 200%=1340 150%=1000 Pot=680 75%=500 50%=340 33%=220 25%=170"),
    ("river bet, 100bb: Pot and up would leave under half a pot behind", DEEP, "f f f r 50 f c k r 80 c k r 200 c k",
     "Allin=1670 75%=500 50%=340 33%=220 25%=170"),
    ("flop donk (BB first)", DEEP, "f f f r 50 f c",
     "Allin=1950 200%=220 150%=170 Pot=110 75%=80 50%=60 33%=40 25%=30"),
    ("limped pot: 33% is below the minimum, so Min", DEEP, "f f f f c k",
     "Allin=1980 200%=80 150%=60 Pot=40 75%=30 Min=20"),
    ("facing a flop bet", DEEP, "f f f r 50 f c r 40",
     "Allin=1950 Pot=230 5x=200 4x=160 3x=120 2.5x=100 2x=80"),
    ("check-raise a c-bet", DEEP, "f f f r 50 f c k r 40",
     "Allin=1950 Pot=230 5x=200 4x=160 3x=120 2.5x=100 2x=80"),
    ("facing a raise", DEEP, "f f f r 50 f c k r 40 r 120",
     "Allin=1950 Pot=470 3x=360 2.5x=300 2.2x=260"),
    ("3-bet pot flop: the commit rule leaves the small ones", [1000] * 6, "f f f r 50 r 200 f c k",
     "Allin=800 50%=220 33%=140 25%=110"),
    ("facing a flop bet with 10bb behind: only 2x leaves anything", [300] * 6, "f f f r 50 f c r 40",
     "Allin=250 2x=80"),
]
@pytest.mark.parametrize("name,stacks,acts,want", CASES, ids=[c[0] for c in CASES])
def test_spec_rows(name, stacks, acts, want):
    row = opts(spot(stacks, acts))
    assert " ".join(f"{label.replace(' ', '')}={to}" for label, to in row) == want


@pytest.mark.parametrize("acts,want", [
    ("", ["3bb", "2.5bb", "2bb"]), ("r 50 f f", ["4x", "Pot", "3x"]), ("f f f r 50 f c k", ["Pot", "75%", "33%"]),
    ("f f f r 50 f c k r 80 c k", ["150%", "75%", "33%"]), ("f f f r 50 f c r 40", ["Pot", "3x", "2.5x"])])
def test_the_short_row_keeps_the_likeliest_sizes(acts, want):
    """The larger text sizes have room for one row: All in and the three likeliest presets."""
    v = spot(DEEP, acts)
    few = betsizes.raise_options(v, v["legal"], v["bb"], betsizes.FEW)
    assert [label for label, _ in few] == [AI] + want
    assert set(few) <= set(opts(v))


def test_no_raise_row_when_raising_is_closed():
    v = spot(DEEP, "r 50 f f")
    assert opts(dict(v, legal=None)) == []
    assert opts(dict(v, legal=dict(v["legal"], min_raise_to=None, max_raise_to=None))) == []
    # UTG raises to 100, the button shoves 140 (a short raise), the blinds fold: UTG may only call or fold
    v = spot([140, 2000, 2000, 2000, 2000, 2000], "r 100 f f r 140 f f")
    assert v["legal"]["min_raise_to"] is None and opts(v) == []


def test_only_all_in_when_the_minimum_is_all_in():
    # UTG opens to 100; the button has 150, less than a full raise: All in is the only raise
    v = spot([150, 2000, 2000, 2000, 2000, 2000], "r 100 f f")
    assert v["legal"]["min_raise_to"] == v["legal"]["max_raise_to"] == 150
    assert opts(v) == [(AI, 150)]


def test_labels_and_amount_lines():
    v = spot(DEEP, "f f f r 50 f c k")
    rows = tableview.raise_buttons(v)
    assert [(r["label"], r["amount"]) for r in rows] == [
        (AI, "1,950"), ("200%", "bet 220"), ("150%", "bet 170"), ("Pot", "bet 110"), ("75%", "bet 80"),
        ("50%", "bet 60"), ("33%", "bet 40"), ("25%", "bet 30")]
    rows = tableview.raise_buttons(spot(DEEP, "r 50 f f"))
    assert rows[-1]["amount"] == "to 130" and rows[0]["amount"] == "2,000"


def test_rounding():
    assert betsizes.r05(36.7, 20) == 40 and betsizes.r05(45, 20) == 50 and betsizes.r05(5, 2) == 5
    assert betsizes.rpost(82.5, 20) == 80 and betsizes.rpost(202.5, 20) == 200 and betsizes.rpost(215, 20) == 220


# --- properties ----------------------------------------------------------------------------------------------------
def random_spots(n, seed=0):
    rng = random.Random(seed)
    for _ in range(n):
        seats = rng.choice([2, 3, 6, 6, 6])
        bb = rng.choice([2, 4, 20, 30, 50, 100])
        stacks = [rng.choice([rng.randint(1, 15), rng.randint(15, 60), rng.randint(60, 300)]) * bb
                  + rng.randint(0, bb) for _ in range(seats)]
        deck = list(range(52))
        rng.shuffle(deck)
        h = engine.new_hand(stacks, rng.randrange(seats), bb // 2, bb, deck)
        while not h.finished:
            yield engine.public_view(h, h.to_act)
            lg = engine.legal(h)
            r = rng.random()
            if lg.min_raise_to is not None and r < 0.3:
                to = rng.choice([lg.min_raise_to, lg.max_raise_to,
                                 rng.randint(lg.min_raise_to, lg.max_raise_to)])
                engine.act(h, h.to_act, "raise", to)
            elif r < 0.8:
                engine.act(h, h.to_act, "call")
            else:
                engine.act(h, h.to_act, "fold")


def test_properties_over_random_spots():
    seen = 0
    labels = set()
    for v in random_spots(1500, seed=7):
        o = opts(v)
        lg = v["legal"]
        if lg["min_raise_to"] is None:
            assert o == []
            continue
        seen += 1
        lo, hi = lg["min_raise_to"], lg["max_raise_to"]
        assert 1 <= len(o) <= 1 + betsizes.MOST
        assert o[0] == (AI, hi)
        tos = [to for _, to in o]
        assert len(set(tos)) == len(tos)
        for label, to in o[1:]:
            assert isinstance(to, int) and lo <= to < hi, (label, to, lo, hi)
            labels.add(label)
        presets = tos[1:]
        assert presets == sorted(presets, reverse=True), "the row is in size order (rob)"
        for i, a in enumerate(presets):  # no near-duplicates
            for b in presets[i + 1:]:
                gap = v["bb"] / 2 if v["street"] == "preflop" else 0.1 * max(a, b)
                assert abs(a - b) >= gap if v["street"] == "preflop" else abs(a - b) > gap
    assert seen > 1000
    assert {"Min", "Pot", "25%", "33%", "50%", "75%", "200%", "3x", "5x", "2.5bb", "5bb"} <= labels


def test_buttons_are_legal_actions():
    """Every button posts an amount the engine takes."""
    rng = random.Random(3)
    for _ in range(300):
        stacks = [rng.randint(5, 250) * 20 for _ in range(6)]
        deck = list(range(52))
        rng.shuffle(deck)
        h = engine.new_hand(stacks, rng.randrange(6), 10, 20, deck)
        while not h.finished:
            v = engine.public_view(h, h.to_act)
            o = opts(v)
            for _, to in o:
                engine.act(engine.Hand.from_dict(h.to_dict()), h.to_act, "raise", to)
            if o and rng.random() < 0.35:
                engine.act(h, h.to_act, "raise", rng.choice(o)[1])
            else:
                engine.act(h, h.to_act, rng.choice(["call", "call", "call", "fold"]))
