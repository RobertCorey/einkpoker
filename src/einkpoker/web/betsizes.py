"""Preset bet and raise sizes for the table's upper button row. Shared by the sit-and-go and the cash tables.

`raise_options(view, legal, bb)` is the one place sizing rules live, so they can be replaced without touching the
tables: it gets what the hero may see (`engine.public_view`), the legal actions (the view's `legal` dict) and the
big blind, and returns `(label, raise_to)` pairs left to right, as they appear on screen. All in comes first
(furthest from the thumb), then the bigger sizes, then the smallest. `raise_to` is a street total, always within
`[min_raise_to, max_raise_to]`, and no two options share an amount. An empty list means raising isn't allowed.
"""
from __future__ import annotations


def raise_options(view: dict, legal: dict | None, bb: int) -> list[tuple[str, int]]:
    """Today's presets: Min, 1/2 pot, Pot, All in (pot sizes count the call). `bb` is unused for now; the sizing
    rules that replace these will want it."""
    del bb
    if not legal or legal.get("min_raise_to") is None:
        return []
    lo, hi = legal["min_raise_to"], legal["max_raise_to"]
    cur, owe = view["cur"], legal["call_amount"]
    base = view["pot_total"] + owe
    picks = [("Min", lo), ("1/2 pot", cur + base // 2), ("Pot", cur + base)]
    opts, seen = [], {hi}
    for label, to in picks:
        if lo <= to < hi and to not in seen:
            seen.add(to)
            opts.append((label, to))
    opts.append(("All in", hi))
    return list(reversed(opts))


def bet_word(view: dict) -> str:
    """"Bet" when nobody has bet this street yet, else "Raise"."""
    return "Bet" if view["cur"] == 0 else "Raise"
