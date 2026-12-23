"""What the sit-and-go and the cash tables share: the deck check, auto-fold, and turning a hand into text rows.

Everything here reads a table dict `g` only for `g["names"]` (seat 0 is you, None) and `g.get("autofolded")`, and a
hand only through `table_view(h)`: `engine.public_view(h, HERO)` while it's being played, so hidden cards never reach a
page, and with everyone's cards face up once it's over (rob, 2026-12-22: "show all hands at end of hand"). That's fine
because every other player is a bot, and bots only ever see public_view.
"""
from __future__ import annotations

import hashlib
import random
import secrets

from starlette.concurrency import run_in_threadpool
from starlette.responses import RedirectResponse

from einkpoker.poker import bots, engine, evaluate, ranges
from einkpoker.poker.cards import RANKS, fmt
from einkpoker.web import betsizes, hud
from einkpoker.web.render import prefs, render

HERO = 0
PREFS_KIND = "table_prefs"  # {"autofold": style key}, shared by every table
# Auto-fold styles, tightest last but one: (key, label, the bot style whose preflop code decides, one-line blurb).
# Each folds your hand before the flop only where that bot style would fold it (bots.preflop_folds).
AUTOFOLD_STYLES = (
    ("off", "Off", None, "Every decision is yours."),
    ("nit", "Nit", "nit", "Plays only strong hands."),
    ("tight", "Tight", "tag", "A solid, tight-aggressive range."),
    ("regular", "Regular", "shark", "A little wider, like a good regular."),
    ("loose", "Loose", "lag", "Plays lots of hands, most of all late."),
)
AUTOFOLD_KEYS = tuple(k for k, *_ in AUTOFOLD_STYLES)
# Share of 6-max hands (75bb, before the flop, BB checks included) each style folds, measured with bots at the
# table. Used once, to move the old "fold the worst N%" setting to the nearest style.
AUTOFOLD_SHARE = {"nit": 0.84, "tight": 0.78, "regular": 0.76, "loose": 0.70}
NEVER_AUTOFOLD_TOP = 0.03  # AA-JJ and AK are never auto-folded, whatever an all-in equity sample says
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


def autofold_label(key: str) -> str:
    return next(label for k, label, *_ in AUTOFOLD_STYLES if k == key)


def autofold_key(v) -> str:
    """A saved auto-fold setting as a style key. Older saves hold a percent ("fold the worst N%"): 0 is Off, and
    any other percent becomes the style whose fold share is nearest."""
    if v in AUTOFOLD_KEYS:
        return v
    if isinstance(v, int) and not isinstance(v, bool) and v > 0:
        return min(AUTOFOLD_SHARE, key=lambda k: abs(AUTOFOLD_SHARE[k] - v / 100))
    return "off"


def should_autofold(h, key: str, rng, memory=None, mode="sng") -> bool:
    """Fold for you before the flop when your auto-fold style would fold this hand in this exact spot. Only at your
    first decision of a hand (once you've called or raised, the hand is yours to play), never a free check, never
    after the flop, never AA-JJ or AK."""
    style = next((bot for k, _, bot, _ in AUTOFOLD_STYLES if k == key), None)
    if style is None or h.finished or h.street != "preflop" or h.to_act != HERO:
        return False
    if any(e["type"] == "action" and e["seat"] == HERO for e in h.log):
        return False
    a, b = h.hole[HERO]
    if ranges.pct(a, b) <= NEVER_AUTOFOLD_TOP:
        return False
    return bots.preflop_folds(h, HERO, style, rng, memory, mode)


def table_view(h) -> dict:
    """What the pages may show of a hand: public_view while it runs, and every dealt hand once it's finished."""
    view = engine.public_view(h, HERO)
    if h.finished:
        view["hole"] = [list(c) if c is not None else None for c in h.hole]
    return view


def tipped_cards(g, h) -> dict[int, str]:
    """The one exception to public_view while a hand runs: the first card of players whose hand a mode's rule tips
    (match.py: the Face up twist, everyone, and the Peek helper, one player in one hand). {seat: "Kh"}. The bots
    never see these."""
    if h.finished:
        return {}
    peek = g.get("peek") or {}
    seats = range(1, h.n) if g.get("face_up") else [peek["seat"]] if peek.get("hand") == g.get("hand_no") else []
    return {s: fmt(h.hole[s][0]) for s in seats if h.hole[s]}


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


