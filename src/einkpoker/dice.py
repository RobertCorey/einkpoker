"""Liar's dice: the rules, the odds and the bots. Pure, like `poker/`: no web, db, time or global random.

Everybody rolls and hides their dice, then they take turns saying how many dice of one number there are among all of
them. Every bid must be higher: one more die, or the same count of a bigger number. Instead of bidding you can doubt
the last bid; then all the dice are shown, and whoever was wrong loses one. The last player with dice wins. With `wild`,
a one counts as every number, and nobody can bid ones.

A bot decides from its own dice, how many everybody has and the bids so far, never from the others' dice (`decide`
isn't given them).
"""
from __future__ import annotations

from math import comb

FACES = 6
# How a bot plays. doubt: it calls a bid it thinks is less likely than this. bluff: how often it bids a number it has
# none of when it could have bid one it holds. credit: how many of a number it thinks somebody has who has bid it.
# These are one sound way to play, tilted a little for each person: with seats drawn at random, each of the four wins
# between a fifth and a third of the games against the other three (tests/web/test_deck.py). Outside about .33 to .42,
# doubting loses quickly, and so does never bluffing.
STYLES = {
    "trusting": {"doubt": 0.38, "bluff": 0.2, "credit": 1},
    "steady": {"doubt": 0.36, "bluff": 0.25, "credit": 1},
    "doubter": {"doubt": 0.42, "bluff": 0.3, "credit": 1},
    "swindler": {"doubt": 0.33, "bluff": 0.4, "credit": 1},
}


def roll(n: int, rng) -> list[int]:
    return sorted(rng.randint(1, FACES) for _ in range(n))


def count(dice, face: int, wild: bool) -> int:
    """How many of `dice` count as `face`."""
    return sum(1 for d in dice if d == face or (wild and d == 1))


def opening(total: int, wild: bool) -> int:
    """The lowest count anybody opens with: one under what `total` dice hold of a number on average."""
    return max(1, total * (2 if wild else 1) // FACES - 1)


def raises(bid, total: int, wild: bool) -> list[tuple[int, int]]:
    """Every (count, face) you may bid over `bid` (None: the first bid), lowest first."""
    n0, f0 = bid or (opening(total, wild), 0)
    faces = range(2 if wild else 1, FACES + 1)
    return [(n, f) for n in (n0, n0 + 1) if n <= total for f in faces if n > n0 or f > f0]


def chance(need: int, dice: int, wild: bool) -> float:
    """The chance that `dice` unseen dice hold at least `need` of one number."""
    p = (2 if wild else 1) / FACES
    return sum(comb(dice, k) * p ** k * (1 - p) ** (dice - k) for k in range(max(need, 0), dice + 1))


def decide(own, hidden: int, bid, wild: bool, style: str, rng, named=()):
    """The bot's move with `own` dice against `hidden` ones: a (count, face) to bid, or None to doubt. `named` has the
    face of every other player's bids this round, once for each player who bid it."""
    s = STYLES[style]

    def odds(n, f):
        sure = min(hidden, s["credit"] * sum(1 for x in named if x == f))
        return chance(n - count(own, f, wild) - sure, hidden - sure, wild)
    opts = [(odds(n, f), n, f) for n, f in raises(bid, len(own) + hidden, wild)]
    if not opts:
        return None
    held = [o for o in opts if count(own, o[2], wild)]
    air = [o for o in opts if not count(own, o[2], wild)]
    best = max(held or air)
    if bid and odds(*bid) < s["doubt"] and best[0] < 0.6:
        return None
    if rng.random() < s["bluff"]:
        # A bluff is as big as it can be without being mad. A small one is often true by luck, and there'd be no point
        # in catching it.
        air = [o for o in air if o[0] > 0.1]
        if held and air:
            big = max(n for _, n, _ in air)
            best = rng.choice([o for o in air if o[1] == big])
    return best[1], best[2]


def is_bluff(own, bid, wild: bool) -> bool:
    """Whether the bidder holds none of the number they bid."""
    return count(own, bid[1], wild) == 0


def stands(bid, hands, wild: bool) -> bool:
    return sum(count(h, bid[1], wild) for h in hands) >= bid[0]
