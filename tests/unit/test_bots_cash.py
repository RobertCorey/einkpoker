"""Bots at a cash table (mode="cash"): no ICM premium, and the field still punishes lazy strategies.

The slow test plays a 6-max 100bb cash table, blinds 1/2, against the default bot styles. Bots stand up and are
replaced (with 100bb and a wiped memory, as cash.py does) when they bust, drop below 40bb or pass 250bb; the hero
starts every hand with 100bb, so the result is a plain sum of hand results, reported as bb/100.
"""
import random

import pytest

from einkpoker.poker import bots, sim
from einkpoker.poker.engine import act, legal, new_hand
from tests.unit.test_bots import deck_with

BB = 2
BUYIN = 100 * BB
HANDS = 3000


def shove_any_two(h, seat, lg, rng, memory):
    if lg.max_raise_to is not None:
        return ("raise", lg.max_raise_to)
    return ("call", None)


def fold_everything(h, seat, lg, rng, memory):
    return ("check", None) if lg.can_check else ("fold", None)


def tag_bot(h, seat, lg, rng, memory):
    return bots.decide(h, seat, "tag", rng, memory, mode="cash")


def play_cash(hero, hands=HANDS, seed=0, n=6):
    """The hero's result in bb/100 over `hands` hands of a 6-max 100bb cash table against the default bots."""
    rng = random.Random(seed)
    styles = {s: sim.DEFAULT_STYLES[(s - 1) % len(sim.DEFAULT_STYLES)] for s in range(1, n)}
    memory = bots.new_memory()
    stacks = [BUYIN] * n
    button = rng.randrange(n)
    net = 0
    for i in range(hands):
        stacks[0] = BUYIN
        for s in range(1, n):
            if not 40 * BB <= stacks[s] <= 250 * BB:
                stacks[s] = BUYIN
                memory.pop(str(s), None)
        if i:
            button = sim.next_button(stacks, button)
        deck = list(range(52))
        rng.shuffle(deck)
        h = new_hand(stacks, button, BB // 2, BB, deck)
        while not h.finished:
            if h.to_act == 0:
                act(h, 0, *hero(h, 0, legal(h), rng, memory))
            else:
                sim.bot_turns(h, styles, rng, memory, mode="cash")
        bots.observe(memory, h)
        net += h.stacks[0] - BUYIN
        stacks = list(h.stacks)
    return net / BB / hands * 100


def test_cash_mode_has_no_icm_premium():
    """Three players left (an SNG bubble), the button shoves for our stack: the cash bot calls wider."""
    holes = ["9h 9d", "Ac Kd", "Qs Js", "2c 2d", "8s 7s", "Th 6h", "Ad 5d", "Kh Ts"]
    calls = {"sng": 0, "cash": 0}
    for mode in calls:
        for k, hole in enumerate(holes):
            for seed in range(6):
                # dealing order: the small blind (seat 1), the big blind (seat 2), the button (seat 0)
                h = new_hand([1500] * 3, 0, 50, 100, deck_with(["5c 4h", hole, "Jc Td"], seed=seed))
                act(h, 0, "raise", 1500)
                act(h, 1, "fold")
                kind, _ = bots.decide(h, 2, "tag", random.Random(k * 10 + seed), {}, mode=mode)
                calls[mode] += kind == "call"
    assert calls["cash"] > calls["sng"]


def test_unknown_mode_is_refused():
    h = new_hand([200] * 3, 0, 1, 2, list(range(52)))
    with pytest.raises(ValueError):
        bots.decide(h, h.to_act, "tag", random.Random(0), mode="mtt")


def test_bot_turns_passes_the_mode(monkeypatch):
    seen = []
    real = bots.decide

    def spy(h, seat, style, rng, memory=None, mode="sng"):
        seen.append(mode)
        return real(h, seat, style, rng, memory, mode)
    monkeypatch.setattr(bots, "decide", spy)
    h = new_hand([200] * 6, 0, 1, 2, list(range(52)))
    sim.bot_turns(h, {s: "tag" for s in range(1, 6)}, random.Random(0), {}, mode="cash")
    sim.bot_turns(new_hand([200] * 6, 0, 1, 2, list(range(52))), {s: "tag" for s in range(1, 6)},
                  random.Random(0))
    assert "cash" in seen and seen[-1] == "sng"


def test_cash_sim_runs():
    assert -1000 < play_cash(tag_bot, hands=30) < 1000


@pytest.mark.slow
def test_cash_bots_punish_lazy_strategies():
    shove = play_cash(shove_any_two)
    fold = play_cash(fold_everything)
    tag = play_cash(tag_bot)
    print(f"cash bb/100 over {HANDS} hands: shove-any-two {shove:+.1f}, fold-everything {fold:+.1f}, "
          f"tag {tag:+.1f}")
    assert shove < -500  # loses heavily (about -1,600 bb/100: the bots call it down with good hands)
    assert -30 < fold < -20  # its blinds: 1.5bb a round of six is 25bb/100, less any walks
    # A tag-style hero is about break-even against this field (seeds 0-3: +6, +15, -2, -25 bb/100; one run of
    # 3,000 hands is +-18 bb/100 of noise), so only its gap to shoving is pinned.
    assert tag > shove + 500
