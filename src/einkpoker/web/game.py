"""The table: 2-, 3- and 6-seat sit-and-gos against bots, played one tap at a time.

Routes (all under /play):
  GET  /play            the table if a game is running, otherwise the first setup screen (pick the format)
  GET  /play/buyin      second setup screen (pick the buy-in), ?seats=2|3|6
  POST /play/start      debit the buy-in and deal the first hand
  POST /play/act        your action: fold, check, call or a preset raise
  POST /play/next       from a hand's result, deal the next one
  GET  /play/stats      everyone's stats at this table (hud.py)
  GET  /play/last       the last hand's full history, everyone's cards included, with the deck and salt revealed
  GET  /play/over       your place and prize when a sit-and-go ends (carries data-sng-over)
  GET/POST /play/autofold  the auto-fold style picker (?back=/play or /cash), shared by both tables

How a POST runs: inside one `store.transaction()` it loads the saved game, checks the form's game id, hand and
action numbers against it (a stale form changes nothing and just redirects), applies your action, lets the bots act
on the server until it is your turn again or the hand ends, and saves the game. Then it redirects (PRG), so every
tap is one repaint.

Hidden cards never reach a page while a hand is running: templates only get `tableview.table_view(h)`, which is
`public_view(h, HERO)` until the hand is over and everyone's cards after that, plus the deck and salt of a finished
hand on the last-hand page (that is the fairness check, docs/design.md section 8: before each hand the
table shows the first 8 hex chars of sha256(deck text + salt); afterwards the history reveals both).

Saved state (`store.save_game(account, "sng", ...)`) is a plain JSON dict: see `new_game()`. `migrate()` fills in
whatever an older save lacks, so every key the code reads is there.

Handlers are plain `def` (Starlette runs them in its thread pool) or, for POSTs, read the form and then hand the
work to the thread pool: sqlite and the bots' Monte Carlo would otherwise block the event loop.
"""
from __future__ import annotations

import secrets

from starlette.routing import Route

from einkpoker.poker import bots, engine, sim
from einkpoker.store import InsufficientChips
from einkpoker.web import career, hud
from einkpoker.web import tableview as tv
from einkpoker.web.accounts import require_account
from einkpoker.web.render import prefs, render
from einkpoker.web.tableview import (  # noqa: F401 - re-exported: tests and older callers use game.<name>
    AUTOFOLD_STYLES, HERO, PREFS_KIND, awards, cards_text, chips, deck_hash, deck_text, history_lines,
    name, seat_rows, shuffled_deck, summary,
)

KIND = "sng"  # the running sit-and-go
DONE_KIND = "sng_done"  # the last finished one, for /play/over
VERSION = 3  # 2: game ids in every form, ties split prizes, migrate(); 3: "hud"

START_STACK = 1500
TIERS = (100, 250, 500, 1000)
MAX_SHARE = 0.20  # a buy-in may be at most 20% of the bankroll
FORMATS = (6, 3, 2)
PAYOUTS = {2: (100,), 3: (100,), 6: (65, 35)}  # percent of the prize pool by place
MAX_HANDS_PER_POST = 200  # auto-folded or folded hands dealt in one request, at most


# --- game state ----------------------------------------------------------------------------------------------------
def affordable(bankroll: int) -> list[int]:
    return [t for t in TIERS if t <= bankroll * MAX_SHARE]


def default_tier(bankroll: int) -> int | None:
    ok = affordable(bankroll)
    if not ok:
        return None
    modest = [t for t in ok if t <= bankroll * 0.10]
    return modest[-1] if modest else ok[0]


