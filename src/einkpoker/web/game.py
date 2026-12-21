"""The table: 2-, 3- and 6-seat sit-and-gos against labelled bots, played one tap at a time.

Routes (all under /play):
  GET  /play            the table if a game is running, otherwise the first setup screen (pick the format)
  GET  /play/buyin      second setup screen (pick the buy-in), ?seats=2|3|6
  POST /play/start      debit the buy-in and deal the first hand
  POST /play/act        your action: fold, check, call or a preset raise
  POST /play/next       from a hand's result, deal the next one
  GET  /play/last       the last hand's full history (public_view only), with the deck and salt revealed
  GET  /play/over       your place and prize when a sit-and-go ends (carries data-sng-over)
  GET/POST /play/autofold  the opt-in auto-fold setting

How a POST runs: inside one `store.transaction()` it loads the saved game, checks the form's hand and action
numbers against it (a stale form changes nothing and just redirects), applies your action, lets the bots act on the
server until it is your turn again or the hand ends, and saves the game. Then it redirects (PRG), so every tap is
one repaint.

Hidden cards never reach a page: templates only get what `public_view(h, HERO)` says, plus the deck and salt of a
finished hand on the last-hand page (that is the fairness check, docs/design.md section 8: before each hand the
table shows the first 8 hex chars of sha256(deck text + salt); afterwards the history reveals both).

Saved state (`store.save_game(account, "sng", ...)`) is a plain JSON dict: see `new_game()`.
"""
from __future__ import annotations

import hashlib
import random
import secrets

from starlette.responses import RedirectResponse
from starlette.routing import Route

from einkpoker.poker import engine
from einkpoker.poker.cards import fmt
from einkpoker.store import InsufficientChips
from einkpoker.web.accounts import require_account
from einkpoker.web.render import prefs, render

from einkpoker.poker import bots, ranges, sim

HERO = 0
KIND = "sng"  # the running sit-and-go
DONE_KIND = "sng_done"  # the last finished one, for /play/over
PREFS_KIND = "table_prefs"  # {"autofold": percent}
VERSION = 1

START_STACK = 1500
TIERS = (100, 250, 500, 1000)
MAX_SHARE = 0.20  # a buy-in may be at most 20% of the bankroll
FORMATS = (6, 3, 2)
PAYOUTS = {2: (100,), 3: (100,), 6: (65, 35)}  # percent of the prize pool by place
AUTOFOLD_STEPS = (0, 10, 20, 30, 40, 50, 60, 70)
MAX_HANDS_PER_POST = 200  # auto-folded or folded hands dealt in one request, at most


# --- deck and fairness ---------------------------------------------------------------------------------------------
def deck_text(deck) -> str:
    return " ".join(fmt(c) for c in deck)


def deck_hash(deck, salt: str) -> str:
    """sha256 of the deck as text ("Ah Kd ...", dealing order) followed directly by the salt, in hex."""
    return hashlib.sha256((deck_text(deck) + salt).encode()).hexdigest()


def shuffled_deck() -> list[int]:
    deck = list(range(52))
    secrets.SystemRandom().shuffle(deck)
    return deck


def autofolds(cards, pct: int) -> bool:
    """True for the worst `pct` percent of starting hands (Chen percentile, as the bots use)."""
    return pct > 0 and ranges.pct(cards[0], cards[1]) > 1 - pct / 100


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
        "id": secrets.token_hex(8),
        "n": n,
        "buyin": buyin,
        "names": [None] + names,  # seat 0 is you
        "styles": [None] + styles,
        "stacks": [START_STACK] * n,
        "button": sysrand.randrange(n),
        "hand_no": 0,
        "hand": None,  # engine.Hand.to_dict() of the hand being played (or just finished)
        "salt": None,
        "phase": "act",  # "act": your turn; "result": a hand you saw to showdown is over, tap Next
        "notes": [],  # one-line summaries of the last two hands skipped since your last action
        "skipped": 0,  # how many were skipped
        "last": None,  # {"no", "hand", "salt"} of the last finished hand
        "busted": [],  # [[seat, hand_no, start_stack]] in the order seats went out
        "memory": bots.new_memory(),  # what the bots have seen players do (public actions only)
    }


