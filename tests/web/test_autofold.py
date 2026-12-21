"""Auto-fold by style (rob, 2026-12-21): Off, Nit, Tight, Regular, Loose. Before the flop your hand is folded only
where that style's preflop code (bots.preflop_folds, the bots' own ranges) would fold it in this exact spot."""
import random

import pytest

from einkpoker.poker import bots, engine
from einkpoker.poker.cards import parse_many
from einkpoker.web import tableview as tv

KINDS = {"f": "fold", "c": "call", "k": "check", "r": "raise"}
STYLES = [k for k in tv.AUTOFOLD_KEYS if k != "off"]
DEEP = [2000] * 6  # 100bb at 10/20


def spot(cards, button, acts="", stacks=DEEP, sb=10, bb=20):
    """The hand at your (seat 0's) decision after `acts` ("r 50 f c": raise to 50, fold, call), holding `cards`."""
    h = engine.new_hand(list(stacks), button, sb, bb, list(range(52)))
    mine = parse_many(cards)
    h.hole = [tuple(mine) if s == 0 else tuple(c) for s, c in enumerate(h.hole)]
    toks = acts.split()
    while toks:
        k = KINDS[toks.pop(0)]
        to = int(toks.pop(0)) if k == "raise" else None
        engine.act(h, h.to_act, k, to)
    assert h.to_act == 0 and not h.finished
    return h


def folds(h, key, mode="cash"):
    return tv.should_autofold(h, key, random.Random(1), None, mode)


# Seat 0 by position, 6-max: the button is on seat 3 for UTG (4 SB, 5 BB), on seat 0 for the button.
UTG = 3
BTN = 0


def test_seven_deuce_is_folded_under_the_gun_by_nit():
    assert folds(spot("7c 2d", UTG), "nit")


def test_off_never_folds():
    assert not folds(spot("7c 2d", UTG), "off")


