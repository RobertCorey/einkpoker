"""Review fixes: dead-button seat order, versioned saves, public_view, flush descriptions."""
import json
import random

import pytest

from einkpoker.poker.cards import fmt, parse_many
from einkpoker.poker.engine import VERSION, Hand, act, legal, new_hand, public_view
from einkpoker.poker.evaluate import describe, rank7

# ---------- dead button ----------


def test_dead_button_heads_up_big_blind_acts_first_postflop():
    h = new_hand([1000, 0, 1000], button=1, sb=10, bb=20, deck=list(range(52)))
    assert (h.sb_seat, h.bb_seat) == (2, 0)
    assert h.to_act == 2  # the small blind (the button heads-up) acts first preflop
    assert h.hole[0] == [0, 2] and h.hole[2] == [1, 3]  # the big blind gets the first card
    act(h, h.to_act, "call")
    act(h, h.to_act, "check")
    assert h.street == "flop" and h.to_act == 0
    act(h, 0, "check")
    assert h.to_act == 2
    act(h, 2, "check")
    assert h.street == "turn" and h.to_act == 0


def test_dead_button_heads_up_matches_live_button_heads_up():
    """Seats 0 and 2 with a dead button on 1 play exactly like a two-seat table with the button on seat 2's twin."""
    d = list(range(52))
    dead = new_hand([1000, 0, 1000], button=1, sb=10, bb=20, deck=d)
    live = new_hand([1000, 1000], button=1, sb=10, bb=20, deck=d)  # seat 1 = SB/button, seat 0 = BB
    assert dead.hole[0] == live.hole[0] and dead.hole[2] == live.hole[1]
    for h in (dead, live):
        act(h, h.to_act, "call")
        act(h, h.to_act, "check")
    assert dead.to_act == 0 and live.to_act == 0


def test_dead_button_three_handed():
    h = new_hand([1000, 1000, 0, 1000], button=2, sb=10, bb=20, deck=list(range(52)))
    assert (h.sb_seat, h.bb_seat) == (3, 0) and h.to_act == 1
    # dealing starts with the small blind: seats 3, 0, 1, 3, 0, 1
    assert h.hole[3] == [0, 3] and h.hole[0] == [1, 4] and h.hole[1] == [2, 5]
    act(h, 1, "call")
    act(h, 3, "call")
    act(h, 0, "check")
    assert h.street == "flop" and h.to_act == 3  # first live seat after the button
    act(h, 3, "check")
    assert h.to_act == 0


def test_dead_button_three_handed_after_a_fold_keeps_order():
    h = new_hand([1000, 1000, 0, 1000], button=2, sb=10, bb=20, deck=list(range(52)))
    act(h, 1, "call")
    act(h, 3, "fold")
    act(h, 0, "check")
    assert h.street == "flop" and h.to_act == 0  # still three dealt in, so the real button decides the order


# ---------- versioned saves ----------

def test_to_dict_has_version():
    h = new_hand([1000, 1000], button=0, sb=10, bb=20, deck=list(range(52)))
    d = h.to_dict()
    assert d["v"] == VERSION == 1
    assert Hand.from_dict(json.loads(json.dumps(d))) == h


def test_from_dict_migrates_old_saves():
    h = new_hand([1000, 1000, 1000], button=0, sb=10, bb=20, deck=list(range(52)))
    act(h, h.to_act, "call")
    d = h.to_dict()
    del d["v"]
    for f in ("won", "final_pots", "seq", "acted_at", "sb_seat", "bb_seat"):
        del d[f]
    old = Hand.from_dict(d)
    assert old.won == [0, 0, 0] and old.final_pots is None and old.seq == 0 and old.acted_at == [0, 0, 0]
    assert (old.sb_seat, old.bb_seat) == (h.sb_seat, h.bb_seat)  # recovered from the "start" log event
    while not old.finished:
        act(old, old.to_act, "call")
    assert sum(old.stacks) == 3000


