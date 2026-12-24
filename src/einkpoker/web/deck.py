"""The Short Deck: Adventure's tables. Seven cards are missing from the deck, and each is won back at a gambling game
against famous characters from old books (docs/design.md section 4). Open so far, in GAMES: liar's dice and sealed bids.

  GET  /deck                 the tables, and The Silver Button
  GET  /deck/<table>         the game if one is on, otherwise who you play next
  GET  /deck/<table>/how     how to play: ?p= page
  POST /deck/<table>/start   sit down
  POST /deck/<table>/act     `a`: your move, as the game's module reads it
  POST /deck/<table>/next    on from a round, or a game, that's over
  POST /deck/<table>/talk    `on`: 1 or 0, whether you want them to talk between rounds

Every table has the same shape: the rules, somebody easier to beat, then a new rule and whoever has the card. A running
game is saved as "deck_<table>", and how far you've got in all of them as "deck". Like the other modes they never touch
the chip ledger.

A game's module has TABLE (its people and their lines, in cast.py), TEMPLATE, VERSION,
new_game(at, rng, memory), act(g, a, rng), next_round(g, rng), won(g) and view(g), which is all its page is given.
"""
from __future__ import annotations

from starlette.routing import Route

from einkpoker.web import career, liar, match, modes, sealed_bids
from einkpoker.web import tableview as tv
from einkpoker.web.accounts import require_account
from einkpoker.web.render import render

GAMES = {"dice": liar, "bids": sealed_bids}  # in the order they're listed
PROGRESS_KIND = "deck"
MISSING = 7  # cards gone from the deck when you start


def running(store, account_id, world):
    """The game that's on, or None. One saved by an older version of the rules is dropped."""
    g = store.load_game(account_id, kind_of(world))
    return g if g and g.get("v") == GAMES[world].VERSION else None


def kind_of(world: str) -> str:
    return f"deck_{world}"


# --- how far you've got --------------------------------------------------------------------------------------------
def progress(store, account_id) -> dict:
    """{world: {"begun": you've sat down once, "at": the game you play next, "won": times you've won the card,
                "memory": what a game remembers from one to the next}}"""
    p = store.load_game(account_id, PROGRESS_KIND) or {}
    if "melville" in p:  # what the dice table was called on its first day
        p["dice"] = p.pop("melville")
    return {w: {"begun": False, "at": 0, "won": 0, "memory": {}, **p.get(w, {})} for w in GAMES}


def won_count(store, account_id) -> int:
    p = progress(store, account_id)
    return sum(1 for w in GAMES if p[w]["won"])


def tile(store, account_id, adventure_done: bool, adventure_running: bool) -> dict:
    """The home page's Adventure tile: straight to a game that's running, otherwise the list of worlds."""
    for w in GAMES:
        if running(store, account_id, w):
            return {"href": f"/deck/{w}", "running": True}
    if adventure_running:
        return {"href": "/adventure", "running": True}
    n = won_count(store, account_id) + adventure_done
    return {"href": "/deck", "running": False, "line": f"{n} of {len(GAMES) + 1} finished"}


def records(store, account_id) -> list[tuple[str, str]]:
    return [("Lost cards found", f"{won_count(store, account_id)} of {MISSING}")]


# --- requests ------------------------------------------------------------------------------------------------------
def hub(request):
    acct = require_account(request)
    store = request.app.state.store
    p = progress(store, acct.id)
    worlds = []
    for w, game in GAMES.items():
        on = running(store, acct.id, w) is not None
        state = "game on" if on else f"{game.TABLE['card']} found" if p[w]["won"] else (
            "started" if p[w]["begun"] else "new")
        worlds.append({"href": f"/deck/{w}", "table": game.TABLE, "state": state, "on": on, "won": p[w]["won"],
                       "begun": p[w]["begun"]})
    a = match.progress(store, acct.id)
    # The main button: a game that's on, then a world you've started, then the first new one, then The Silver Button.
    go = (next((x for x in worlds if x["on"]), None)
          or next((x for x in worlds if x["begun"] and not x["won"]), None)
          or next((x for x in worlds if not x["won"]), None))
    silver_done = a["adventure"]["at"] > len(modes.CHAPTERS)
    main = ((go["href"], ("Continue: " if go["on"] else "") + go["table"]["name"]) if go
            else ("/", "Home") if silver_done else ("/adventure", modes.STORY))
    found = won_count(store, acct.id)
    return render(request, "deck.html", account=acct, worlds=worlds, have=52 - MISSING + found, main=main,
                  closed=MISSING - len(GAMES), silver=modes.STORY, silver_state=match.status(a)["adventure"])


