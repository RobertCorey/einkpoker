"""The home page is the main menu: a picture tile for every way to play, each with how far you've got (rob, 2026-12-24,
after Mario Tennis's main menu).

The sit-and-go is the main button (`.pri`), bottom right under the thumb: it's short and ends, and the acceptance
tests rely on Home's main button reaching the end of one."""
from __future__ import annotations

from einkpoker.web import cash, game, match, modes

TILES = ("adventure", "cup", "tower", "mix", "cash", "sng")  # two rows of three
TITLES = dict(modes.TITLES, cash="Cash night", sng="Sit and go")
TO_BEAT = modes.THINGS + len(cash.STAKES)  # everything with an end to reach


def _wins(store, account_id) -> str:
    n = sum(1 for r in store.sng_results(account_id) if r["place"] == 1)
    return f"{n:,} win{'' if n == 1 else 's'}" if n else "No wins yet"


def context(store, account_id: int | None) -> dict:
    """What home.html draws: the tiles, how much of the game you've beaten, and whether you're new here."""
    if account_id is None:
        lines, running, won = {}, set(), 0
    else:
        p = match.progress(store, account_id)
        st = store.load_game(account_id, cash.STATS_KIND) or {}
        rooms = cash.beaten({"won": st.get("won", {})})
        lines = dict(match.status(p), cash=f"{rooms} of {len(cash.STAKES)} beaten", sng=_wins(store, account_id))
        won = match.won_count(p) + rooms
        running = set()
        for t in TILES:
            g = store.load_game(account_id, {"cash": cash.KIND, "sng": game.KIND}.get(t) or match.kind_of(t))
            if g and g.get("phase") != "over":
                running.add(t)
    tiles = [{"key": t, "title": TITLES[t], "href": "/play" if t == "sng" else f"/{t}", "line": lines.get(t, ""),
              "running": t in running} for t in TILES]
    new = account_id is None or not store.game_kinds(account_id)
    return {"tiles": tiles, "won": won, "to_beat": TO_BEAT, "new": new}
