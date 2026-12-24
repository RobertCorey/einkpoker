"""Sealed bids (goofspiel) for two: the rules and the bots. Pure, like `poker/`: no web, db, time or global random.

Each player holds ace to king, worth 1 to 13. A prize from another suit is turned up, both bid one card in secret, and
the higher bid takes the prize's points; both cards are then spent. Equal bids take nothing, and the points ride on the
next prize. With `sly`, an ace beats a king.

A bot chooses from what you can both see: the prize, the cards each of you has left, and how you've bid so far. It
commits before you bid, and `decide` is never given your choice.
"""
from __future__ import annotations

TOP = 13
RANKS = " A23456789TJQK"


def beats(a: int, b: int, sly: bool) -> bool:
    """Whether bid `a` takes the prize from bid `b`."""
    if sly and {a, b} == {1, TOP}:
        return a == 1
    return a > b


def nearest(cards, target) -> int:
    """The card closest to `target`, the lower of two."""
    return min(cards, key=lambda c: (abs(c - target), c))


def plodder(own, prize: int, lost_last: bool, rng) -> int:
    """Bids about what the prize is worth, and too much right after losing one."""
    return nearest(own, prize + (2 if lost_last else rng.choice((0, 0, 1))))


def reader(own, theirs, prize: int, worth: int, seen, sly: bool, rng) -> int:
    """Expects you to bid over or under the prize the way you have before (`seen`: [prize, your bid], oldest first), and
    weighs each card's chance of winning against what it would be worth later."""
    weight = dict.fromkeys(theirs, 0.15)
    for lean in (0, 1, 1, 2):  # how people start, before there's anything to go on
        weight[nearest(theirs, prize + lean)] += 1
    for i, (p, bid) in enumerate(seen):
        weight[nearest(theirs, prize + bid - p)] += 2 + i / 3
    total = sum(weight.values())

    def value(card):
        win = sum(w for c, w in weight.items() if beats(card, c, sly)) / total
        tie = weight.get(card, 0) / total
        return (win + 0.45 * tie) * worth * 2 - card * 1.05 + rng.random() * 6
    return max(own, key=value)


def manner(own, bid: int) -> str:
    """How high `bid` is among the cards it was chosen from: "high" or "low" for the top or bottom third, else ""."""
    if len(own) < 3:
        return ""
    under = sum(1 for c in own if c < bid) / (len(own) - 1)
    return "high" if under >= 2 / 3 else "low" if under <= 1 / 3 else ""