def test_from_dict_bad_input_raises_value_error_not_key_error():
    for bad in ({}, {"v": 1}, {"stacks": [1, 2], "v": VERSION + 1}, [1, 2]):
        with pytest.raises(ValueError):
            Hand.from_dict(bad)
    minimal = Hand.from_dict({"stacks": [5, 5]})
    assert minimal.n == 2 and minimal.to_act is None


# ---------- public_view ----------

def _strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield k
            yield from _strings(v)
    elif isinstance(x, list | tuple):
        for v in x:
            yield from _strings(v)


def _check_view(h, seat):
    v = public_view(h, seat)
    json.dumps(v)
    assert "deck" not in v and "deck_pos" not in v
    shown = {e["seat"] for e in h.log if e["type"] == "show"}
    ok = set(h.board) | {c for s in shown | {seat} for c in (h.hole[s] or [])}
    hidden = {fmt(c) for c in range(52) if c not in ok}
    leaked = hidden.intersection(_strings(v))
    assert not leaked, f"seat {seat} sees {leaked}"
    for s, cards in enumerate(v["hole"]):
        assert cards is None or s in shown | {seat}
        if cards is not None:
            assert set(cards) <= ok
    assert set(v["board"]) <= ok
    assert (v["legal"] is not None) == (h.to_act == seat)


@pytest.mark.parametrize("seed", range(500))
def test_public_view_never_leaks_cards(seed):
    rng = random.Random(seed)
    n = rng.randint(2, 6)
    stacks = [rng.choice([0, rng.randint(1, 2000)]) for _ in range(n)]
    stacks[0] = stacks[0] or 500
    stacks[-1] = stacks[-1] or 300
    d = list(range(52))
    rng.shuffle(d)
    h = new_hand(stacks, button=rng.randrange(n), sb=10, bb=20, deck=d)
    while True:
        for s in range(n):
            _check_view(h, s)
        if h.finished:
            break
        lg = legal(h)
        kind = rng.choice(["fold", "call", "call", "check"] + (["raise"] if lg.min_raise_to else []))
        if kind == "check" and not lg.can_check:
            kind = "call"
        if kind == "raise":
            act(h, h.to_act, "raise", rng.randint(lg.min_raise_to, lg.max_raise_to))
        else:
            act(h, h.to_act, kind)


def test_public_view_contents():
    h = new_hand([1000, 1000, 1000], button=0, sb=10, bb=20, deck=list(range(52)))
    v = public_view(h, 0)
    assert v["hole"][0] == h.hole[0] and v["hole"][1] is None and v["hole"][2] is None
    assert v["legal"] == legal(h)._asdict() and v["to_act"] == 0
    deals = {e["seat"]: e["cards"] for e in v["log"] if e["type"] == "deal"}
    assert deals[0] == [fmt(c) for c in h.hole[0]] and deals[1] is None and deals[2] is None
    assert any(e["cards"] for e in h.log if e["type"] == "deal" and e["seat"] == 1)  # the real log is untouched
    assert public_view(h, None)["hole"] == [None, None, None]
    act(h, 0, "fold")
    act(h, 1, "call")
    while not h.finished:
        act(h, h.to_act, "check")
    v = public_view(h, 0)
    assert v["hole"][1] == h.hole[1] and v["hole"][2] == h.hole[2]  # shown at showdown
    assert v["pots"] == h.pots() and v["finished"] and v["legal"] is None


# ---------- flush descriptions ----------

def test_flush_description_tells_flushes_apart():
    a = rank7(parse_many("Ah Jh 9h 6h 3h Kc Qd"))
    b = rank7(parse_many("Ah Jh 9h 6h 2h Kc Qd"))
    assert describe(a) == "flush, A-J-9-6-3" and describe(b) == "flush, A-J-9-6-2"
    assert describe(rank7(parse_many("Th 8h 5h 4h 2h Ac Ad"))) == "flush, T-8-5-4-2"