def style_map(g, h) -> dict:
    return {s: g["styles"][s] for s in range(g["n"]) if s != HERO and h.in_hand[s]}


def deal(g):
    g["hand_no"] += 1
    if g["hand_no"] > 1:
        g["button"] = sim.next_button(g["stacks"], g["button"])
    sb, bb = sim.blinds(g["hand_no"] - 1)
    deck = shuffled_deck()
    salt = secrets.token_hex(16)
    h = engine.new_hand(g["stacks"], g["button"], sb, bb, deck)
    g["salt"] = salt
    g["hash"] = deck_hash(deck, salt)[:8]
    return h


def name(g, s) -> str:
    if s == HERO:
        return "You"
    n = g["names"][s]
    return n if n.startswith("Bot") else f"Bot · {n}"  # bots are always labelled


def _finish_hand(g, h) -> bool:
    """Book a finished hand. Returns True when the sit-and-go is over for you."""
    bots.observe(g["memory"], h)
    g["stacks"] = list(h.stacks)
    g["last"] = {"no": g["hand_no"], "hand": h.to_dict(), "salt": g["salt"]}
    for s in range(g["n"]):
        if h.start_stacks[s] > 0 and h.stacks[s] == 0:
            g["busted"].append([s, g["hand_no"], h.start_stacks[s]])
    alive = sum(1 for x in g["stacks"] if x > 0)
    return g["stacks"][HERO] == 0 or alive == 1


def place_of(g) -> int:
    alive = sum(1 for x in g["stacks"] if x > 0)
    if g["stacks"][HERO] > 0:
        return 1
    mine = next(b for b in g["busted"] if b[0] == HERO)
    same = [b for b in g["busted"] if b[1] == mine[1] and b[0] != HERO and b[2] > mine[2]]
    return alive + 1 + len(same)


def advance(g, h, rng, autofold_pct: int):
    """Run the table until you have a decision, a hand you played to showdown is over, or the game ends.
    Returns (h, over). Without auto-fold this ends within the current or the next hand; auto-fold stops after
    MAX_HANDS_PER_POST hands so one request stays short."""
    dealt = 0
    while True:
        sim.bot_turns(h, style_map(g, h), rng, g["memory"])
        if not h.finished:
            if h.to_act != HERO:  # pragma: no cover - the bot code must hand back only on our turn
                raise RuntimeError(f"bots stopped on seat {h.to_act}")
            lg = engine.legal(h)
            if (h.street == "preflop" and not lg.can_check and dealt < MAX_HANDS_PER_POST
                    and autofolds(h.hole[HERO], autofold_pct)):
                engine.act(h, HERO, "fold")
                g.setdefault("autofolded", []).append(g["hand_no"])
                continue
            g["phase"] = "act"
            return h, False
        view = engine.public_view(h, HERO)
        if _finish_hand(g, h):
            return h, True
        if any(e["type"] == "show" and e["seat"] == HERO for e in view["log"]):
            g["phase"] = "result"
            return h, False
        g["notes"] = (g["notes"] + [summary(g, view, g["hand_no"])])[-2:]
        g["skipped"] = g.get("skipped", 0) + 1
        h = deal(g)
        dealt += 1


# --- describing hands ------------------------------------------------------------------------------------------------
def chips(n) -> str:
    return f"{n:,}"


def cards_text(cards) -> str:
    return " ".join(c if isinstance(c, str) else fmt(c) for c in cards)


def awards(g, view) -> list[str]:
    """'Bot · Mabel wins 600 with two pair, kings and nines', one line per winner (their pots added up), yours
    first, then the biggest."""
    won, how, side_only = {}, {}, {}
    for e in view["log"]:
        if e["type"] != "award":
            continue
        for s, amt in zip(e["seats"], e["amounts"], strict=True):
            won[s] = won.get(s, 0) + amt
            how.setdefault(s, e["hand"])
            side_only[s] = side_only.get(s, True) and e["pot"] != 0
    out = []
    for s, amt in sorted(won.items(), key=lambda x: (x[0] != HERO, -x[1])):  # yours first, then biggest
        verb = "win" if s == HERO else "wins"
        pot = " (side pot)" if side_only[s] else ""
        tail = f" with {how[s]}" if how[s] else ""
        out.append(f"{name(g, s)} {verb} {chips(amt)}{pot}{tail}.")
    return out


