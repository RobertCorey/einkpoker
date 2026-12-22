"""Basic player stats for the table and its stats page (rob, 2026-12-21: "nice to have basic hud stats").

`g["hud"]` maps a seat (as a string: it is saved as JSON) to counts over the hands that player has been dealt at this
table. They come only from the public actions in the hand log, never from the cards shown when a hand ends, so the
numbers are what an attentive player at the table could have counted.

  hands   hands dealt in
  vpip    hands with chips put in by choice before the flop (a call, bet or raise; blinds don't count)
  pfr     hands with a raise before the flop
  tb_can  hands where they acted before the flop facing exactly one raise, not their own; tb: they re-raised
  aggr    bets and raises after the flop; calls: calls after the flop
"""
from __future__ import annotations

KEYS = ("hands", "vpip", "pfr", "tb_can", "tb", "aggr", "calls")


def observe(hud: dict, h) -> None:
    """Add a finished hand to the counts."""
    put, raised, could, did = set(), set(), set(), set()
    post = {}
    raises, last_raiser = 0, None
    for e in h.log:
        if e["type"] != "action":
            continue
        s, a = e["seat"], e["action"]
        bet = a in ("bet", "raise")
        if e["street"] != "preflop":
            if bet or a == "call":
                k = "aggr" if bet else "calls"
                post[s, k] = post.get((s, k), 0) + 1
            continue
        if raises == 1 and last_raiser != s:
            could.add(s)
            if bet:
                did.add(s)
        if bet:
            raises, last_raiser = raises + 1, s
            raised.add(s)
        if bet or a == "call":
            put.add(s)
    for s in range(h.n):
        if not h.in_hand[s]:
            continue
        st = hud.setdefault(str(s), dict.fromkeys(KEYS, 0))
        st["hands"] += 1
        st["vpip"] += s in put
        st["pfr"] += s in raised
        st["tb_can"] += s in could
        st["tb"] += s in did
        st["aggr"] += post.get((s, "aggr"), 0)
        st["calls"] += post.get((s, "calls"), 0)


def _pct(a: int, b: int) -> int:
    return int(100 * a / b + 0.5)


def short(hud: dict, s: int) -> tuple[str, int]:
    """("24/18", 37): VPIP/PFR and hands, for the seat's row. ("", 0) before the first hand."""
    st = hud.get(str(s))
    if not st or not st["hands"]:
        return "", 0
    return f"{_pct(st['vpip'], st['hands'])}/{_pct(st['pfr'], st['hands'])}", st["hands"]


def row(hud: dict, s: int) -> dict:
    """The stats page's row. A stat with nothing to count yet is a dash."""
    st = hud.get(str(s)) or dict.fromkeys(KEYS, 0)
    n = st["hands"]
    if st["calls"]:
        ag = f"{st['aggr'] / st['calls']:.1f}"
    else:
        ag = "all" if st["aggr"] else "–"
    return {"hands": n, "vpip": f"{_pct(st['vpip'], n)}%" if n else "–", "pfr": f"{_pct(st['pfr'], n)}%" if n else "–",
            "tb": f"{_pct(st['tb'], st['tb_can'])}%" if st["tb_can"] else "–", "ag": ag}
