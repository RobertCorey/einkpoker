"""What the sit-and-go and the cash tables share: the deck check, auto-fold, and turning a hand into text rows.

Everything here reads a table dict `g` only for `g["names"]` (seat 0 is you, None) and `g.get("autofolded")`, and a
hand only through `engine.public_view(h, HERO)`, so hidden cards never reach a page.
"""
from __future__ import annotations

import hashlib
import random
import secrets

from starlette.concurrency import run_in_threadpool
from starlette.responses import RedirectResponse

from einkpoker.poker import engine, ranges
from einkpoker.poker.cards import fmt
from einkpoker.web import betsizes
from einkpoker.web.render import prefs, render

HERO = 0
PREFS_KIND = "table_prefs"  # {"autofold": percent}, shared by every table
AUTOFOLD_STEPS = (0, 10, 20, 30, 40, 50, 60, 70)
# Hand history pages, by text size (prefs.size): screen rows per page, and characters per row (a little under what
# fits, in the stand-in font). A long line costs as many rows as it wraps to.
ROWS_PER_PAGE = (15, 14, 12, 11)
CHARS_PER_ROW = (56, 50, 44, 40)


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


def new_hand(g, stacks, button, sb, bb):
    """Deal a hand from a fresh deck, recording the salt and the deck hash the table shows."""
    deck = shuffled_deck()
    g["salt"] = secrets.token_hex(16)
    g["hash"] = deck_hash(deck, g["salt"])[:8]
    return engine.new_hand(stacks, button, sb, bb, deck)


def mark_shown(g, h) -> None:
    """Call when saving: the saved hand is the one the next page shows. If it's still being played, its Deck # is
    on screen before the cards are out, which is what makes the deck check mean something."""
    if not h.finished:
        g["shown_no"] = g["hand_no"]


def shown_hash(g) -> str | None:
    """The Deck # the table showed while the current hand was being played, or None if it was dealt and finished
    between two pages (auto-folded, dealt on after a fold, or played out after you were all in) and so never shown
    in time."""
    return g["hash"] if g.get("shown_no") == g["hand_no"] else None


def autofolds(cards, pct: int) -> bool:
    """True for the worst `pct` percent of starting hands (Chen percentile, as the bots use)."""
    return pct > 0 and ranges.pct(cards[0], cards[1]) > 1 - pct / 100


def should_autofold(h, pct: int) -> bool:
    return h.street == "preflop" and not engine.legal(h).can_check and autofolds(h.hole[HERO], pct)


# --- describing hands ------------------------------------------------------------------------------------------------
def chips(n) -> str:
    return f"{n:,}"


def cards_text(cards) -> str:
    return " ".join(c if isinstance(c, str) else fmt(c) for c in cards)


def name(g, s) -> str:
    if s == HERO:
        return "You"
    n = g["names"][s]
    return n[len("Bot · "):] if n.startswith("Bot · ") else n  # plain names (rob, 2026-12-20); older saves had a prefix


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
                shown[e["seat"]] = e["category"]
    rows = []
    for s in range(view["n"]):
        out = not view["in_hand"][s]
        short = ""
        if out:
            act = "out"
        elif s in won:
            act = f"won {chips(won[s])}"
            short = "won"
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
            "act_short": short,  # what's left of `act` beside shown cards at the larger text sizes
        })
    return rows


def raise_buttons(view) -> list[dict]:
    """The preset raises (betsizes.raise_options) as the template draws them."""
    word = betsizes.bet_word(view)
    return [{"label": label, "to": to, "word": word, "amount": betsizes.amount_text(view, label, to)}
            for label, to in betsizes.raise_options(view, view["legal"], view["bb"])]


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


def table_context(g, h) -> dict:
    """What table.html needs for the hand being played (or just finished)."""
    view = engine.public_view(h, HERO)
    return dict(g=g, view=view, deck_no=g["hash"] if not h.finished else shown_hash(g),
                rows=seat_rows(g, view), raises=raise_buttons(view),
                board=cards_text(view["board"]), mine=cards_text(view["hole"][HERO] or []),
                results=awards(g, view) if h.finished else [], notes=g["notes"],
                more_notes=max(g.get("skipped", 0) - len(g["notes"]), 0), blinds=(view["sb"], view["bb"]))


# --- requests ------------------------------------------------------------------------------------------------------
def posted(fn):
    """A POST handler `fn(request, form)`: the form is read on the event loop, then the work (sqlite, the bots'
    Monte Carlo) runs in the thread pool so it doesn't block other requests. GET handlers are plain `def`, which
    Starlette runs in the thread pool by itself."""
    async def handler(request):
        form = await request.form()
        return await run_in_threadpool(fn, request, form)
    handler.__name__ = fn.__name__
    handler.__doc__ = fn.__doc__
    return handler


def redirect(path: str):
    return RedirectResponse(path, status_code=303)


def to_int(v, default=None):
    try:
        return int(v)
    except (TypeError, ValueError):
        return default


def rng():
    return random.Random(secrets.randbits(64))


def autofold_pct(store, account_id) -> int:
    p = store.load_game(account_id, PREFS_KIND) or {}
    v = p.get("autofold", 0)
    return v if v in AUTOFOLD_STEPS else 0


def set_autofold(store, account_id, pct) -> None:
    if pct in AUTOFOLD_STEPS:
        p = store.load_game(account_id, PREFS_KIND) or {}
        p["autofold"] = pct
        store.save_game(account_id, PREFS_KIND, p)


def stale(g, h, form) -> bool:
    """A form is current only if it names this table (its id: hand and action numbers restart at every new table)
    and this hand's action number."""
    return (str(form.get("game", "")) != g["id"] or to_int(form.get("hand")) != g["hand_no"]
            or to_int(form.get("seq")) != h.seq)


def paginate(lines: list[str], size: int) -> list[list[str]]:
    """Split history lines into pages that fit the screen at text size `size`."""
    rows, cpl = ROWS_PER_PAGE[size], CHARS_PER_ROW[size]
    pages, page, used = [], [], 0
    for line in lines:
        cost = max(1, -(-len(line) // cpl))
        if page and used + cost > rows:
            pages.append(page)
            page, used = [], 0
        page.append(line)
        used += cost
    if page:
        pages.append(page)
    return pages


def last_hand_page(request, account, g, base: str, back: str, back_label: str):
    """The last finished hand of `g` (g["last"]), page by page, then the deck check."""
    if not g or not g.get("last"):
        return render(request, "message.html", account=account, heading="Last hand",
                      message="No hand has been played yet.", back=back)
    last = g["last"]
    names = last.get("names") or g["names"]  # the seats as they were (cash table bots come and go)
    h = engine.Hand.from_dict(last["hand"])
    view = engine.public_view(h, HERO)
    lines = history_lines({**g, "names": names}, view)
    pages = paginate(lines, prefs(request)["size"]) + [None]  # the last page: the deck check
    p = min(max(to_int(request.query_params.get("p"), 1), 1), len(pages))
    return render(request, "last_hand.html", account=account, no=last["no"], lines=pages[p - 1], page=p,
                  pages=len(pages), back=back, back_label=back_label, base=base, deck=deck_text(h.deck),
                  salt=last["salt"], full_hash=deck_hash(h.deck, last["salt"]), shown=last.get("shown"))