def world_page(fn):
    """A GET handler `fn(request, acct, store, world)` for a world that's open; any other goes to the list."""
    def handler(request):
        acct = require_account(request)
        w = request.path_params["world"]
        return fn(request, acct, request.app.state.store, w) if w in GAMES else tv.redirect("/deck")
    handler.__name__, handler.__doc__ = fn.__name__, fn.__doc__
    return handler


def world_post(fn):
    """The same for a POST handler `fn(form, acct, store, world)`, run in one transaction. It returns where to go next,
    or None for the world's page."""
    @tv.posted
    def handler(request, form):
        acct = require_account(request)
        store, w = request.app.state.store, request.path_params["world"]
        if w not in GAMES:
            return tv.redirect("/deck")
        with store.transaction():
            return tv.redirect(fn(form, acct, store, w) or f"/deck/{w}")
    handler.__name__, handler.__doc__ = fn.__name__, fn.__doc__
    return handler


@world_page
def page(request, acct, store, world):
    game, m = GAMES[world], progress(store, acct.id)[world]
    g = running(store, acct.id, world)
    here = f"/deck/{world}"
    if g:
        return render(request, game.TEMPLATE, account=acct, t=game.view(g), here=here)
    if not m["begun"] and "seen" not in request.query_params:
        return tv.redirect(f"{here}/how")
    return render(request, "deck_start.html", account=acct, table=game.TABLE, spec=game.TABLE["games"][m["at"]], m=m,
                  here=here)


@world_page
def how(request, acct, store, world):
    n = 2 if request.query_params.get("p") == "2" else 1
    here = f"/deck/{world}"
    return render(request, GAMES[world].TABLE["how"], account=acct, table=GAMES[world].TABLE, n=n, here=here,
                  on=running(store, acct.id, world) is not None)


@world_post
def start(form, acct, store, world):
    p = progress(store, acct.id)
    m = p[world]
    # One game at a time, and an old page can't start a game that isn't next.
    if not running(store, acct.id, world) and str(form.get("go", "")) == str(m["at"]):
        m["begun"] = True
        store.save_game(acct.id, PROGRESS_KIND, p)
        store.save_game(acct.id, kind_of(world), GAMES[world].new_game(m["at"], tv.rng(), m["memory"]))


def _current(store, account_id, world, form):
    """The running game, if the form is for what it shows now."""
    g = running(store, account_id, world)
    ok = g and str(form.get("game", "")) == g["id"] and str(form.get("seq", "")) == str(g["seq"])
    return g if ok else None


@world_post
def move(form, acct, store, world):
    g = _current(store, acct.id, world, form)
    if g and GAMES[world].act(g, str(form.get("a", "")), tv.rng()):
        store.save_game(acct.id, kind_of(world), g)


@world_post
def next_(form, acct, store, world):
    g = _current(store, acct.id, world, form)
    return next_round(store, acct.id, world, g) if g else None


@world_post
def talk(form, acct, store, world):
    """Turn the talk between rounds off, from a page of it (and go on to the next round), or on again before a game."""
    on = str(form.get("on", "")) == "1"
    g, p = _current(store, acct.id, world, form), progress(store, acct.id)
    memory = g["memory"] if g and "memory" in g else p[world]["memory"]
    memory["quiet"] = not on
    if not g:
        store.save_game(acct.id, PROGRESS_KIND, p)
        return None
    store.save_game(acct.id, kind_of(world), g)
    return next_round(store, acct.id, world, g)


def next_round(store, account_id, world, g) -> str | None:
    if g["phase"] == "play":
        return None
    if GAMES[world].next_round(g, tv.rng()):
        store.save_game(account_id, kind_of(world), g)
        return None
    return finish(store, account_id, world, g)


def finish(store, account_id, world, g) -> str | None:
    """Book a finished game, inside the caller's transaction. Returns where to go next, None for the world's page."""
    p = progress(store, account_id)
    m, at, won, b = p[world], g["at"], GAMES[world].won(g), GAMES[world].TABLE
    last = at == len(b["games"]) - 1
    m["memory"] = g.get("memory", m["memory"])
    if won:
        m.update(at=0 if last else at + 1, won=m["won"] + last)
        career.add_xp(store, account_id, match.XP_WIN)
    elif b["back"]:
        m["at"] = 0
    store.save_game(account_id, PROGRESS_KIND, p)
    store.delete_game(account_id, kind_of(world))
    return "/deck" if won and last else None


_W = "/deck/{world}"
routes = [Route("/deck", hub), Route(_W, page), Route(f"{_W}/how", how), Route(f"{_W}/start", start, methods=["POST"]),
          Route(f"{_W}/act", move, methods=["POST"]), Route(f"{_W}/next", next_, methods=["POST"]),
          Route(f"{_W}/talk", talk, methods=["POST"])]