def played(view) -> bool:
    """You were in this hand: you put chips in voluntarily (a call, bet or raise), or you saw a flop (from the big
    blind). A hand like that ends on its result page, even when nobody showed down."""
    if not view["in_hand"][HERO]:
        return False
    for e in view["log"]:
        if e["type"] == "action" and e["seat"] == HERO and e["action"] in ("call", "bet", "raise"):
            return True
    flop = any(e["type"] == "board" for e in view["log"])
    return flop and folded_on(view) != "preflop"


def folded_on(view, seat: int = HERO) -> str | None:
    """The street a player (you, by default) folded on, or None."""
    return next((e["street"] for e in view["log"]
                 if e["type"] == "action" and e["seat"] == seat and e["action"] == "fold"), None)


def street_phrase(street: str) -> str:
    return "before the flop" if street == "preflop" else f"on the {street}"


def result_lines(g, view) -> list[str]:
    """A finished hand's result for the table: the awards, and, when nobody showed down, how it ended
    ("Everyone folded, you win 120.", "Mabel wins 300, you folded on the river.")."""
    lines = awards(g, view)
    if not lines:
        return lines
    showdown = any(e["type"] == "show" for e in view["log"])
    fold = folded_on(view)
    if not showdown:
        won = {s for e in view["log"] if e["type"] == "award" for s in e["seats"]}
        if HERO in won and len(won) == 1:
            total = sum(a for e in view["log"] if e["type"] == "award" for a in e["amounts"])
            return [f"Everyone folded, you win {chips(total)}."]
        if fold:
            lines[0] = f"{lines[0][:-1]}, you folded {street_phrase(fold)}."
            return lines
    if fold:
        lines.append(f"You folded {street_phrase(fold)}.")
    return lines


