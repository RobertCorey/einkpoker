"""Sit-and-go simulator and the pieces the web layer reuses (blind schedule, bot turns). Contract: docs/engine-api.md.

Pure: all randomness comes from a `random.Random` seeded by the caller.
"""
import random

from . import bots
from .engine import act, legal, new_hand

# Blinds rise every HANDS_PER_LEVEL hands; after the last listed level they keep doubling.
BLIND_LEVELS = ((10, 20), (15, 30), (25, 50), (50, 100), (75, 150), (100, 200), (150, 300), (200, 400))
HANDS_PER_LEVEL = 10

# Seats 1.. of a default table get these styles in turn.
DEFAULT_STYLES = ("tag", "station", "lag", "shark", "boss")


def blinds(hand_index):
    """(sb, bb) for the hand_index-th hand of a sit-and-go (0-based)."""
    level = hand_index // HANDS_PER_LEVEL
    if level < len(BLIND_LEVELS):
        return BLIND_LEVELS[level]
    sb, bb = BLIND_LEVELS[-1]
    k = 2 ** (level - len(BLIND_LEVELS) + 1)
    return sb * k, bb * k


def next_button(stacks, button):
    """The next seat after `button` that still has chips."""
    n = len(stacks)
    for i in range(1, n + 1):
        s = (button + i) % n
        if stacks[s] > 0:
            return s
    raise ValueError("nobody has chips")


def bot_turns(h, seats_to_styles, rng, memory=None, mode="sng"):
    """Act for bots until it is a non-bot's turn or the hand is over. Returns [(seat, kind, to), ...] taken.

    `seats_to_styles` maps seat -> style name for the bot seats. `memory` (optional, see bots.observe) lets the
    bots adapt to what players did in earlier hands; call bots.observe(memory, h) once each hand finishes.
    `mode` is "sng" (the default) or "cash", passed to bots.decide.
    """
    done = []
    while not h.finished and h.to_act in seats_to_styles:
        s = h.to_act
        kind, to = bots.decide(h, s, seats_to_styles[s], rng, memory, mode)
        act(h, s, kind, to)
        done.append((s, kind, to))
    return done


def play_sng(hero, n_seats=6, start_stack=1500, seed=0, styles=None):
    """Play a whole sit-and-go with `hero` in seat 0 against bots; return the hero's finishing place (1 = won).

    `hero(hand, seat, legal) -> (kind, to)`. `styles` gives the bots' styles for seats 1..n_seats-1 (default:
    DEFAULT_STYLES in turn). The simulation stops as soon as the hero's place is known.
    """
    rng = random.Random(seed)
    if styles is None:
        styles = [DEFAULT_STYLES[i % len(DEFAULT_STYLES)] for i in range(n_seats - 1)]
    if len(styles) != n_seats - 1:
        raise ValueError("need one style per bot seat")
    seat_styles = {s + 1: st for s, st in enumerate(styles)}
    memory = bots.new_memory()
    stacks = [start_stack] * n_seats
    button = rng.randrange(n_seats)
    hand_index = 0
    while True:
        alive = [s for s in range(n_seats) if stacks[s] > 0]
        if stacks[0] == 0:
            raise AssertionError("unreachable")
        if len(alive) == 1:
            return 1
        sb, bb = blinds(hand_index)
        deck = list(range(52))
        rng.shuffle(deck)
        h = new_hand(stacks, button, sb, bb, deck)
        while not h.finished:
            if h.to_act == 0:
                kind, to = hero(h, 0, legal(h))
                act(h, 0, kind, to)
            else:
                bot_turns(h, seat_styles, rng, memory)
        bots.observe(memory, h)
        before = stacks
        stacks = list(h.stacks)
        if stacks[0] == 0:
            # place = 1 + players still alive + those busted this hand who started it with more chips
            out_now = [s for s in alive if stacks[s] == 0 and s != 0]
            better = sum(1 for s in out_now if before[s] > before[0])
            return len([s for s in alive if stacks[s] > 0]) + better + 1
        hand_index += 1
        button = next_button(stacks, button)
