"""M1 acceptance: the poker engine contract. See docs/engine-api.md for the API these tests pin down.

Things that look fine and are still wrong, which these tests target: the wheel, kickers, heads-up blind order,
uncalled bets, side pots with 3+ all-ins, odd chips, min-raise sizes, short all-ins that must not reopen betting,
fold-when-check-is-free (rob's ask), and chips appearing or vanishing.
"""
import random

import pytest

engine = pytest.importorskip("einkpoker.poker.engine")
from einkpoker.poker.cards import fmt, parse, parse_many  # noqa: E402
from einkpoker.poker.evaluate import category, rank7  # noqa: E402

new_hand, legal, act, IllegalAction = engine.new_hand, engine.legal, engine.act, engine.IllegalAction


# ---------- cards ----------

def test_cards_round_trip_and_encoding():
    seen = set()
    for c in range(52):
        s = fmt(c)
        assert parse(s) == c
        seen.add(s)
    assert len(seen) == 52
    assert parse("2c") == 0 and parse("As") == 51  # rank = c >> 2 (2..A), suit = c & 3 in "cdhs"
    assert parse_many("Ah Kd") == [parse("Ah"), parse("Kd")]


# ---------- evaluator ----------

def r(s):
    return rank7(parse_many(s))


def test_categories():
    assert category(r("Ah Kh Qh Jh Th 2c 3d")) == "straight flush"
    assert category(r("9c 9d 9h 9s 2c 3d 4h")) == "quads"
    assert category(r("9c 9d 9h 2s 2c 3d 4h")) == "full house"
    assert category(r("Ah 9h 7h 4h 2h Kc Qd")) == "flush"
    assert category(r("5c 6d 7h 8s 9c Kd 2h")) == "straight"
    assert category(r("9c 9d 9h Ks 2c 3d 7h")) == "trips"
    assert category(r("9c 9d Kh Ks 2c 3d 7h")) == "two pair"
    assert category(r("9c 9d Kh Qs 2c 3d 7h")) == "pair"
    assert category(r("9c 8d Kh Qs 2c 3d 6h")) == "high card"


def test_wheel_is_lowest_straight():
    assert category(r("Ac 2d 3h 4s 5c Kd Qh")) == "straight"
    assert r("Ac 2d 3h 4s 5c Kd Qh") < r("2c 3d 4h 5s 6c Kd Qh")


def test_kickers_and_board_plays():
    assert r("Ah Kd 9c 9s 5h 4d 2c") > r("Ah Qd 9c 9s 5h 4d 2c")  # pair of nines, K kicker beats Q
    board = "Ac Kd Qh Js Tc"
    assert r("2c 3d " + board) == r("4h 5s " + board)  # board plays, a tie
    assert r("Ah Ad Kh Kd Qc Qd 2s") == r("Ah Ad Kh Kd Qc 3h 2s")  # only the best five count


def test_five_and_six_cards():
    assert category(rank7(parse_many("Ah Kh Qh Jh Th"))) == "straight flush"
    assert category(rank7(parse_many("2c 2d 5h 7s 9c Jd"))) == "pair"


# ---------- hand flow helpers ----------

def deck(*first):
    """A deck whose first cards are `first` (dealing order, see docs/engine-api.md), the rest shuffled."""
    cards = parse_many(" ".join(first))
    rest = [c for c in range(52) if c not in cards]
    random.Random(7).shuffle(rest)
    return cards + rest


def play(h, *moves):
    for kind, *to in moves:
        act(h, h.to_act, kind, *(to or []))


# ---------- blinds and order ----------

def test_heads_up_button_posts_small_blind_and_acts_first_preflop():
    h = new_hand([1000, 1000], button=0, sb=10, bb=20, deck=deck())
    assert h.stacks == [990, 980]
    assert h.to_act == 0
    play(h, ("call",), ("check",))
    assert len(h.board) == 3
    assert h.to_act == 1  # big blind acts first after the flop


def test_three_handed_order():
    h = new_hand([1000, 1000, 1000], button=0, sb=10, bb=20, deck=deck())
    assert h.stacks == [1000, 990, 980]
    assert h.to_act == 0  # button is first to act preflop three-handed
    play(h, ("call",), ("call",), ("check",))
    assert h.to_act == 1  # small blind first postflop


def test_dealing_order():
    # one card at a time, starting left of the button, round robin twice; then flop, turn, river; no burns
    h = new_hand([1000, 1000, 1000], button=0, sb=10, bb=20,
                 deck=deck("Ac Kc Qc Ad Kd Qd 2h 3h 4h 5h 6h"))
    assert h.hole[1] == parse_many("Ac Ad")
    assert h.hole[2] == parse_many("Kc Kd")
    assert h.hole[0] == parse_many("Qc Qd")
    play(h, ("call",), ("call",), ("check",))
    assert h.board == parse_many("2h 3h 4h")


def test_busted_seats_are_skipped():
    h = new_hand([1000, 0, 1000, 1000], button=0, sb=10, bb=20, deck=deck())
    assert h.hole[1] is None
    assert h.stacks == [1000, 0, 990, 980]


# ---------- legal actions ----------

