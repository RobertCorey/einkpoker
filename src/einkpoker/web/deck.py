"""The Short Deck: Adventure's worlds. Each is an old book with a card of the deck lost in it, some pages to read, and a
gambling game from its own time to win the card back with (the plan: docs/design.md section 4). Open so far: Melville's
steamboat, with liar's dice (rules and bots: einkpoker/dice.py; words: books.py).

  GET  /deck                 the worlds, and The Silver Button
  GET  /deck/melville        the dice if a game is on, otherwise what's next
  GET  /deck/melville/book   the pages: ?c= chapter (only as far as you've got), ?p= page
  POST /deck/melville/start  sit down
  POST /deck/melville/act    `a`: "b<count>.<face>" to bid, or "doubt"
  POST /deck/melville/next   on from a round that's over

You beat the merchant, the page turns and a rule changes, and then you play the gentleman for the card. Lose to him and
you start again with the merchant. The running game is saved as "deck_melville", how far you've got as "deck". Like the
other modes it never touches the chip ledger.
"""
from __future__ import annotations

import secrets

from starlette.routing import Route

from einkpoker import dice
from einkpoker.web import books, career, match, modes
from einkpoker.web import tableview as tv
from einkpoker.web.accounts import require_account
from einkpoker.web.render import prefs, render

KIND = "deck_melville"
PROGRESS_KIND = "deck"
HOME = "/deck/melville"
BOOK = books.MELVILLE
WORLDS = 1  # how many are open, each one a challenge on the home page
MISSING = 7  # cards gone from the deck when you start
COUNTS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight")
FACES = ("", "one", "two", "three", "four", "five", "six")


def say(n: int, face: int) -> str:
    """"three fives", "one six"."""
    return f"{COUNTS[n]} {FACES[face]}{'' if n == 1 else 'es' if face == 6 else 's'}"


def cap(s: str) -> str:
    return s[0].upper() + s[1:]


# --- the game ------------------------------------------------------------------------------------------------------
def new_game(at: int, rng) -> dict:
    n = BOOK["games"][at]["dice"]
    g = {"v": 1, "id": secrets.token_hex(4), "at": at, "hand": 0, "seq": 0, "you": n, "him": n}
    deal(g, "you", rng)
    return g


def deal(g, first: str, rng):
    g.update(hand=g["hand"] + 1, seq=g["seq"] + 1, phase="play", mine=dice.roll(g["you"], rng),
             his=dice.roll(g["him"], rng), bid=None, by=None, said="", loser=None)
    if first == "him":
        bot(g, rng)


def bot(g, rng):
    """The bot's turn. It's given its own dice and how many you have, never what yours show."""
    spec = BOOK["games"][g["at"]]
    bid = dice.decide(g["his"], g["you"], g["bid"], spec["wild"], spec["style"], rng)
    if not bid:
        return settle(g, "him")
    lines = books.TRUSTING if spec["style"] == "trusting" else (
        books.SWEET if dice.is_bluff(g["his"], bid, spec["wild"]) else books.PLAIN)
    words = say(*bid)
    g.update(bid=list(bid), by="him", said=rng.choice(lines).format(b=cap(words), l=words))


def settle(g, doubter: str):
    """Somebody doubted: show the dice, and whoever was wrong loses one."""
    stood = dice.stands(g["bid"], g["mine"], g["his"], BOOK["games"][g["at"]]["wild"])
    g["loser"] = doubter if stood else g["by"]
    g[g["loser"]] -= 1
    g["phase"] = "result"


def act(g, a: str, rng) -> bool:
    """Your move. False if it isn't one you can make now."""
    if g["phase"] != "play":
        return False
    if a == "doubt":
        if not g["bid"]:
            return False
        settle(g, "you")
    else:
        bid = next((x for x in options(g) if a == key(x)), None)
        if not bid:
            return False
        g.update(bid=list(bid), by="you", said="")
        bot(g, rng)
    g["seq"] += 1
    return True


def key(bid) -> str:
    return f"b{bid[0]}.{bid[1]}"


def options(g) -> list[tuple[int, int]]:
    return dice.raises(g["bid"], len(g["mine"]) + len(g["his"]), BOOK["games"][g["at"]]["wild"])


