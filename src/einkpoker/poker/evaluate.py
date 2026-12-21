"""Hand evaluation for 5, 6 or 7 cards.

rank7(cards) returns a tuple whose first item is the category index (0 = high card ... 8 = straight flush) followed
by the ranks that decide ties, so bigger tuples are better hands:

    straight flush (8, high)        quads (7, quad, kicker)        full house (6, trips, pair)
    flush (5, r1, r2, r3, r4, r5)   straight (4, high)             trips (3, trips, k1, k2)
    two pair (2, high, low, kicker) pair (1, pair, k1, k2, k3)     high card (0, r1, r2, r3, r4, r5)

Ranks are 0 = deuce ... 12 = ace; a wheel (A-2-3-4-5) is a straight with high card 3 (the five).

Speed: each card maps to one int that packs a base-5 rank-count key (low 32 bits) and 3-bit suit counts (above).
Summing those gives both at once. Results are memoised per rank multiset and per flush-suit bitmask, so the tables
fill themselves (at most ~75k + 8k entries) and every repeat is a couple of dict lookups.
"""
from .cards import RANKS


CATEGORIES = ("high card", "pair", "two pair", "trips", "straight", "flush", "full house", "quads",
              "straight flush")

_LOW = (1 << 32) - 1
_KEY = [5 ** (c >> 2) + (1 << (32 + 3 * (c & 3))) for c in range(52)]


def _flush_suit(s):
    for suit in range(4):
        if (s >> (3 * suit)) & 7 >= 5:
            return suit
    return -1


_FLUSH_SUIT = [_flush_suit(s) for s in range(1 << 12)]


def _straight_high(mask):
    for high in range(12, 3, -1):
        m = 0b11111 << (high - 4)
        if mask & m == m:
            return high
    if mask & 0x100F == 0x100F:  # A 2 3 4 5
        return 3
    return None


def _top(mask, n):
    out = []
    r = 12
    while len(out) < n:
        if mask >> r & 1:
            out.append(r)
        r -= 1
    return out


def _eval_flush(mask):
    high = _straight_high(mask)
    if high is not None:
        return (8, high)
    return (5, *_top(mask, 5))


def _eval_counts(key):
    counts = []
    for _ in range(13):
        counts.append(key % 5)
        key //= 5
    quads, trips, pairs, singles = [], [], [], []
    for r in range(12, -1, -1):
        c = counts[r]
        if c == 4:
            quads.append(r)
        elif c == 3:
            trips.append(r)
        elif c == 2:
            pairs.append(r)
        elif c == 1:
            singles.append(r)
    if quads:
        q = quads[0]
        rest = [r for r in range(12, -1, -1) if counts[r] and r != q]
        return (7, q, rest[0])
    if trips and (len(trips) > 1 or pairs):
        return (6, trips[0], max(trips[1:] + pairs))
    mask = 0
    for r in range(13):
        if counts[r]:
            mask |= 1 << r
    high = _straight_high(mask)
    if high is not None:
        return (4, high)
    if trips:
        return (3, trips[0], *singles[:2])
    if len(pairs) >= 2:
        kick = max(pairs[2:] + singles)
        return (2, pairs[0], pairs[1], kick)
    if pairs:
        return (1, pairs[0], *singles[:3])
    return (0, *singles[:5])


_NOFLUSH = {}
_FLUSH = {}


def rank7(cards):
    """Best five of 5, 6 or 7 distinct cards (ints), as a comparable tuple. Bigger is better."""
    k = sum(map(_KEY.__getitem__, cards))
    suit = _FLUSH_SUIT[k >> 32]
    if suit < 0:
        k &= _LOW
        v = _NOFLUSH.get(k)
        if v is None:
            v = _NOFLUSH[k] = _eval_counts(k)
        return v
    m = 0
    for c in cards:
        if c & 3 == suit:
            m |= 1 << (c >> 2)
    v = _FLUSH.get(m)
    if v is None:
        v = _FLUSH[m] = _eval_flush(m)
    return v


def category(rank):
    """'high card', 'pair', ... 'straight flush'."""
    return CATEGORIES[rank[0]]


_NAMES = ("two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "jack", "queen", "king", "ace")
_PLURALS = ("twos", "threes", "fours", "fives", "sixes", "sevens", "eights", "nines", "tens", "jacks", "queens",
            "kings", "aces")


def describe(rank):
    """Plain English for hand histories, e.g. 'pair of nines, king kicker'. Flushes list all five ranks
    ('flush, A-J-9-6-3') so two flushes can be told apart."""
    cat, r = rank[0], rank[1:]
    n, p = _NAMES, _PLURALS
    if cat == 8:
        return "royal flush" if r[0] == 12 else f"straight flush, {n[r[0]]} high"
    if cat == 7:
        return f"four {p[r[0]]}, {n[r[1]]} kicker"
    if cat == 6:
        return f"full house, {p[r[0]]} full of {p[r[1]]}"
    if cat == 5:
        return "flush, " + "-".join(RANKS[x] for x in r)
    if cat == 4:
        return f"straight, {n[r[0]]} high"
    if cat == 3:
        return f"three {p[r[0]]}, {n[r[1]]} kicker"
    if cat == 2:
        return f"two pair, {p[r[0]]} and {p[r[1]]}, {n[r[2]]} kicker"
    if cat == 1:
        return f"pair of {p[r[0]]}, {n[r[1]]} kicker"
    return f"{n[r[0]]} high, {n[r[1]]} kicker"
