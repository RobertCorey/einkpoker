"""Preset bet and raise sizes for the table's upper button row. Shared by the sit-and-go and the cash tables.

`raise_options(view, legal, bb)` is the one place sizing rules live. It gets what the hero may see
(`engine.public_view`), the legal actions (the view's `legal` dict) and the big blind, and returns
`(label, raise_to)` pairs left to right, as they appear on screen. The rules are docs/research/bet-sizing.md,
section 4: standard no-limit sizes for the situation (opens in big blinds, 3-bets and 4-bets as multiples of the
raise faced, postflop bets as a share of the pot). The row is always in size order, the same on every street: All
in first (furthest from the thumb), then the presets from biggest to smallest, so the smallest is nearest the thumb
(rob, 2026-12-21: "bets should always be in order"). Which presets survive the drop and de-duplicate rules still
goes by the spec's priority (the likeliest size wins a tie).

`raise_to` is a street total. All in is `max_raise_to`; every other option is in `[min_raise_to, max_raise_to)`,
below the effective stack (the most any opponent can match), and no two are within a hair of each other. A preset
below the legal minimum snaps up to it and is called "Min". An empty list means raising isn't allowed.
"""
from __future__ import annotations

import math

ALL_IN = "All in"


# --- reading the view ------------------------------------------------------------------------------------------------
def _eff_button(view) -> int:
    """The button for seat order (as the engine has it): heads-up it is the small blind."""
    return view["sb_seat"] if sum(view["in_hand"]) == 2 else view["button"]


def _post_rank(view, s) -> int:
    """Postflop acting order: 0 acts first."""
    return (s - _eff_button(view) - 1) % view["n"]


def _oop(view, me, others) -> bool:
    """True if `me` acts before at least one of `others` after the flop."""
    return any(_post_rank(view, me) < _post_rank(view, o) for o in others)


def _effective(view, me, hi) -> int:
    """The most our raise can be matched by: our all in, capped by the deepest live opponent."""
    deepest = max((view["bet"][o] + view["stacks"][o] for o in range(view["n"])
                   if o != me and view["in_hand"][o] and not view["folded"][o]), default=0)
    return min(hi, deepest)


def _street_actions(view):
    return [e for e in view["log"] if e["type"] == "action" and e["street"] == view["street"]]


# --- rounding --------------------------------------------------------------------------------------------------------
def _round_to(x: float, step: float) -> int:
    return int(math.floor(x / step + 0.5) * step + 0.5)


def r05(x: float, bb: int) -> int:
    """Nearest half big blind."""
    return _round_to(x, bb / 2)


def rpost(x: float, bb: int) -> int:
    """Postflop: nearest half big blind under 10 big blinds, nearest big blind from there up."""
    return r05(x, bb) if x < 10 * bb else _round_to(x, bb)


# --- the situations --------------------------------------------------------------------------------------------------
def _preflop(view, me, bb, effbb):
    """(presets in priority order, likeliest first; commit rule applies?) for a preflop decision."""
    acts = _street_actions(view)
    raises = [e for e in acts if e["action"] in ("bet", "raise")]
    cur, pot_after_call = view["cur"], view["pot_total"] + view["cur"] - view["bet"][me]
    pot_raise = ("Pot", cur + pot_after_call)
    if not raises:
        limpers = [e["seat"] for e in acts if e["action"] == "call" and e["seat"] != me]
        if not limpers:  # unopened
            sb_vs_bb = me == view["sb_seat"] and sum(view["in_hand"]) > 2
            x = {m: (f"{m:g}bb", r05(m * bb, bb)) for m in (2, 2.5, 3, 4)}
            if effbb < 10:
                return [], False
            if effbb < 20:
                return [x[2]], False
            if effbb < 40:
                return ([x[2.5], x[3]] if sb_vs_bb else [x[2], x[2.5]]), False
            return ([x[3], x[2.5], x[4]] if sb_vs_bb else [x[2.5], x[2], x[3]]), False
        base = 4 if _oop(view, me, limpers) else 3
        iso = r05((base + len(limpers)) * bb, bb)
        if effbb < 20:
            return [(f"{iso / bb:g}bb", iso)], False
        return [(f"{iso / bb:g}bb", iso), (f"{(iso + bb) / bb:g}bb", iso + bb), pot_raise], False
    last = raises[-1]
    oop = _oop(view, me, [last["seat"]])
    if len(raises) == 1:  # facing an open: 3-bet
        if effbb <= 25:
            return [], True
        opn = last["to"]
        at = max(i for i, e in enumerate(acts) if e["action"] in ("bet", "raise"))
        callers = sum(1 for e in acts[at + 1:] if e["action"] == "call")
        three, four = (("3x", r05((3 + callers) * opn, bb)), ("4x", r05((4 + callers) * opn, bb)))
        return ([four, three] if oop else [three, four]) + [pot_raise], True
    if len(raises) == 2:  # facing a 3-bet: 4-bet
        if effbb <= 50:
            return [], True
        small, big = ("2.2x", r05(2.2 * cur, bb)), ("2.5x", r05(2.5 * cur, bb))
        return ([big, small] if oop else [small, big]), True
    return [], True  # facing a 4-bet or more: jam or not