def view(g) -> dict:
    """What the page may show. The bot's dice are in it only once a round is over."""
    spec = BOOK["games"][g["at"]]
    over = g["phase"] == "result"
    v = {"name": spec["name"], "wild": spec["wild"], "over": over, "hand": g["hand"], "seq": g["seq"], "id": g["id"],
         "mine": g["mine"], "his": g["his"] if over else [0] * len(g["his"]), "said": g["said"],
         "total": len(g["mine"]) + len(g["his"])}
    if g["bid"]:
        v.update(bid=say(*g["bid"]), by=g["by"])
    if over:
        v.update(face=g["bid"][1], result=result_lines(g), done=not (g["you"] and g["him"]))
        return v
    opts = options(g)
    n0 = g["bid"][0] if g["bid"] else 1
    v["rows"] = [{"n": n, "word": COUNTS[n], "bids": [{"face": f, "key": key((n, f)), "ok": (n, f) in opts,
                                                       "label": say(n, f)} for f in range(1, dice.FACES + 1)]}
                 for n in (n0, n0 + 1) if n <= v["total"]]
    if not g["bid"]:  # the main button when there's nothing to doubt yet: say the best of what you hold
        true = max(opts, key=lambda b: (dice.count(g["mine"], b[1], spec["wild"]) >= b[0], b))
        v["truth"] = {"key": key(true), "label": say(*true)}
    return v


def result_lines(g) -> list[str]:
    spec, (n, f) = BOOK["games"][g["at"]], g["bid"]
    there = dice.count(g["mine"], f, spec["wild"]) + dice.count(g["his"], f, spec["wild"])
    mine = g["by"] == "you"
    out = [f"{'You' if mine else spec['name']} said {say(n, f)}. {spec['name'] if mine else 'You'} said “No trust.”",
           f"There {'is' if there == 1 else 'are'} {say(there, f)}"
           f"{', counting ones' if spec['wild'] else ''}. "
           f"{'You lose' if g['loser'] == 'you' else spec['name'] + ' loses'} a die."]
    return out


# --- how far you've got --------------------------------------------------------------------------------------------
def progress(store, account_id) -> dict:
    """{"melville": {"read": last chapter you may read (-1: not begun), "at": who you play next, "won": times,
                     "lost": who you just lost to, or None}}"""
    p = store.load_game(account_id, PROGRESS_KIND) or {}
    m = p.setdefault("melville", {})
    for k, v in (("read", -1), ("at", 0), ("won", 0), ("lost", None)):
        m.setdefault(k, v)
    return p


def won_count(store, account_id) -> int:
    return 1 if progress(store, account_id)["melville"]["won"] else 0


def tile(store, account_id, adventure_done: bool, adventure_running: bool) -> dict:
    """The home page's Adventure tile: straight to a game that's running, otherwise the list of worlds."""
    if store.load_game(account_id, KIND):
        return {"href": HOME, "running": True}
    if adventure_running:
        return {"href": "/adventure", "running": True}
    n = won_count(store, account_id) + adventure_done
    return {"href": "/deck", "running": False, "line": f"{n} of {WORLDS + 1} finished"}


def records(store, account_id) -> list[tuple[str, str]]:
    return [("Lost cards found", f"{won_count(store, account_id)} of {MISSING}")]


# --- requests ------------------------------------------------------------------------------------------------------
def hub(request):
    acct = require_account(request)
    store = request.app.state.store
    m = progress(store, acct.id)["melville"]
    a = match.progress(store, acct.id)
    if store.load_game(acct.id, KIND):
        state = "game on"
    elif m["won"]:
        state = f"{BOOK['card_name']} found"
    else:
        state = "started" if m["read"] >= 0 else "new"
    adventure = match.status(a)["adventure"]
    silver_next = bool(m["won"]) and a["adventure"]["at"] <= len(modes.CHAPTERS)
    return render(request, "deck.html", account=acct, book=BOOK, state=state, found=won_count(store, acct.id),
                  have=52 - MISSING + won_count(store, acct.id), silver=modes.STORY, silver_state=adventure,
                  silver_next=silver_next)