def summary(g, view, no) -> str:
    """One line for a hand you didn't see to the end."""
    folded = view["folded"][HERO]
    auto = no in g.get("autofolded", [])
    mine = view["hole"][HERO]
    head = f"Hand {no}: "
    if folded:
        head += f"auto-folded {cards_text(mine)}. " if auto and mine else "you folded. "
    return head + " ".join(awards(g, view))


ACTION_WORDS = {"fold": "folded", "check": "checked", "call": "called", "bet": "bet", "raise": "raised to"}


def seat_rows(g, view) -> list[dict]:
    """One row per seat, as text, for the table screen."""
    last = {}
    for e in view["log"]:
        if e["type"] == "blind":
            last[e["seat"]] = f"posted {chips(e['amount'])}"
        elif e["type"] == "action":
            w = ACTION_WORDS[e["action"]]
            amt = e.get("to") if e["action"] in ("bet", "raise") else e["amount"]
            last[e["seat"]] = w if e["action"] in ("fold", "check") else f"{w} {chips(amt)}"
            if e.get("all_in"):
                last[e["seat"]] += ", all in"
        elif e["type"] == "board":
            last = {s: v for s, v in last.items() if v == "folded" or v.endswith("all in")}
    won, shown = {}, {}
    if view["finished"]:
        for e in view["log"]:
            if e["type"] == "award":
                for s, a in zip(e["seats"], e["amounts"], strict=True):
                    won[s] = won.get(s, 0) + a
            elif e["type"] == "show":
                shown[s := e["seat"]] = e["category"]
    rows = []
    for s in range(view["n"]):
        out = not view["in_hand"][s]
        if out:
            act = "out"
        elif s in won:
            act = f"won {chips(won[s])}"
        elif s in shown:
            act = shown[s]
        elif view["to_act"] == s:
            act = "to act"
        else:
            act = last.get(s, "")
        hole = view["hole"][s]
        rows.append({
            "seat": s, "name": name(g, s), "stack": view["stacks"][s], "button": s == view["button"],
            "act": act, "to_act": view["to_act"] == s, "out": out, "folded": view["folded"][s],
            "shown": cards_text(hole) if hole and s != HERO else "",
        })
    return rows


