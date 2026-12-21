"""Cards as ints 0..51: rank = c >> 2 (0 = deuce ... 12 = ace), suit = c & 3 in the order "cdhs".

Text is always letters ("Ah", "Td"), never suit symbols.
"""

RANKS = "23456789TJQKA"
SUITS = "cdhs"


def parse(text):
    """'Ah' -> 50. Accepts upper or lower case; '10' is accepted for a ten."""
    t = text.strip()
    if t[:2] == "10":
        t = "T" + t[2:]
    if len(t) != 2:
        raise ValueError(f"not a card: {text!r}")
    r = RANKS.find(t[0].upper())
    s = SUITS.find(t[1].lower())
    if r < 0 or s < 0:
        raise ValueError(f"not a card: {text!r}")
    return r << 2 | s


def fmt(card):
    """50 -> 'Ah'."""
    if not isinstance(card, int) or not 0 <= card < 52:
        raise ValueError(f"not a card: {card!r}")
    return RANKS[card >> 2] + SUITS[card & 3]


def parse_many(text):
    """'Ah Kd' -> [50, 45]."""
    return [parse(t) for t in text.split()]


def fmt_many(cards):
    """[50, 45] -> 'Ah Kd'."""
    return " ".join(fmt(c) for c in cards)


def full_deck():
    """A fresh, unshuffled deck. Shuffle it with your own random.Random or a secrets-based source."""
    return list(range(52))