_N = ("two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "jack", "queen", "king", "ace")
_P = ("twos", "threes", "fours", "fives", "sixes", "sevens", "eights", "nines", "tens", "jacks", "queens", "kings",
      "aces")


def short_words(rank) -> str:
    """evaluate.describe() without kickers, for the larger text sizes: 'pair of aces', 'kings full of nines'."""
    cat, r = rank[0], rank[1:]
    if cat == 8:
        return "royal flush" if r[0] == 12 else "straight flush"
    if cat == 7:
        return f"four {_P[r[0]]}"
    if cat == 6:
        return f"{_P[r[0]]} full of {_P[r[1]]}"
    if cat in (5, 4):
        return f"{'flush' if cat == 5 else 'straight'}, {_N[r[0]]} high"
    if cat == 3:
        return f"three {_P[r[0]]}"
    if cat == 2:
        return f"two pair, {_P[r[0]]} and {_P[r[1]]}"
    if cat == 1:
        return f"pair of {_P[r[0]]}"
    return f"{_N[r[0]]} high"


def tiny_words(rank) -> str:
    """The shortest form, for the largest text sizes: at most 15 characters ('two pair, Q-7', 'kings full')."""
    cat, r = rank[0], rank[1:]
    if cat == 8:
        return "royal flush" if r[0] == 12 else "straight flush"
    if cat == 7:
        return f"four {_P[r[0]]}"
    if cat == 6:
        return f"{_P[r[0]]} full"
    if cat in (5, 4):
        return f"{RANKS[r[0]]}-high {'flush' if cat == 5 else 'straight'}"
    if cat == 3:
        return f"three {_P[r[0]]}"
    if cat == 2:
        return f"two pair, {RANKS[r[0]]}-{RANKS[r[1]]}"
    if cat == 1:
        return f"pair of {_P[r[0]]}"
    return f"{_N[r[0]]} high"


# The You line ("You  Qh 7d  <words>  Pot 123,456") has room for this many characters of words at text sizes
# 0 and 1, with a six-figure pot (test_table_fit checks the worst case). Larger sizes always get tiny_words().
WORDS_ROOM = (26, 22)


def hand_words(view) -> tuple[str, str, str, str]:
    """Your best hand so far in words, one string per text size (prefs size 0..3): evaluate.describe() when it
    fits, else without the kicker (short_words), else tiny_words. Before the flop, "pocket pair" for a pair and
    nothing otherwise; nothing once you've folded."""
    hole = view["hole"][HERO]
    if not hole or view["folded"][HERO]:
        return ("",) * 4
    if not view["board"]:
        return ("pocket pair" if hole[0] >> 2 == hole[1] >> 2 else "",) * 4
    rank = evaluate.rank7(list(hole) + list(view["board"]))
    full, short, tiny = evaluate.describe(rank), short_words(rank), tiny_words(rank)
    z0 = full if len(full) <= WORDS_ROOM[0] else short
    z1 = next(w for w in (full, short, tiny) if len(w) <= WORDS_ROOM[1] or w is tiny)
    return z0, z1, tiny, tiny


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
        stats, hands = hud.short(g.get("hud") or {}, s) if s != HERO else ("", 0)
        rows.append({
            "stats": stats, "hands": hands,
            "seat": s, "name": name(g, s), "stack": view["stacks"][s], "button": s == view["button"],
            "act": act, "to_act": view["to_act"] == s, "out": out, "folded": view["folded"][s],
            "shown": cards_text(hole) if hole and s != HERO else "",
            "act_short": short,  # what's left of `act` beside shown cards at the larger text sizes
        })
    return rows


def raise_buttons(view, most: int = betsizes.MOST) -> list[dict]:
    """The preset raises (betsizes.raise_options) as the template draws them."""
    word = betsizes.bet_word(view)
    return [{"label": label, "to": to, "word": word, "amount": betsizes.amount_text(view, label, to)}
            for label, to in betsizes.raise_options(view, view["legal"], view["bb"], most)]


def history_lines(g, view) -> list[str]:
    """The whole hand as short text lines, ending (once it's over) with the cards nobody had to show."""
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
        elif t == "swap":
            out.append(f"You swap {cards_text(e['old'])} for {cards_text(e['cards'])}." if e["cards"]
                       else f"{name(g, e['seat'])} swaps two cards.")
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
    showed = {e["seat"] for e in view["log"] if e["type"] == "show"}
    for s, hole in enumerate(view["hole"]):
        if view["finished"] and hole and s != HERO and s not in showed:
            fold = folded_on(view, s)
            out.append(f"{name(g, s)} had {cards_text(hole)}{f', folded {street_phrase(fold)}' if fold else ''}.")
    return out


def table_context(g, h, size: int = 0, more: bool = False) -> dict:
    """What table.html needs for the hand being played (or just finished). The two larger text sizes have room for
    one row of raises: the likeliest ones, and a More button that shows every size in place of the seats (`more`)."""
    view = table_view(h)
    every = raise_buttons(view)
    few = raise_buttons(view, betsizes.FEW) if size >= 2 else every
    can_more = len(few) < len(every)
    more = more and can_more
    rows = seat_rows(g, view)
    for r in rows:
        if r["seat"] in (tipped := tipped_cards(g, h)):
            r["shown"] = f"{tipped[r['seat']]} ??"
    return dict(g=g, view=view, deck_no=g["hash"] if not h.finished else shown_hash(g),
                rows=rows, raises=every if more else few,
                more="less" if more else ("more" if can_more else ""),
                board=cards_text(view["board"]), mine=cards_text(view["hole"][HERO] or []), desc=hand_words(view),
                results=result_lines(g, view) if h.finished else [], notes=g["notes"],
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


def autofold_style(store, account_id) -> str:
    """Your auto-fold style key ("off", "nit", ...), shared by every table."""
    p = store.load_game(account_id, PREFS_KIND) or {}
    return autofold_key(p.get("autofold", "off"))


def set_autofold(store, account_id, key) -> None:
    if key in AUTOFOLD_KEYS:
        p = store.load_game(account_id, PREFS_KIND) or {}
        p["autofold"] = key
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


def stats_page(request, account, g, back: str):
    """The stats page: everyone at the table, you first."""
    if not g:
        return redirect(back)
    stats = g.get("hud") or {}
    rows = [dict(hud.row(stats, s), name=name(g, s)) for s in range(g["n"]) if g["stacks"][s] > 0 or s == HERO]
    return render(request, "stats.html", account=account, rows=rows, back=back)


def last_hand_page(request, account, g, base: str, back: str, back_label: str):
    """The last finished hand of `g` (g["last"]), page by page, then the deck check."""
    if not g or not g.get("last"):
        return render(request, "message.html", account=account, heading="Last hand",
                      message="No hand has been played yet.", back=back)
    last = g["last"]
    names = last.get("names") or g["names"]  # the seats as they were (cash table bots come and go)
    h = engine.Hand.from_dict(last["hand"])
    view = table_view(h)
    lines = history_lines({**g, "names": names}, view)
    pages = paginate(lines, prefs(request)["size"]) + [None]  # the last page: the deck check
    p = min(max(to_int(request.query_params.get("p"), 1), 1), len(pages))
    return render(request, "last_hand.html", account=account, no=last["no"], lines=pages[p - 1], page=p,
                  pages=len(pages), back=back, back_label=back_label, base=base, deck=deck_text(h.deck),
                  salt=last["salt"], full_hash=deck_hash(h.deck, last["salt"]), shown=last.get("shown"))
