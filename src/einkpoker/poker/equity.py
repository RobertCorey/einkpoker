"""Monte Carlo equity against opponents' ranges. Pure: randomness comes from the `rng` passed in.

An opponent is described by `Range(top, aggression, bluff)`:
- `top`: their preflop range as a percentile (0.25 = the top 25% of hands, see ranges.py),
- `aggression`: how many bets or raises they made after the flop,
- `bluff`: the chance a hand that missed the board would still have bet, per bet.
A sampled hand that doesn't pair the board or hold a draw is kept with probability `bluff ** aggression`, so
someone who bet the flop and the turn is mostly holding something.
"""
from typing import NamedTuple

from .evaluate import rank7
from .ranges import COMBOS, N_COMBOS


class Range(NamedTuple):
    top: float = 1.0
    aggression: int = 0
    bluff: float = 0.35


def _board_category(board):
    """Category of the board alone, comparable with rank7()[0] for the pair-type categories."""
    if len(board) >= 5:
        return rank7(board)[0]
    counts = {}
    for c in board:
        counts[c >> 2] = counts.get(c >> 2, 0) + 1
    m = max(counts.values(), default=0)
    pairs = sum(1 for v in counts.values() if v == 2)
    if m == 4:
        return 7
    if m == 3:
        return 3
    if pairs >= 2:
        return 2
    return 1 if pairs else 0


def hits(a, b, board, board_cat=None):
    """True if hole cards a, b improve on the board (a pair or better that uses them) or hold a flush draw."""
    if board_cat is None:
        board_cat = _board_category(board)
    if rank7([a, b, *board])[0] > board_cat:
        return True
    if len(board) < 5:
        for s in {a & 3, b & 3}:
            if sum(1 for c in board if c & 3 == s) + (a & 3 == s) + (b & 3 == s) >= 4:
                return True
    return False


def equity(hole, board, opponents, rng, iters=150):
    """Share of the pot `hole` wins (ties split) against `opponents` (a list of Range) over `iters` deals."""
    dead = set(hole) | set(board)
    deck = [c for c in range(52) if c not in dead]
    nd = len(deck)
    need = 5 - len(board)
    board_cat = _board_category(board) if len(board) >= 3 else 0
    specs = []
    for o in opponents:
        n = max(1, min(N_COMBOS, int(o.top * N_COMBOS + 0.5)))
        keep = o.bluff ** o.aggression if (o.aggression and len(board) >= 3) else 1.0
        specs.append((n, keep))
    rnd = rng.random
    total = 0.0
    for _ in range(iters):
        used = set(dead)
        hands = []
        for n, keep in specs:
            for _try in range(40):
                a, b = COMBOS[int(rnd() * n)]
                if a in used or b in used:
                    continue
                if keep < 1.0 and rnd() > keep and not hits(a, b, board, board_cat):
                    continue
                break
            else:  # range exhausted by dead cards: any two will do
                while True:
                    a, b = deck[int(rnd() * nd)], deck[int(rnd() * nd)]
                    if a != b and a not in used and b not in used:
                        break
            used.add(a)
            used.add(b)
            hands.append((a, b))
        full = list(board)
        for _k in range(need):
            while True:
                c = deck[int(rnd() * nd)]
                if c not in used:
                    break
            used.add(c)
            full.append(c)
        mine = rank7(hole + full)
        best, ties = None, 0
        for a, b in hands:
            r = rank7([a, b, *full])
            if best is None or r > best:
                best, ties = r, 1
            elif r == best:
                ties += 1
        if mine > best:
            total += 1.0
        elif mine == best:
            total += 1.0 / (ties + 1)
    return total / iters