def test_fold_is_allowed_when_check_is_free():
    h = new_hand([1000, 1000], button=0, sb=10, bb=20, deck=deck())
    play(h, ("call",))
    lg = legal(h)
    assert lg.can_check and lg.can_fold
    act(h, 1, "fold")
    assert h.finished and h.stacks == [1020, 980]


def test_min_raise_follows_last_raise_size():
    h = new_hand([1000, 1000, 1000], button=0, sb=10, bb=20, deck=deck())
    lg = legal(h)
    assert lg.call_amount == 20 and lg.min_raise_to == 40 and lg.max_raise_to == 1000
    act(h, 0, "raise", 60)  # a raise of 40
    lg = legal(h)
    assert lg.min_raise_to == 100  # next raise must be at least another 40
    with pytest.raises(IllegalAction):
        act(h, 1, "raise", 90)


def test_short_all_in_does_not_reopen_betting():
    # button seat 0 has only 70. UTG (seat 3) raises to 60, the button shoves 70 (a short raise of 10),
    # SB folds, BB calls 70. Back to seat 3, who already acted: call 10 or fold, no re-raise.
    h = new_hand([70, 1000, 1000, 1000], button=0, sb=10, bb=20, deck=deck())
    assert h.to_act == 3
    act(h, 3, "raise", 60)
    act(h, 0, "raise", 70)
    act(h, 1, "fold")
    act(h, 2, "call")
    lg = legal(h)
    assert h.to_act == 3
    assert lg.call_amount == 10
    assert lg.min_raise_to is None and lg.max_raise_to is None


def test_wrong_seat_and_bad_actions_raise():
    h = new_hand([1000, 1000], button=0, sb=10, bb=20, deck=deck())
    with pytest.raises(IllegalAction):
        act(h, 1, "call")
    with pytest.raises(IllegalAction):
        act(h, 0, "check")  # owes 10
    with pytest.raises(IllegalAction):
        act(h, 0, "raise", 5000)


# ---------- money ----------

def test_uncalled_bet_is_returned():
    # heads-up, button 0. Dealing starts left of the button: seat1 Ac, seat0 Kc, seat1 Ad, seat0 Kd
    h = new_hand([1000, 300], button=0, sb=10, bb=20, deck=deck("Ac Kc Ad Kd 2h 7s 9d Jc 3s"))
    act(h, 0, "raise", 1000)
    act(h, 1, "call")  # all in for 300
    assert h.finished
    assert h.stacks == [700, 600]  # 700 uncalled comes back; aces win the 600 pot


def test_three_way_side_pots_exact():
    # button 0; deal order seat1, seat2, seat0, seat1, seat2, seat0 -> s1 KK, s2 22, s0 AA
    d = deck("Kc 2c Ac Kd 2d Ad 3h 8s 9d Js 4c")
    h = new_hand([100, 300, 1000], button=0, sb=10, bb=20, deck=d)
    act(h, 0, "raise", 100)
    act(h, 1, "raise", 300)
    act(h, 2, "call")
    assert h.finished
    # main pot 300 -> seat0 (aces); side pot 400 between seat1 and seat2 -> seat1 (kings); seat2 keeps 700
    assert h.stacks == [300, 400, 700]


def test_split_pot_odd_chip_goes_left_of_button():
    # both players play the board's straight; pot is odd because of a dead small blind from a folded seat
    d = deck("2c 2d 3c 3d 4c 4d Th Js Qd Kc Ah")
    h = new_hand([1000, 1000, 1000], button=0, sb=5, bb=10, deck=d)  # SB 5, BB 10
    act(h, 0, "call")
    act(h, 1, "fold")  # dead 5 in the pot
    act(h, 2, "check")
    while not h.finished:
        act(h, h.to_act, "check")
    # pot 25 split between seat 2 and seat 0: the odd chip goes to the first winner left of the button (seat 2)
    assert h.stacks[2] - 990 == 13 and h.stacks[0] - 990 == 12


# ---------- property: chips never appear or vanish ----------

def random_play(seed):
    rng = random.Random(seed)
    n = rng.randint(2, 6)
    stacks = [rng.choice([0, rng.randint(1, 3000)]) if i else rng.randint(1, 3000) for i in range(n)]
    if sum(1 for s in stacks if s) < 2:
        stacks[1] = rng.randint(1, 3000)
    total = sum(stacks)
    d = list(range(52))
    rng.shuffle(d)
    button = rng.choice([i for i, s in enumerate(stacks) if s])
    h = new_hand(stacks, button=button, sb=10, bb=20, deck=d)
    steps = 0
    while not h.finished:
        lg = legal(h)
        opts = ["fold", "call"] + (["check"] if lg.can_check else []) + (["raise"] if lg.min_raise_to else [])
        kind = rng.choice(opts)
        if kind == "raise":
            act(h, h.to_act, "raise", rng.randint(lg.min_raise_to, lg.max_raise_to))
        else:
            act(h, h.to_act, kind)
        steps += 1
        assert steps < 200
        assert all(s >= 0 for s in h.stacks)
    assert sum(h.stacks) == total, f"seed {seed}: chips not conserved"


@pytest.mark.parametrize("seed", range(3000))
def test_chip_conservation(seed):
    random_play(seed)
