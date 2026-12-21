"""Engine edge cases beyond the acceptance tests: short blinds, run-outs, short calls, reopening, serialisation."""
import json
import random

import pytest

from einkpoker.poker.cards import parse_many
from einkpoker.poker.engine import Hand, IllegalAction, act, legal, new_hand


def deck(*first):
    cards = parse_many(" ".join(first))
    rest = [c for c in range(52) if c not in cards]
    random.Random(7).shuffle(rest)
    return cards + rest


def types(h):
    return [e["type"] for e in h.log]


# ---------- blinds bigger than a stack ----------

def test_both_blinds_short_and_all_in():
    h = new_hand([1000, 5, 12], button=0, sb=10, bb=20, deck=deck())
    assert h.stacks == [1000, 0, 0]
    assert [e["all_in"] for e in h.log if e["type"] == "blind"] == [True, True]
    lg = legal(h)
    assert h.to_act == 0 and lg.call_amount == 12 and lg.min_raise_to is None and not lg.can_check
    act(h, 0, "call")
    assert h.finished and len(h.board) == 5 and h.street == "showdown"
    assert h.pots() == [{"amount": 15, "eligible": [0, 1, 2]}, {"amount": 14, "eligible": [0, 2]}]
    assert sum(h.stacks) == 1017


def test_short_big_blind_others_still_owe_a_full_big_blind():
    h = new_hand([1000, 1000, 15, 1000], button=0, sb=10, bb=20, deck=deck())
    assert h.stacks == [1000, 990, 0, 1000]
    lg = legal(h)
    assert h.to_act == 3 and lg.call_amount == 20 and lg.min_raise_to == 40


def test_short_small_blind():
    h = new_hand([1000, 4, 1000], button=0, sb=10, bb=20, deck=deck())
    assert h.stacks == [1000, 0, 980]
    act(h, 0, "call")
    assert h.to_act == 2 and legal(h).can_check  # small blind is all in, big blind has the option
    act(h, 2, "check")
    assert h.street == "flop" and h.to_act == 2


# ---------- heads-up where the big blind has fewer chips than the small blind ----------

def test_heads_up_big_blind_smaller_than_small_blind_finishes_at_once():
    h = new_hand([1000, 5], button=0, sb=10, bb=20, deck=deck())
    assert h.finished and h.to_act is None and len(h.board) == 5
    assert {"type": "uncalled", "seat": 0, "amount": 5} in h.log
    assert h.pot_total() == 10 and sum(h.stacks) == 1005


def test_heads_up_short_big_blind_small_blind_only_owes_the_difference():
    h = new_hand([1000, 15], button=0, sb=10, bb=20, deck=deck())
    lg = legal(h)
    assert h.to_act == 0 and lg.call_amount == 5 and lg.min_raise_to is None and lg.can_fold
    act(h, 0, "call")
    assert h.finished and h.pot_total() == 30 and sum(h.stacks) == 1015


# ---------- everyone all in preflop ----------

def test_everyone_all_in_preflop_runs_the_board_out():
    # deal order seat1, seat2, seat0 twice -> s1 KK, s2 QQ, s0 AA
    h = new_hand([300, 300, 300], button=0, sb=10, bb=20, deck=deck("Kc Qc Ac Kd Qd Ad 2h 7s 9d Jc 3s"))
    act(h, 0, "raise", 300)
    act(h, 1, "call")
    act(h, 2, "call")
    assert h.finished and h.board == parse_many("2h 7s 9d Jc 3s")
    assert [e["street"] for e in h.log if e["type"] == "board"] == ["flop", "turn", "river"]
    assert h.stacks == [900, 0, 0] and h.won == [900, 0, 0]


# ---------- all in for less than a call ----------

def test_all_in_call_for_less_returns_the_uncalled_part():
    h = new_hand([1000, 1000, 50], button=0, sb=10, bb=20, deck=deck())
    act(h, 0, "raise", 200)
    act(h, 1, "fold")
    lg = legal(h)
    assert lg.call_amount == 30 and lg.min_raise_to is None and not lg.can_check
    act(h, 2, "call")
    assert h.finished
    assert {"type": "uncalled", "seat": 0, "amount": 150} in h.log
    assert h.pot_total() == 110 and sum(h.stacks) == 2050


def test_short_call_makes_a_side_pot_and_play_goes_on():
    h = new_hand([1000, 1000, 1000, 50], button=0, sb=10, bb=20, deck=deck())
    act(h, 3, "call")
    act(h, 0, "raise", 200)
    act(h, 1, "fold")
    act(h, 2, "call")
    act(h, 3, "call")  # all in for 50 of the 200
    assert h.street == "flop" and h.to_act == 2
    assert h.pots() == [{"amount": 160, "eligible": [0, 2, 3]}, {"amount": 300, "eligible": [0, 2]}]
    act(h, 2, "raise", 100)
    assert legal(h).min_raise_to == 200  # opening bet of 100, next raise at least another 100
    act(h, 0, "fold")
    assert h.finished and h.stacks[1] == 990
    assert sum(h.stacks) == 3050


# ---------- reopening ----------

def test_short_all_ins_that_add_up_to_a_full_raise_reopen_betting():
    h = new_hand([150, 210, 1000, 1000], button=0, sb=10, bb=20, deck=deck())
    act(h, 3, "raise", 100)  # a raise of 80
    act(h, 0, "raise", 150)  # all in, short (+50)
    act(h, 1, "raise", 210)  # all in, short (+60), but 110 over what seat 3 faced
    act(h, 2, "call")
    lg = legal(h)
    assert h.to_act == 3 and lg.call_amount == 110 and lg.min_raise_to == 290


