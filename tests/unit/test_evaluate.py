"""rank7 against a slow, independent brute force over every five-card subset."""
import itertools
import random
from collections import Counter

import pytest

from einkpoker.poker.cards import fmt, full_deck, fmt_many, parse, parse_many
from einkpoker.poker.evaluate import category, describe, rank7


def ref5(cards):
    ranks = sorted((c >> 2 for c in cards), reverse=True)
    flush = len({c & 3 for c in cards}) == 1
    uniq = sorted(set(ranks), reverse=True)
    straight = None
    if len(uniq) == 5 and uniq[0] - uniq[4] == 4:
        straight = uniq[0]
    elif uniq == [12, 3, 2, 1, 0]:
        straight = 3
    groups = sorted(Counter(ranks).items(), key=lambda kv: (kv[1], kv[0]), reverse=True)
    shape = [n for _, n in groups]
    order = [r for r, _ in groups]
    if straight is not None and flush:
        return (8, straight)
    if shape == [4, 1]:
        return (7, *order)
    if shape == [3, 2]:
        return (6, *order)
    if flush:
        return (5, *ranks)
    if straight is not None:
        return (4, straight)
    if shape == [3, 1, 1]:
        return (3, *order)
    if shape == [2, 2, 1]:
        return (2, *order)
    if shape == [2, 1, 1, 1]:
        return (1, *order)
    return (0, *ranks)


def ref(cards):
    return max(ref5(c) for c in itertools.combinations(cards, 5))


@pytest.mark.parametrize("n", [5, 6, 7])
def test_matches_brute_force(n):
    rng = random.Random(n)
    for _ in range(4000):
        cards = rng.sample(range(52), n)
        assert rank7(cards) == ref(cards), fmt_many(cards)


def test_every_category_is_reached_and_ordered():
    rng = random.Random(3)
    seen = {}
    for _ in range(60000):
        r = rank7(rng.sample(range(52), 7))
        seen.setdefault(r[0], r)
    assert sorted(seen) == list(range(9))


def test_wheel_straight_flush_and_steel_wheel_below_six_high():
    assert rank7(parse_many("Ah 2h 3h 4h 5h Kc Kd")) == (8, 3)
    assert rank7(parse_many("Ah 2h 3h 4h 5h 6h Kd")) == (8, 4)
    assert rank7(parse_many("Ac 2d 3h 4s 5c 6d 7h")) == (4, 5)


def test_two_trips_make_a_full_house_and_three_pairs_use_best_kicker():
    assert rank7(parse_many("9c 9d 9h 4s 4c 4d Ah")) == (6, 7, 2)
    assert rank7(parse_many("9c 9d 4h 4s 3c 3d 2h")) == (2, 7, 2, 1)
    assert rank7(parse_many("9c 9d 4h 4s Kc Kd 2h")) == (2, 11, 7, 2)


@pytest.mark.parametrize("hand,text", [
    ("Ah Kd 9c 9s 5h 4d 2c", "pair of nines, ace kicker"),
    ("9c 9d Kh Qs 2c 3d 7h", "pair of nines, king kicker"),
    ("Ah Kh Qh Jh Th 2c 3d", "royal flush"),
    ("9h 8h 7h 6h 5h 2c 3d", "straight flush, nine high"),
    ("9c 9d 9h 9s 2c 3d Kh", "four nines, king kicker"),
    ("9c 9d 9h Ks Kc 3d 4h", "full house, nines full of kings"),
    ("Ah 9h 7h 4h 2h Kc Qd", "flush, A-9-7-4-2"),
    ("Ac 2d 3h 4s 5c Kd Qh", "straight, five high"),
    ("6c 6d 6h Ks 2c 3d 9h", "three sixes, king kicker"),
    ("9c 9d Kh Ks 2c 3d 7h", "two pair, kings and nines, seven kicker"),
    ("9c 8d Kh Qs 2c 3d 6h", "king high, queen kicker"),
])
def test_describe(hand, text):
    r = rank7(parse_many(hand))
    assert describe(r) == text
    assert category(r) in text or category(r) in ("quads", "trips", "high card", "straight flush")


def test_card_text():
    assert fmt(parse("Td")) == "Td" and parse("10d") == parse("Td") and parse("ah") == parse("Ah")
    assert full_deck() == list(range(52))
    for bad in ("", "A", "1h", "Ax", "Ahh"):
        with pytest.raises(ValueError):
            parse(bad)
    with pytest.raises(ValueError):
        fmt(52)
