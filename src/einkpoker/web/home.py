"""What the landing page offers: your sit-and-go and your cash game, and where each one stands.

The main button is always the sit-and-go, running or new: it's short, costs a fixed buy-in and ends, and the acceptance
tests rely on Home's main button reaching the end of one. The cash game is the button beside it, "Resume cash" while you
have a table."""
from __future__ import annotations

from einkpoker.web import cash, game

ORDINALS = {1: "1st", 2: "2nd", 3: "3rd"}


def _behind(g, seat: int) -> int:
    """Your stack as the table shows it: what's left behind, without the chips you've put in the pot this hand
    (`g["stacks"]` is from the start of the hand)."""
    return g["hand"]["stacks"][seat] if g.get("hand") else g["stacks"][seat]


def _cash(store, account_id) -> dict:
    g = store.load_game(account_id, cash.KIND)
    if g:
        stack = _behind(g, cash.HERO)
        return {"running": True, "title": f"Cash game, {cash.stake_name(g['sb'], g['bb'])}",
                "line": f"{stack:,} chips at the table, hand {g['hand_no']:,}.",
                "button": "Resume cash"}
    last = (store.load_game(account_id, cash.STATS_KIND) or {}).get("last")
    line = f"Last time, {last['stake']}: {last['line']}." if last else "Blinds from 1/2. Get up whenever you like."
    return {"running": False, "title": "Cash game", "line": line, "button": "Cash game"}


def _sng(store, account_id) -> dict:
    g = store.load_game(account_id, game.KIND)
    if g:
        left = sum(1 for x in g["stacks"] if x > 0)
        return {"running": True, "title": f"Sit and go, {g['n']} seats",
                "line": f"{_behind(g, game.HERO):,} chips, hand {g['hand_no']:,}, {left} players left.",
                "button": "Sit and go"}
    done = store.load_game(account_id, game.DONE_KIND)
    line = "Play until one player has every chip."
    if done and done.get("place"):
        place = ORDINALS.get(done["place"], f"{done['place']}th")
        line = f"Last time: {place} of {done['n']}" + (f", won {done['prize']:,}." if done.get("prize") else ".")
    return {"running": False, "title": "Sit and go", "line": line, "button": "Sit and go"}


def modes(store, account_id: int | None) -> tuple[dict, dict, bool]:
    """(sit-and-go, cash, new): the two ways to play, and whether you've never played either."""
    kinds = set(store.game_kinds(account_id)) if account_id is not None else set()
    if not kinds & {cash.KIND, cash.STATS_KIND, game.KIND, game.DONE_KIND}:
        return {"button": "Play"}, {"button": "Cash game"}, True
    s, c = _sng(store, account_id), _cash(store, account_id)
    if s["running"] and not c["running"]:  # with both running there's no room for two Resumes at the largest text size
        s["button"] = "Resume sit and go"
    return s, c, False
