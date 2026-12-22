"""What the landing page offers: your cash game and your sit-and-go, the one you'd carry on with first.

A table you're sitting at comes first (with two, the one you played last). Otherwise it's the sit-and-go: it's short,
costs a fixed buy-in and ends, and the acceptance tests rely on Home's main button reaching one. A cash game you've left
is never the main button: broke, you'd go round between Home and a lobby you can't afford."""
from __future__ import annotations

from einkpoker.web import cash, game

ORDINALS = {1: "1st", 2: "2nd", 3: "3rd"}


def _cash(store, account_id) -> dict:
    g = store.load_game(account_id, cash.KIND)
    if g:
        stack = g["stacks"][cash.HERO]
        return {"running": True, "title": f"Cash game, {cash.stake_name(g['sb'], g['bb'])}",
                "line": f"{stack:,} chips at the table, hand {g['hand_no']:,}.",
                "button": "Cash game"}
    last = (store.load_game(account_id, cash.STATS_KIND) or {}).get("last")
    line = f"Last time, {last['stake']}: {last['line']}." if last else "Blinds from 1/2. Get up whenever you like."
    return {"running": False, "title": "Cash game", "line": line, "button": "Cash game"}


def _sng(store, account_id) -> dict:
    g = store.load_game(account_id, game.KIND)
    if g:
        left = sum(1 for x in g["stacks"] if x > 0)
        return {"running": True, "title": f"Sit and go, {g['n']} seats",
                "line": f"{g['stacks'][game.HERO]:,} chips, hand {g['hand_no']:,}, {left} players left.",
                "button": "Sit and go"}
    done = store.load_game(account_id, game.DONE_KIND)
    line = "Play until one player has every chip."
    if done and done.get("place"):
        place = ORDINALS.get(done["place"], f"{done['place']}th")
        line = f"Last time: {place} of {done['n']}" + (f", won {done['prize']:,}." if done.get("prize") else ".")
    return {"running": False, "title": "Sit and go", "line": line, "button": "Sit and go"}


def modes(store, account_id: int | None) -> tuple[list[dict], bool]:
    """([first, second], new): the two ways to play, best first, and whether you've never played either."""
    blank = [{"kind": "sng", "url": "/play", "button": "Play", "running": False},
             {"kind": "cash", "url": "/cash", "button": "Cash game", "running": False}]
    if account_id is None:
        return blank, True
    at = store.game_times(account_id)
    if not at.keys() & {cash.KIND, cash.STATS_KIND, game.KIND, game.DONE_KIND}:
        return blank, True
    c = dict(_cash(store, account_id), kind="cash", url="/cash",
             at=max(at.get(cash.KIND, 0), at.get(cash.STATS_KIND, 0)))
    s = dict(_sng(store, account_id), kind="sng", url="/play",
             at=max(at.get(game.KIND, 0), at.get(game.DONE_KIND, 0)))
    return sorted([s, c], key=lambda m: -m["at"] if m["running"] else 1), False
