"""Preflop hand strength: the Chen formula turned into a percentile over all 1,326 two-card combos.

`pct(a, b)` is the fraction of combos at least as strong as this one, so AA is 6/1326 (about 0.005) and the worst
hand is 1.0. "Top 20%" means `pct <= 0.20`. `COMBOS` lists every combo strongest first, so the first
`int(p * 1326)` entries are a top-p range (used to sample opponents' hands).
"""

N_COMBOS = 1326


def chen(r1, r2, suited):
    """Chen score for ranks 0 (deuce) .. 12 (ace), unrounded so ties break more finely."""
    hi, lo = max(r1, r2), min(r1, r2)
    top = {12: 10.0, 11: 8.0, 10: 7.0, 9: 6.0}
    score = top.get(hi, (hi + 2) / 2.0)
    if hi == lo:
        return max(score * 2, 5.0)
    if suited:
        score += 2
    gap = hi - lo - 1
    score -= (0, 1, 2, 4)[gap] if gap < 4 else 5
    if gap <= 1 and hi < 10:  # both below a queen
        score += 1
    return score


def _class_key(r1, r2, suited):
    hi, lo = max(r1, r2), min(r1, r2)
    # stronger first: Chen score, then high card, then low card, then suited
    return (-chen(hi, lo, suited), -hi, -lo, not suited)


def _build():
    classes = {}
    for a in range(52):
        for b in range(a + 1, 52):
            ra, rb = a >> 2, b >> 2
            k = _class_key(ra, rb, (a & 3) == (b & 3) and ra != rb)
            classes.setdefault(k, []).append((a, b))
    combos, table = [], [1.0] * (52 * 52)
    for k in sorted(classes):
        combos.extend(classes[k])
        p = len(combos) / N_COMBOS
        for a, b in classes[k]:
            table[a * 52 + b] = table[b * 52 + a] = p
    return combos, table


COMBOS, _PCT = _build()


def pct(a, b):
    """Percentile of the hole cards a, b (ints): 0.0045 for aces ... 1.0 for the weakest hand."""
    return _PCT[a * 52 + b]