def _postflop(view, me, bb):
    cur = view["cur"]
    if cur == 0:  # first to bet
        b = view["pot_total"]
        third, three_q = ("33%", rpost(b / 3, bb)), ("75%", rpost(0.75 * b, bb))
        if view["street"] == "flop":
            return [third, three_q, ("Pot", rpost(b, bb))]
        return [three_q, third, ("150%", rpost(1.5 * b, bb))]
    pot_raise = ("Pot", cur + view["pot_total"] + cur - view["bet"][me])
    bets = [e for e in _street_actions(view) if e["action"] in ("bet", "raise")]
    if len(bets) <= 1:  # facing a bet (or a check-raise of our check)
        return [("3x", rpost(3 * cur, bb)), ("2.5x", rpost(2.5 * cur, bb)), pot_raise]
    return [("2.2x", rpost(2.2 * cur, bb)), pot_raise]  # facing a raise


# --- the row ---------------------------------------------------------------------------------------------------------
def raise_options(view: dict, legal: dict | None, bb: int) -> list[tuple[str, int]]:
    """The raise buttons, left to right: All in, then the presets biggest to smallest (smallest nearest the thumb)."""
    if not legal or legal.get("min_raise_to") is None:
        return []
    lo, hi = legal["min_raise_to"], legal["max_raise_to"]
    if lo >= hi:
        return [(ALL_IN, hi)]
    me = view["seat"]
    eff = _effective(view, me, hi)
    preflop = view["street"] == "preflop"
    if preflop:
        picks, commit = _preflop(view, me, bb, eff / bb)
    else:
        picks, commit = _postflop(view, me, bb), True
    cur, mine = view["cur"], view["bet"][me]
    # Near-duplicates: under half a big blind apart preflop (the open row is 2bb, 2.5bb, 3bb on purpose), within
    # 10% postflop. The likelier one stays.
    near = (lambda a, b: abs(a - b) < bb / 2) if preflop else (lambda a, b: abs(a - b) <= 0.1 * max(a, b))
    kept: list[tuple[str, int]] = []  # priority order, likeliest first
    for label, to in picks:
        to = int(to)
        if to < lo:
            label, to = "Min", lo
        if to >= eff or to >= hi:
            continue
        if commit:
            called_pot = view["pot_total"] + (to - mine) + (to - cur)
            if eff - to < 0.5 * called_pot:
                continue
        if any(near(to, k) for _, k in kept):
            continue
        kept.append((label, to))
    return [(ALL_IN, hi)] + sorted(kept, key=lambda o: -o[1])


def amount_text(view: dict, label: str, to: int) -> str:
    """The button's second line: "to 50" for a raise, "bet 30" for an opening bet, the chips for All in."""
    n = f"{to:,}"
    if label == ALL_IN:
        return n
    return f"bet {n}" if view["cur"] == 0 else f"to {n}"


def bet_word(view: dict) -> str:
    """"Bet" when nobody has bet this street yet, else "Raise"."""
    return "Bet" if view["cur"] == 0 else "Raise"