def prizes(n: int, buyin: int) -> list[int]:
    pool = n * buyin
    out = [pool * p // 100 for p in PAYOUTS[n]]
    out[0] += pool - sum(out)  # rounding goes to the winner
    return out


def new_game(n: int, buyin: int) -> dict:
    sysrand = secrets.SystemRandom()
    names = sysrand.sample(list(bots.BOT_NAMES), n - 1)
    styles = sysrand.sample(list(sim.DEFAULT_STYLES), n - 1)
    return {
        "v": VERSION,
        "id": secrets.token_hex(8),  # in every form, so a page from an earlier game can't act in this one
        "n": n,
        "buyin": buyin,
        "names": [None] + names,  # seat 0 is you
        "styles": [None] + styles,
        "stacks": [START_STACK] * n,
        "button": sysrand.randrange(n),
        "hand_no": 0,
        "hand": None,  # engine.Hand.to_dict() of the hand being played (or just finished)
        "salt": None,
        "hash": None,  # the first 8 hex chars of the deck hash, shown before the hand
        "shown_no": 0,  # the last hand whose hash was on a page (hands dealt and done inside one tap never are)
        "phase": "act",  # "act": your turn; "result": a hand you saw to showdown is over, tap Next
        "notes": [],  # one-line summaries of the last two hands skipped since your last action
        "skipped": 0,  # how many were skipped
        "autofolded": [],  # hand numbers auto-folded since your last action
        "last": None,  # {"no", "hand", "salt"} of the last finished hand
        "busted": [],  # [[seat, hand_no, start_stack]] in the order seats went out
        "memory": bots.new_memory(),  # what the bots have seen players do (public actions only)
        "hud": {},  # what you've seen the players do (hud.py)
    }


def migrate(g: dict) -> dict:
    """Bring a saved game from an older version up to VERSION, in place, and return it. Every key the code reads
    gets a default, so a save from before a key existed still loads and plays."""
    n = g.setdefault("n", len(g.get("stacks") or []) or 6)
    g.setdefault("id", secrets.token_hex(8))
    g.setdefault("buyin", 0)
    g.setdefault("names", [None] + list(bots.BOT_NAMES[:n - 1]))
    g.setdefault("styles", [None] + [sim.DEFAULT_STYLES[i % len(sim.DEFAULT_STYLES)] for i in range(n - 1)])
    g.setdefault("stacks", [START_STACK] * n)
    g.setdefault("button", 0)
    g.setdefault("hand_no", 0)
    g.setdefault("hand", None)
    g.setdefault("salt", None)
    g.setdefault("hash", None)
    g.setdefault("shown_no", 0)
    g.setdefault("phase", "act")
    g.setdefault("notes", [])
    g.setdefault("skipped", 0)
    g.setdefault("autofolded", [])
    g.setdefault("last", None)
    g.setdefault("busted", [])
    g.setdefault("memory", bots.new_memory())
    if g["hash"] is None and g["hand"] and g["salt"]:
        g["hash"] = deck_hash(engine.Hand.from_dict(g["hand"]).deck, g["salt"])[:8]
    g.setdefault("hud", {})
    g["v"] = VERSION
    return g


def style_map(g, h) -> dict:
    return {s: g["styles"][s] for s in range(g["n"]) if s != HERO and h.in_hand[s]}


def deal(g):
    g["hand_no"] += 1
    if g["hand_no"] > 1:
        g["button"] = sim.next_button(g["stacks"], g["button"])
    sb, bb = sim.blinds(g["hand_no"] - 1)
    return tv.new_hand(g, g["stacks"], g["button"], sb, bb)


def finish_hand(g, h) -> bool:
    """Book a finished hand (and queue it for the career layer, career.note_hand). Returns True when the sit-and-go is
    over for you."""
    career.note_hand(g, h)
    bots.observe(g["memory"], h)
    hud.observe(g["hud"], h)
    g["stacks"] = list(h.stacks)
    g["last"] = {"no": g["hand_no"], "hand": h.to_dict(), "salt": g["salt"], "shown": tv.shown_hash(g)}
    for s in range(g["n"]):
        if h.start_stacks[s] > 0 and h.stacks[s] == 0:
            g["busted"].append([s, g["hand_no"], h.start_stacks[s]])
    alive = sum(1 for x in g["stacks"] if x > 0)
    return g["stacks"][HERO] == 0 or alive == 1


def finish_place(g) -> tuple[int, int]:
    """(place, tied): your finishing place, and how many others share it. Players who bust on the same hand place
    by their stacks at the start of that hand; exactly equal stacks tie for the best of the places involved."""
    alive = sum(1 for x in g["stacks"] if x > 0)
    if g["stacks"][HERO] > 0:
        return 1, 0
    mine = next(b for b in g["busted"] if b[0] == HERO)
    same = [b for b in g["busted"] if b[1] == mine[1] and b[0] != HERO]
    better = sum(1 for b in same if b[2] > mine[2])
    tied = sum(1 for b in same if b[2] == mine[2])
    return alive + 1 + better, tied


def place_of(g) -> int:
    return finish_place(g)[0]


def prize_for(g, place: int, tied: int) -> int:
    """Your prize: tied players share the prizes of the places they cover, rounded down (the odd chip stays with
    the house)."""
    pay = prizes(g["n"], g["buyin"])
    shared = sum(pay[p - 1] for p in range(place, place + tied + 1) if p <= len(pay))
    return shared // (tied + 1)


def advance(g, h, rng, autofold: str, finish=finish_hand, deal=deal):
    """Run the table until you have a decision, a hand you were in is over (tv.played, or you showed down), or the
    game ends. `autofold` is your auto-fold style key (tv.AUTOFOLD_STYLES). The modes' matches (match.py) pass their own
    `finish(g, h) -> over` and `deal(g) -> hand`.
    Returns (h, over). Without auto-fold this ends within the current or the next hand; auto-fold stops after
    MAX_HANDS_PER_POST hands so one request stays short."""
    dealt = 0
    while True:
        sim.bot_turns(h, style_map(g, h), rng, g["memory"])
        if not h.finished:
            if h.to_act != HERO:  # pragma: no cover - the bot code must hand back only on our turn
                raise RuntimeError(f"bots stopped on seat {h.to_act}")
            if dealt < MAX_HANDS_PER_POST and tv.should_autofold(h, autofold, rng, g["memory"], "sng"):
                engine.act(h, HERO, "fold")
                g["autofolded"].append(g["hand_no"])
                continue
            g["phase"] = "act"
            return h, False
        view = engine.public_view(h, HERO)
        if finish(g, h):
            return h, True
        if tv.played(view) or any(e["type"] == "show" and e["seat"] == HERO for e in view["log"]):
            g["phase"] = "result"
            return h, False
        g["notes"] = (g["notes"] + [summary(g, view, g["hand_no"])])[-2:]
        g["skipped"] += 1
        h = deal(g)
        dealt += 1


def raise_options(view) -> list[dict]:
    """The preset raises as the table draws them (sizes: betsizes.raise_options)."""
    return tv.raise_buttons(view)


# --- requests ------------------------------------------------------------------------------------------------------
def _store(request):
    return request.app.state.store


def _load(store, account_id, kind=KIND):
    """The saved game, migrated. A game that needed migrating is saved straight back, so its (new) id is stable."""
    g = store.load_game(account_id, kind)
    if g is None:
        return None
    if g.get("v") != VERSION:
        migrate(g)
        store.save_game(account_id, kind, g)
    return g


def _home_redirect(path="/play"):
    return tv.redirect(path)


def play(request):
    acct = require_account(request)
    store = _store(request)
    g = _load(store, acct.id)
    autofold = tv.autofold_label(tv.autofold_style(store, acct.id))
    if not g:
        return render(request, "sng_new.html", account=acct, formats=FORMATS, autofold=autofold)
    h = engine.Hand.from_dict(g["hand"])
    return render(request, "table.html", account=acct, base="/play", cash=None, autofold=autofold,
                  **tv.table_context(g, h, prefs(request)["size"], request.query_params.get("more") == "1"))


def buyin(request):
    acct = require_account(request)
    store = _store(request)
    if store.load_game(acct.id, KIND):
        return _home_redirect()
    n = tv.to_int(request.query_params.get("seats"), 6)
    if n not in FORMATS:
        n = 6
    bank = store.bankroll(acct.id)
    return render(request, "sng_buyin.html", account=acct, seats=n, tiers=TIERS, ok=affordable(bank),
                  default=default_tier(bank), prizes={t: prizes(n, t) for t in TIERS},
                  need={t: int(t / MAX_SHARE) for t in TIERS})


@tv.posted
def start(request, form):
    acct = require_account(request)
    store = _store(request)
    n, tier = tv.to_int(form.get("seats")), tv.to_int(form.get("buyin"))
    if n not in FORMATS or tier not in TIERS:
        return _home_redirect()
    with store.transaction():
        if store.load_game(acct.id, KIND):  # already playing: a double tap starts nothing
            return _home_redirect()
        if tier not in affordable(store.bankroll(acct.id)):
            return _home_redirect(f"/play/buyin?seats={n}")
        g = new_game(n, tier)
        try:
            store.add_chips(acct.id, -tier, "sng_buyin", ref=g["id"])
        except InsufficientChips:
            return _home_redirect(f"/play/buyin?seats={n}")
        h = deal(g)
        h, over = advance(g, h, tv.rng(), tv.autofold_style(store, acct.id))
        return _save(store, acct.id, g, h, over)


def _save(store, account_id, g, h, over):
    """Save the game (inside the caller's transaction) and redirect to where it now stands."""
    g["hand"] = h.to_dict()
    tv.mark_shown(g, h)
    career.flush(store, account_id, g, cash=False)
    if not over:
        store.save_game(account_id, KIND, g)
        return _home_redirect()
    place, tied = finish_place(g)
    prize = prize_for(g, place, tied)
    if prize:
        store.add_chips(account_id, prize, "sng_prize", ref=g["id"])
    g.update(place=place, tied=tied, prize=prize, phase="over")
    career.record_sng(store, account_id, g)
    store.save_game(account_id, DONE_KIND, g)
    store.delete_game(account_id, KIND)
    return _home_redirect("/play/over")


@tv.posted
def act(request, form):
    acct = require_account(request)
    store = _store(request)
    a = str(form.get("a", ""))
    with store.transaction():
        g = _load(store, acct.id)
        if not g:
            return _home_redirect()
        h = engine.Hand.from_dict(g["hand"])
        if g["phase"] != "act" or tv.stale(g, h, form) or h.finished or h.to_act != HERO:
            return _home_redirect()
        if not apply_action(h, a):
            return _home_redirect()
        g["notes"], g["autofolded"], g["skipped"] = [], [], 0
        h, over = advance(g, h, tv.rng(), tv.autofold_style(store, acct.id))
        return _save(store, acct.id, g, h, over)


def apply_action(h, a: str) -> bool:
    """Apply the hero's button `a` ("fold", "check", "call" or "r<to>"). False (and nothing changed) if illegal."""
    try:
        if a in ("fold", "check", "call"):
            engine.act(h, HERO, a)
        elif a.startswith("r") and engine.legal(h).min_raise_to is not None and tv.to_int(a[1:]) is not None:
            engine.act(h, HERO, "raise", tv.to_int(a[1:]))
        else:
            return False
    except engine.IllegalAction:
        return False
    return True


@tv.posted
def next_hand(request, form):
    acct = require_account(request)
    store = _store(request)
    with store.transaction():
        g = _load(store, acct.id)
        if not g:
            return _home_redirect()
        h = engine.Hand.from_dict(g["hand"])
        if g["phase"] != "result" or tv.stale(g, h, form):
            return _home_redirect()
        g["notes"], g["autofolded"], g["skipped"] = [], [], 0
        h = deal(g)
        h, over = advance(g, h, tv.rng(), tv.autofold_style(store, acct.id))
        return _save(store, acct.id, g, h, over)


def last_hand(request):
    acct = require_account(request)
    store = _store(request)
    g = _load(store, acct.id) or _load(store, acct.id, DONE_KIND)
    over_ = bool(g and g.get("phase") == "over")
    return tv.last_hand_page(request, acct, g, "/play", "/play/over" if over_ else "/play",
                             "Results" if over_ else "Table")


def stats(request):
    acct = require_account(request)
    return tv.stats_page(request, acct, _load(_store(request), acct.id), "/play")


def over(request):
    acct = require_account(request)
    store = _store(request)
    if store.load_game(acct.id, KIND):
        return _home_redirect()
    g = _load(store, acct.id, DONE_KIND)
    if not g:
        return _home_redirect()
    h = engine.Hand.from_dict(g["hand"])
    view = engine.public_view(h, HERO)
    return render(request, "sng_over.html", account=acct, g=g, results=awards(g, view), hands=g["hand_no"])


# Where the picker may send you back to.
AUTOFOLD_BACK = ("/play", "/cash", "/cash/options", "/adventure", "/cup", "/tower", "/mix")


def _autofold_back(v) -> str:
    return v if v in AUTOFOLD_BACK else "/play"


@tv.posted
def autofold_set(request, form):
    """Set the auto-fold style and go straight back (to the table, usually). Nothing about the game changes: the
    new style is used from your next decision on."""
    acct = require_account(request)
    tv.set_autofold(_store(request), acct.id, str(form.get("style", "")))
    return _home_redirect(_autofold_back(str(form.get("back", ""))))


def autofold(request):
    """The one-screen auto-fold picker, reached from the table's top line (?back=/play or /cash)."""
    acct = require_account(request)
    return render(request, "autofold.html", account=acct, styles=tv.AUTOFOLD_STYLES,
                  current=tv.autofold_style(_store(request), acct.id),
                  back=_autofold_back(request.query_params.get("back")))


routes = [
    Route("/play", play),
    Route("/play/buyin", buyin),
    Route("/play/start", start, methods=["POST"]),
    Route("/play/act", act, methods=["POST"]),
    Route("/play/next", next_hand, methods=["POST"]),
    Route("/play/last", last_hand),
    Route("/play/stats", stats),
    Route("/play/over", over),
    Route("/play/autofold", autofold, methods=["GET"]),
    Route("/play/autofold", autofold_set, methods=["POST"]),
]