def test_three_way_split_odd_chips_go_clockwise_from_button():
    d = deck("2c 2d 3c 3d 4c 4d 5c 5d Th Js Qd Kc Ah")
    h = new_hand([1000] * 4, button=0, sb=5, bb=10, deck=d)
    act(h, 3, "call")
    act(h, 0, "call")
    act(h, 1, "fold")
    act(h, 2, "check")
    while not h.finished:
        act(h, h.to_act, "check")
    assert [s - 990 for s in h.stacks] == [11, 5, 12, 12]  # 35 three ways: seats 2 and 3 get the odd chips


# ---------- bad input ----------

def test_bad_actions():
    h = new_hand([1000, 1000], button=0, sb=10, bb=20, deck=deck())
    for kind, to in (("raise", None), ("raise", 50.0), ("raise", True), ("raise", 30), ("bet", 40), ("muck", None)):
        with pytest.raises(IllegalAction):
            act(h, 0, kind, to)
    assert h.stacks == [990, 980] and h.seq == 0
    act(h, 0, "fold")
    assert h.finished and legal(h).can_fold is False
    with pytest.raises(IllegalAction):
        act(h, 1, "check")
    assert issubclass(IllegalAction, ValueError)


@pytest.mark.parametrize("stacks,button,sb,bb,d", [
    ([1000, 0], 0, 10, 20, None), ([1000, -5, 10], 0, 10, 20, None), ([10, 10], 2, 10, 20, None),
    ([10, 10], 0, 0, 20, None), ([10, 10], 0, 10, 20, [0, 0] + list(range(2, 52))), ([10, 10], 0, 10, 20, [1, 2]),
])
def test_bad_new_hand(stacks, button, sb, bb, d):
    with pytest.raises(ValueError):
        new_hand(stacks, button=button, sb=sb, bb=bb, deck=d if d is not None else deck())


def test_dead_button_heads_up():
    h = new_hand([0, 1000, 1000], button=0, sb=10, bb=20, deck=deck())
    assert h.sb_seat == 1 and h.bb_seat == 2 and h.to_act == 1


# ---------- log and serialisation ----------

def test_log_records_the_whole_hand():
    h = new_hand([1000, 300], button=0, sb=10, bb=20, deck=deck("Ac Kc Ad Kd 2h 7s 9d Jc 3s"))
    act(h, 0, "raise", 1000)
    act(h, 1, "call")
    assert types(h) == ["start", "blind", "blind", "deal", "deal", "action", "action", "uncalled",
                        "board", "board", "board", "show", "show", "award", "end"]
    raise_, call = [e for e in h.log if e["type"] == "action"]
    assert raise_ == {"type": "action", "seat": 0, "street": "preflop", "action": "raise", "amount": 990,
                      "to": 1000, "all_in": True}
    assert call["amount"] == 280 and call["all_in"]
    shows = {e["seat"]: e for e in h.log if e["type"] == "show"}
    assert shows[1]["cards"] == ["Ac", "Ad"] and shows[1]["hand"] == "pair of aces, jack kicker"
    assert h.log[-2] == {"type": "award", "pot": 0, "amount": 600, "seats": [1], "amounts": [600],
                         "hand": "pair of aces, jack kicker"}
    assert h.log[-1] == {"type": "end", "stacks": [700, 600]}
    json.dumps(h.log)


def test_postflop_opening_bet_is_logged_as_bet():
    h = new_hand([1000, 1000], button=0, sb=10, bb=20, deck=deck())
    act(h, 0, "call")
    act(h, 1, "check")
    act(h, 1, "raise", 20)
    assert h.log[-1]["action"] == "bet" and legal(h).min_raise_to == 40


def roundtrip(h):
    return Hand.from_dict(json.loads(json.dumps(h.to_dict())))


@pytest.mark.parametrize("seed", range(300))
def test_json_round_trip_at_every_step(seed):
    """Play two copies of the same random hand: one stays in memory, the other goes through JSON before each move."""
    rng = random.Random(seed)
    n = rng.randint(2, 6)
    stacks = [rng.choice([0, rng.randint(1, 600)]) for _ in range(n)]
    stacks[0] = stacks[0] or 500
    stacks[1] = stacks[1] or 7
    total = sum(stacks)
    d = list(range(52))
    rng.shuffle(d)
    sb = rng.choice([1, 5, 10, 25])
    a = new_hand(stacks, button=rng.randrange(n), sb=sb, bb=2 * sb, deck=d)
    b = roundtrip(a)
    while not a.finished:
        assert a == b and legal(a) == legal(b)
        assert sum(p["amount"] for p in a.pots()) == a.pot_total() == sum(a.committed)
        assert sum(a.stacks) + a.pot_total() == total
        lg = legal(a)
        kind = rng.choice(["fold", "call", "call", "check" if lg.can_check else "call"]
                          + (["raise"] if lg.min_raise_to else []))
        to = rng.randint(lg.min_raise_to, lg.max_raise_to) if kind == "raise" else None
        seat = a.to_act
        act(a, seat, kind, to)
        b = roundtrip(b)
        act(b, seat, kind, to)
    assert roundtrip(b) == a and b.log == a.log
    assert sum(a.stacks) == total and sum(a.won) == a.pot_total()
