"""Liar's dice for two: the rules, the odds and the bots. Pure, like `poker/`: no web, db, time or global random.

Both players roll and hide their dice, then take turns saying how many dice of one number there are among all of
them. Every bid must be higher: one more die, or the same count of a bigger number. Instead of bidding you can doubt
the last bid; then all the dice are shown, and whoever was wrong loses one. With `wild`, a one counts as every
number, and nobody can bid ones.

A bot decides from its own dice, how many you have and the last bid, never from your dice (`decide` isn't given them).
"""
from __future__ import annotations

from math import comb

FACES = 6
# How a bot plays. doubt: it calls a bid it thinks is less likely than this. bluff: how often it bids a number it has
# none of when it could have bid one it holds. believes: it takes your bid as the truth, as if you held all of it.
STYLES = {
    "trusting": {"doubt": 0.08, "bluff": 0.0, "believes": True},
    "swindler": {"doubt": 0.4, "bluff": 0.6, "believes": False},
}


def roll(n: int, rng) -> list[int]:
    return sorted(rng.randint(1, FACES) for _ in range(n))


def count(dice, face: int, wild: bool) -> int:
    """How many of `dice` count as `face`."""
    return sum(1 for d in dice if d == face or (wild and d == 1))


def raises(bid, total: int, wild: bool) -> list[tuple[int, int]]:
    """Every (count, face) you may bid over `bid` (None: the first bid, of one or two dice), lowest first."""
    n0, f0 = bid or (1, 0)
    faces = range(2 if wild else 1, FACES + 1)
    return [(n, f) for n in (n0, n0 + 1) if n <= total for f in faces if n > n0 or f > f0]


def chance(need: int, dice: int, wild: bool) -> float:
    """The chance that `dice` unseen dice hold at least `need` of one number."""
    p = (2 if wild else 1) / FACES
    return sum(comb(dice, k) * p ** k * (1 - p) ** (dice - k) for k in range(max(need, 0), dice + 1))


def decide(own, yours: int, bid, wild: bool, style: str, rng):
    """The bot's move with `own` dice against `yours` hidden ones: a (count, face) to bid, or None to doubt."""
    s = STYLES[style]

    def odds(n, f):
        sure = min(yours, bid[0]) if s["believes"] and bid and f == bid[1] else 0
        return chance(n - count(own, f, wild) - sure, yours - sure, wild)
    opts = [(odds(n, f), n, f) for n, f in raises(bid, len(own) + yours, wild)]
    if not opts:
        return None
    held = [o for o in opts if count(own, o[2], wild)]
    air = [o for o in opts if not count(own, o[2], wild)]
    best = max(held or air)
    if bid and odds(*bid) < s["doubt"] and best[0] < 0.6:
        return None
    if held and air and rng.random() < s["bluff"]:
        top = max(air)[0]
        if top > 0.1:
            best = rng.choice([o for o in air if o[0] == top])
    return best[1], best[2]


def is_bluff(own, bid, wild: bool) -> bool:
    """Whether the bidder holds none of the number they bid."""
    return count(own, bid[1], wild) == 0


def stands(bid, a, b, wild: bool) -> bool:
    return count(a, bid[1], wild) + count(b, bid[1], wild) >= bid[0]
