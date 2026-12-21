"""bots.decide must behave exactly as it did before auto-fold started reusing its preflop code.

The digest below was recorded from bots.decide before the refactor (2026-12, table-feedback-1). It covers random
2-6 seat hands with random stacks, styles, modes and a growing memory, every street, with a seeded rng per decision.
If a deliberate change to the bots moves it, re-record it and say so in the PR.
"""
import hashlib
import json
import random

from einkpoker.poker import bots, sim
from einkpoker.poker.engine import act, new_hand

STYLES = ("nit", "tag", "station", "lag", "shark", "boss")
GOLDEN = "040b98ba2d43dd60de4f76c7634d2dc030d722c62ee5d97c1195050dcbd54547"


def decisions(n_hands=600, seed=7):
    rng = random.Random(seed)
    memory = bots.new_memory()
    out = []
    for i in range(n_hands):
        seats = rng.randint(2, 6)
        stacks = [rng.choice([60, 300, 800, 4000]) if rng.random() < 0.3 else rng.randint(100, 3000)
                  for _ in range(seats)]
        deck = list(range(52))
        rng.shuffle(deck)
        sb, bb = rng.choice(sim.BLIND_LEVELS[:6])
        h = new_hand(stacks, rng.randrange(seats), sb, bb, deck)
        styles = {s: rng.choice(STYLES) for s in range(seats)}
        mode = "cash" if i % 2 else "sng"
        while not h.finished:
            s = h.to_act
            kind, to = bots.decide(h, s, styles[s], random.Random(rng.random()), memory, mode)
            out.append([i, h.street, s, styles[s], kind, to])
            act(h, s, kind, to)
        bots.observe(memory, h)
    return out


def test_decide_is_unchanged():
    got = hashlib.sha256(json.dumps(decisions()).encode()).hexdigest()
    assert got == GOLDEN