def test_aces_are_never_folded_anywhere():
    """Random spots, every style, both modes: deep, short, facing opens, 3-bets and all-ins."""
    rng = random.Random(5)
    checked = 0
    for _ in range(400):
        n = rng.choice([2, 3, 6, 6])
        bb = 20
        stacks = [rng.choice([rng.randint(3, 15), rng.randint(15, 60), rng.randint(60, 250)]) * bb for _ in range(n)]
        h = engine.new_hand(stacks, rng.randrange(n), bb // 2, bb, list(range(52)))
        h.hole = [tuple(parse_many("Ah As")) if s == 0 else c for s, c in enumerate(h.hole)]
        while not h.finished and h.street == "preflop" and h.to_act != 0:
            lg = engine.legal(h)
            r = rng.random()
            if lg.min_raise_to is not None and r < 0.35:
                engine.act(h, h.to_act, "raise", rng.choice([lg.min_raise_to, lg.max_raise_to]))
            elif r < 0.7:
                engine.act(h, h.to_act, "call")
            else:
                engine.act(h, h.to_act, "fold")
        if h.finished or h.street != "preflop":
            continue
        for key in STYLES:
            for mode in ("sng", "cash"):
                assert not tv.should_autofold(h, key, rng, None, mode), (key, mode, h.log)
        checked += 1
    assert checked > 150


def test_a_hand_folded_under_the_gun_is_played_on_the_button():
    h_utg, h_btn = spot("Ah 9d", UTG), spot("Ah 9d", BTN, "f f f")
    assert folds(h_utg, "tight") and not folds(h_btn, "tight")


def test_a_hand_folded_facing_a_three_bet_is_played_unopened():
    unopened = spot("Ah 9d", BTN, "f f f")
    three_bet = spot("Ah 9d", BTN, "r 50 f r 160")  # UTG opens 2.5bb, CO 3-bets to 8bb
    assert not folds(unopened, "tight") and folds(three_bet, "tight")


def test_heads_up_widens():
    six_max = spot("Kh 9d", BTN, "f f f")
    heads_up = spot("Kh 9d", 0, stacks=[2000, 2000])  # heads-up the button is the small blind and acts first
    assert folds(six_max, "tight") and not folds(heads_up, "tight")


def test_styles_get_looser_in_order():
    """Across random spots, Loose folds a subset of what Regular folds, and so on up to Nit."""
    rng = random.Random(11)
    count = {k: 0 for k in STYLES}
    for _ in range(600):
        cards = rng.sample(range(52), 2)
        h = engine.new_hand(DEEP, rng.randrange(6), 10, 20, list(range(52)))
        h.hole = [tuple(cards) if s == 0 else c for s, c in enumerate(h.hole)]
        while not h.finished and h.to_act != 0:
            engine.act(h, h.to_act, "fold")
        if h.finished:
            continue
        for k in STYLES:
            count[k] += folds(h, k)
    assert count["nit"] > count["tight"] > count["regular"] > count["loose"] > 0


def test_never_a_free_check_and_never_after_the_flop():
    bb_limped = spot("7c 2d", 4, "c f f f c")  # seat 0 is the big blind; UTG limps, the SB completes
    assert engine.legal(bb_limped).can_check and not any(folds(bb_limped, k) for k in STYLES)
    h = bb_limped
    engine.act(h, 0, "check")  # the flop: the SB bets into you
    assert h.street == "flop"
    engine.act(h, h.to_act, "raise", 40)
    assert h.street == "flop" and not engine.legal(h).can_check
    assert not any(folds(h, k) for k in STYLES)


def test_never_once_you_have_put_chips_in():
    """You limp the button with a hand Tight wouldn't play, the big blind raises: that decision is yours."""
    h = spot("7c 2d", BTN, "f f f")
    assert folds(h, "tight")
    engine.act(h, 0, "call")
    engine.act(h, h.to_act, "call")  # the small blind completes
    engine.act(h, h.to_act, "raise", 100)
    while h.to_act != 0:
        engine.act(h, h.to_act, "fold")
    assert h.street == "preflop" and not any(folds(h, k) for k in STYLES)


def test_short_stacks_play_push_fold():
    """At 4bb under the gun the style shoves or folds: a hand it would fold deep is a shove short."""
    short = [80] * 6
    assert not folds(spot("Ah 5d", UTG, stacks=short), "tight")
    assert folds(spot("Ah 5d", UTG), "tight")


def test_preflop_folds_matches_decide_where_decide_folds():
    """preflop_folds is decide()'s preflop code: wherever a bot without 3-bet bluffs folds, it says fold."""
    rng = random.Random(3)
    agree = 0
    for _ in range(300):
        n = rng.choice([2, 6])
        h = engine.new_hand([rng.randint(30, 200) * 20 for _ in range(n)], rng.randrange(n), 10, 20,
                            rng.sample(range(52), 52))
        while not h.finished and h.street == "preflop":
            s = h.to_act
            style = rng.choice(sorted(bots.STYLES))
            P = dict(bots.STYLES[style], bluff3=0.0)
            kind, to = bots.decide(h, s, P, random.Random(7), None, "cash")
            if not engine.legal(h).can_check:
                assert bots.preflop_folds(h, s, P, random.Random(7), None, "cash") == (kind == "fold")
                agree += 1
            engine.act(h, s, kind, to)
    assert agree > 300


@pytest.mark.parametrize("old,new", [(0, "off"), (10, "loose"), (40, "loose"), (70, "loose"), ("nit", "nit"),
                                     ("tight", "tight"), (33, "loose"), ("junk", "off"), (None, "off"),
                                     (True, "off")])
def test_old_percent_settings_move_to_the_nearest_style(old, new):
    """Every old "fold the worst N%" step (10-70%) folded fewer hands than even Loose does (about 70%), so the
    nearest style is Loose for all of them."""
    assert tv.autofold_key(old) == new


def test_saved_percent_reads_as_a_style(tmp_path):
    from einkpoker.store import Store
    s = Store(f"{tmp_path}/x.sqlite3")
    aid = s.create_account("x")
    s.save_game(aid, tv.PREFS_KIND, {"autofold": 70})
    assert tv.autofold_style(s, aid) == "loose"
    tv.set_autofold(s, aid, "nit")
    assert tv.autofold_style(s, aid) == "nit"
    tv.set_autofold(s, aid, 50)  # not a style: ignored
    assert tv.autofold_style(s, aid) == "nit"
    s.close()