def raise_options(view) -> list[dict]:
    """Preset raises for the upper button row, left to right: all in (furthest from the thumb), pot, 1/2 pot, min."""
    lg = view["legal"]
    if not lg or lg["min_raise_to"] is None:
        return []
    lo, hi = lg["min_raise_to"], lg["max_raise_to"]
    cur, owe = view["cur"], lg["call_amount"]
    base = view["pot_total"] + owe
    word = "Bet" if cur == 0 else "Raise"
    picks = [("Min", lo), ("1/2 pot", cur + base // 2), ("Pot", cur + base)]
    opts, seen = [], {hi}
    for label, to in picks:
        if lo <= to < hi and to not in seen:
            seen.add(to)
            opts.append({"label": label, "to": to, "word": word})
    opts.append({"label": "All in", "to": hi, "word": word})
    return list(reversed(opts))


def history_lines(g, view) -> list[str]:
    """The whole hand as short text lines."""
    out = []
    for e in view["log"]:
        t = e["type"]
        if t == "start":
            out.append(f"Blinds {chips(e['sb'])}/{chips(e['bb'])}. Button: {name(g, e['button'])}.")
        elif t == "blind":
            out.append(f"{name(g, e['seat'])} {'post' if e['seat'] == HERO else 'posts'} "
                       f"{'small' if e['blind'] == 'sb' else 'big'} blind {chips(e['amount'])}"
                       f"{', all in' if e['all_in'] else ''}.")
        elif t == "deal" and e["seat"] == HERO and e["cards"]:
            out.append(f"You get {cards_text(e['cards'])}.")
        elif t == "action":
            w = ACTION_WORDS[e["action"]]
            amt = e.get("to") if e["action"] in ("bet", "raise") else e["amount"]
            txt = w if e["action"] in ("fold", "check") else f"{w} {chips(amt)}"
            out.append(f"{name(g, e['seat'])} {txt}{', all in' if e['all_in'] else ''}.")
        elif t == "uncalled":
            out.append(f"{chips(e['amount'])} uncalled, back to {name(g, e['seat'])}.")
        elif t == "board":
            out.append(f"{e['street'].capitalize()}: {cards_text(e['board'])}")
        elif t == "show":
            who = name(g, e["seat"])
            out.append(f"{who} {'show' if e['seat'] == HERO else 'shows'} {cards_text(e['cards'])}: {e['hand']}.")
    out.extend(awards(g, view))
    return out


# --- requests ------------------------------------------------------------------------------------------------------
def _store(request):
    return request.app.state.store


def _autofold_pct(store, account_id) -> int:
    p = store.load_game(account_id, PREFS_KIND) or {}
    v = p.get("autofold", 0)
    return v if v in AUTOFOLD_STEPS else 0


def _home_redirect(path="/play"):
    return RedirectResponse(path, status_code=303)


def _int(v, default=None):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def _rng():
    return random.Random(secrets.randbits(64))


async def play(request):
    acct = require_account(request)
    store = _store(request)
    g = store.load_game(acct.id, KIND)
    if not g:
        return render(request, "sng_new.html", account=acct, formats=FORMATS, autofold=_autofold_pct(store, acct.id))
    h = engine.Hand.from_dict(g["hand"])
    view = engine.public_view(h, HERO)
    return render(request, "table.html", account=acct, g=g, view=view, rows=seat_rows(g, view),
                  raises=raise_options(view), board=cards_text(view["board"]),
                  mine=cards_text(view["hole"][HERO] or []), results=awards(g, view) if h.finished else [],
                  notes=g["notes"], more_notes=max(g.get("skipped", 0) - len(g["notes"]), 0),
                  blinds=(view["sb"], view["bb"]), autofold=_autofold_pct(store, acct.id))


async def buyin(request):
    acct = require_account(request)
    store = _store(request)
    if store.load_game(acct.id, KIND):
        return _home_redirect()
    n = _int(request.query_params.get("seats"), 6)
    if n not in FORMATS:
        n = 6
    bank = store.bankroll(acct.id)
    return render(request, "sng_buyin.html", account=acct, seats=n, tiers=TIERS, ok=affordable(bank),
                  default=default_tier(bank), prizes={t: prizes(n, t) for t in TIERS},
                  need={t: int(t / MAX_SHARE) for t in TIERS})


async def start(request):
    acct = require_account(request)
    store = _store(request)
    form = await request.form()
    n, tier = _int(form.get("seats")), _int(form.get("buyin"))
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
        h, over = advance(g, h, _rng(), _autofold_pct(store, acct.id))
        return _save(store, acct.id, g, h, over)


def _save(store, account_id, g, h, over):
    """Save the game (inside the caller's transaction) and redirect to where it now stands."""
    g["hand"] = h.to_dict()
    if not over:
        store.save_game(account_id, KIND, g)
        return _home_redirect()
    place = place_of(g)
    pay = prizes(g["n"], g["buyin"])
    prize = pay[place - 1] if place <= len(pay) else 0
    if prize:
        store.add_chips(account_id, prize, "sng_prize", ref=g["id"])
    g.update(place=place, prize=prize, phase="over")
    store.save_game(account_id, DONE_KIND, g)
    store.delete_game(account_id, KIND)
    return _home_redirect("/play/over")


def _stale(g, h, form) -> bool:
    return _int(form.get("hand")) != g["hand_no"] or _int(form.get("seq")) != h.seq


async def act(request):
    acct = require_account(request)
    store = _store(request)
    form = await request.form()
    a = str(form.get("a", ""))
    with store.transaction():
        g = store.load_game(acct.id, KIND)
        if not g:
            return _home_redirect()
        h = engine.Hand.from_dict(g["hand"])
        if g["phase"] != "act" or _stale(g, h, form) or h.finished or h.to_act != HERO:
            return _home_redirect()
        lg = engine.legal(h)
        try:
            if a in ("fold", "check", "call"):
                engine.act(h, HERO, a)
            elif a.startswith("r") and lg.min_raise_to is not None:
                to = _int(a[1:])
                engine.act(h, HERO, "raise", to)
            else:
                return _home_redirect()
        except engine.IllegalAction:
            return _home_redirect()
        g["notes"], g["autofolded"], g["skipped"] = [], [], 0
        h, over = advance(g, h, _rng(), _autofold_pct(store, acct.id))
        return _save(store, acct.id, g, h, over)


async def next_hand(request):
    acct = require_account(request)
    store = _store(request)
    form = await request.form()
    with store.transaction():
        g = store.load_game(acct.id, KIND)
        if not g:
            return _home_redirect()
        h = engine.Hand.from_dict(g["hand"])
        if g["phase"] != "result" or _stale(g, h, form):
            return _home_redirect()
        g["notes"], g["autofolded"], g["skipped"] = [], [], 0
        h = deal(g)
        h, over = advance(g, h, _rng(), _autofold_pct(store, acct.id))
        return _save(store, acct.id, g, h, over)


LINES_PER_PAGE = (15, 13, 12, 11)  # by text size (prefs.size)


async def last_hand(request):
    acct = require_account(request)
    store = _store(request)
    g = store.load_game(acct.id, KIND) or store.load_game(acct.id, DONE_KIND)
    back = "/play/over" if g and g.get("phase") == "over" else "/play"
    if not g or not g.get("last"):
        return render(request, "message.html", account=acct, heading="Last hand",
                      message="No hand has been played yet.", back=back)
    last = g["last"]
    h = engine.Hand.from_dict(last["hand"])
    view = engine.public_view(h, HERO)
    lines = history_lines(g, view)
    per = LINES_PER_PAGE[prefs(request)["size"]]
    pages = [lines[i:i + per] for i in range(0, len(lines), per)] + [None]  # the last page: the deck check
    p = min(max(_int(request.query_params.get("p"), 1), 1), len(pages))
    return render(request, "last_hand.html", account=acct, no=last["no"], lines=pages[p - 1], page=p,
                  pages=len(pages), back=back, deck=deck_text(h.deck), salt=last["salt"],
                  full_hash=deck_hash(h.deck, last["salt"]))


async def over(request):
    acct = require_account(request)
    store = _store(request)
    if store.load_game(acct.id, KIND):
        return _home_redirect()
    g = store.load_game(acct.id, DONE_KIND)
    if not g:
        return _home_redirect()
    h = engine.Hand.from_dict(g["hand"])
    view = engine.public_view(h, HERO)
    return render(request, "sng_over.html", account=acct, g=g, results=awards(g, view), hands=g["hand_no"])


async def autofold(request):
    acct = require_account(request)
    store = _store(request)
    if request.method == "POST":
        form = await request.form()
        pct = _int(form.get("pct"))
        if pct in AUTOFOLD_STEPS:
            store.save_game(acct.id, PREFS_KIND, {"autofold": pct})
        return _home_redirect("/play/autofold")
    return render(request, "autofold.html", account=acct, steps=AUTOFOLD_STEPS, pct=_autofold_pct(store, acct.id))


routes = [
    Route("/play", play),
    Route("/play/buyin", buyin),
    Route("/play/start", start, methods=["POST"]),
    Route("/play/act", act, methods=["POST"]),
    Route("/play/next", next_hand, methods=["POST"]),
    Route("/play/last", last_hand),
    Route("/play/over", over),
    Route("/play/autofold", autofold, methods=["GET", "POST"]),
]