def page(request):
    acct = require_account(request)
    store = request.app.state.store
    g = store.load_game(acct.id, KIND)
    if g:
        return render(request, "dice.html", account=acct, t=view(g), read=progress(store, acct.id)["melville"]["read"])
    m = progress(store, acct.id)["melville"]
    if m["read"] < 0:
        return tv.redirect(f"{HOME}/book?c=0")
    return render(request, "dice_start.html", account=acct, book=BOOK, spec=BOOK["games"][m["at"]], m=m,
                  lost=BOOK["games"][m["lost"]]["lost"] if m["lost"] is not None else "")


def book(request):
    acct = require_account(request)
    store = request.app.state.store
    c = tv.to_int(request.query_params.get("c"), 0)
    p = progress(store, acct.id)["melville"]
    if not 0 <= c <= max(p["read"], 0):
        return tv.redirect("/deck")
    pages = books.pages(BOOK["chapters"][c], prefs(request)["size"])
    n = min(max(tv.to_int(request.query_params.get("p"), 1), 1), len(pages))
    if n == len(pages):
        after = "/deck" if c == 2 else HOME
    else:
        after = f"{HOME}/book?c={c}&p={n + 1}"
    return render(request, "book.html", account=acct, book=BOOK, blocks=pages[n - 1], n=n, of=len(pages), c=c,
                  after=after, before=f"{HOME}/book?c={c}&p={n - 1}" if n > 1 else "/deck", last=n == len(pages),
                  first_time=p["read"] < 0)


@tv.posted
def begin(request, form):
    """The end of the first chapter: remember that it's been read."""
    acct = require_account(request)
    store = request.app.state.store
    with store.transaction():
        p = progress(store, acct.id)
        if p["melville"]["read"] < 0:
            p["melville"]["read"] = 0
            store.save_game(acct.id, PROGRESS_KIND, p)
    return tv.redirect(HOME)


@tv.posted
def start(request, form):
    acct = require_account(request)
    store = request.app.state.store
    with store.transaction():
        m = progress(store, acct.id)["melville"]
        # One game at a time, and an old page can't start a game that isn't next.
        if not store.load_game(acct.id, KIND) and m["read"] >= 0 and str(form.get("go", "")) == str(m["at"]):
            store.save_game(acct.id, KIND, new_game(m["at"], tv.rng()))
    return tv.redirect(HOME)


def _current(store, account_id, form):
    """The running game, if the form is for what it shows now."""
    g = store.load_game(account_id, KIND)
    ok = g and str(form.get("game", "")) == g["id"] and str(form.get("seq", "")) == str(g["seq"])
    return g if ok else None


@tv.posted
def move(request, form):
    acct = require_account(request)
    store = request.app.state.store
    with store.transaction():
        g = _current(store, acct.id, form)
        if g and act(g, str(form.get("a", "")), tv.rng()):
            store.save_game(acct.id, KIND, g)
    return tv.redirect(HOME)


@tv.posted
def next_(request, form):
    acct = require_account(request)
    store = request.app.state.store
    with store.transaction():
        g = _current(store, acct.id, form)
        if not g or g["phase"] != "result":
            return tv.redirect(HOME)
        if g["you"] and g["him"]:
            deal(g, g["loser"], tv.rng())
            store.save_game(acct.id, KIND, g)
            return tv.redirect(HOME)
        return tv.redirect(finish(store, acct.id, g))


def finish(store, account_id, g) -> str:
    """Book a finished game, inside the caller's transaction. Returns where to go next."""
    p = progress(store, account_id)
    m, at, won = p["melville"], g["at"], g["you"] > 0
    last = at == len(BOOK["games"]) - 1
    m.update(at=at + 1 if won and not last else 0, lost=None if won else at)
    if won:
        m["read"] = max(m["read"], at + 1)
        m["won"] += last
        career.add_xp(store, account_id, match.XP_WIN)
    store.save_game(account_id, PROGRESS_KIND, p)
    store.delete_game(account_id, KIND)
    return f"{HOME}/book?c={at + 1}" if won else HOME


routes = [Route("/deck", hub), Route(HOME, page), Route(f"{HOME}/book", book, methods=["GET"]),
          Route(f"{HOME}/book", begin, methods=["POST"]), Route(f"{HOME}/start", start, methods=["POST"]),
          Route(f"{HOME}/act", move, methods=["POST"]), Route(f"{HOME}/next", next_, methods=["POST"])]
