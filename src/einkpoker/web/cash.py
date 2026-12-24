"""Cash nights against bots: 6-max or heads-up, in five rooms with blinds from 1/2 to 25/50.

A night is NIGHT_HANDS hands, then the table closes and you cash out (rob, 2026-12-24: "a sense of beginning and
ending"). Finish a whole night ahead and you've beaten that room; you can still get up early, but it doesn't count.

Routes (all under /cash):
  GET  /cash           your table if you're seated, otherwise the lobby (stakes as buttons, ?seats=2 for heads-up)
  POST /cash/sit       debit a 100 big blind buy-in (ledger reason cash_buyin) and deal the first hand
  POST /cash/act       your action: fold, check, call or a preset raise (betsizes.raise_options)
  POST /cash/next      from a hand's result, deal the next one (not after the night's last hand)
  POST /cash/topup     top up to 100 big blinds: now if you're busted, otherwise before the next hand
  POST /cash/leave     fold your hand if one is running, credit your chips behind (cash_out) and stand up
  GET  /cash/over      how the last night went
  GET  /cash/last      the last hand's history and deck check, as on the sit-and-go
  GET  /cash/stats     everyone's stats at this table (hud.py)
  GET/POST /cash/options  auto top-up (auto-fold is on the table's top line: /play/autofold?back=/cash)

Chips. Your buy-in and top-ups leave the ledger when you bring them and your stack comes back when you leave, so at
every moment `bankroll + g["stacks"][HERO] == everything granted + g["net"]` (plus earlier sessions' results), where
`g["stacks"]` are the stacks at the start of the hand being played (or at the end of the last one). Bots' chips are
the house's, not the ledger's: each bot sits with 100 big blinds, and `g["house_net"]` keeps what the bots have won
or lost at this table.

Bots. Five (or one, heads-up), each with a style. A bot that busts or drops below 40 big blinds stands up
after the hand, as does one that has run its stack above 250 big blinds or whose `leave_after` hands are up; a new
bot with a new name and a different style takes the seat with 100 big blinds, and the bots' memory of that seat is
wiped. Memory of the other seats is kept across
hands for as long as the table runs.

Forms. Every table form carries the table's id, the hand number and the action number; anything else is stale and
changes nothing. A new table has a new id, so a page from an old table can't act at the next one.

Saved state: `store.save_game(account, "cash", ...)`, a plain JSON dict (see `new_table()`, `migrate()`).
"""
from __future__ import annotations

import secrets

from starlette.routing import Route

from einkpoker.poker import bots, engine, sim
from einkpoker.store import InsufficientChips
from einkpoker.web import career, hud
from einkpoker.web import tableview as tv
from einkpoker.web.accounts import require_account
from einkpoker.web.game import apply_action
from einkpoker.web.render import prefs, render
from einkpoker.web.tableview import HERO

KIND = "cash"  # the table you're seated at
STATS_KIND = "cash_stats"  # {"autotopup", "max_bb", "sessions", "hands", "net", "house_net", "last",
#                            "won": {big blind: nights finished ahead}}
VERSION = 3  # 2: "hud", 3: "until"

STAKES = ((1, 2), (2, 4), (5, 10), (10, 20), (25, 50))
FORMATS = (6, 2)  # 6-max (the default) and heads-up
NIGHT_HANDS = 60  # 20 to 30 minutes, like a sit-and-go
BUYIN_BB = 100  # everyone sits with 100 big blinds
BUYINS_NEEDED = 5  # your bankroll must cover this many buy-ins to sit
TOPUP_BELOW_BB = 50  # top-up is offered below this many big blinds
BOT_LEAVES_BELOW_BB = 40
BOT_LEAVES_ABOVE_BB = 250  # a bot that has won big takes it home too (and stacks stay short enough to read)
NEW_PLAYER_MAX_BB = 10  # the lobby's default stake for someone who hasn't sat higher: at most 5/10
BOT_STAYS = (15, 150)  # a bot that leaves after a while plays this many hands, at random
BOT_STAYS_FOREVER = 0.4  # chance a bot only leaves when it's short or busted
MAX_HANDS_PER_POST = 200


def stake_name(sb, bb) -> str:
    return f"{tv.chips(sb)}/{tv.chips(bb)}"


def buyin_of(bb: int) -> int:
    return BUYIN_BB * bb


def can_sit(bankroll: int, bb: int) -> bool:
    return bankroll >= BUYINS_NEEDED * buyin_of(bb)


def default_stake(bankroll: int, max_bb_played: int = 0) -> tuple[int, int] | None:
    """Someone who has never sat at a cash table starts at the lowest stake (1/2: a new 2,500 bankroll is 12
    buy-ins). After that: the highest stake you can afford, but no higher than 5/10 unless you've already sat
    higher."""
    cap = max(NEW_PLAYER_MAX_BB, max_bb_played)
    ok = [s for s in STAKES if can_sit(bankroll, s[1]) and s[1] <= cap]
    if not ok:
        return None
    return ok[0] if max_bb_played <= 0 else ok[-1]


# --- the table -----------------------------------------------------------------------------------------------------
def _sysrand():
    return secrets.SystemRandom()


def _leave_after(r) -> int | None:
    return None if r.random() < BOT_STAYS_FOREVER else r.randint(*BOT_STAYS)


def new_table(n: int, sb: int, bb: int) -> dict:
    r = _sysrand()
    names = r.sample(list(bots.BOT_NAMES), n - 1)
    styles = r.sample(sorted(bots.STYLES), n - 1)  # a mix: no two bots share a style when the table opens
    return {
        "v": VERSION,
        "id": secrets.token_hex(8),  # in every form: hand and action numbers restart at every new table
        "n": n, "sb": sb, "bb": bb,
        "names": [None] + names,  # seat 0 is you
        "styles": [None] + styles,
        "stacks": [buyin_of(bb)] * n,  # at the start of the current hand (or the end of the last one)
        "bot_hands": [0] * n,  # hands each bot has played since it sat down
        "leave_after": [None] + [_leave_after(r) for _ in range(n - 1)],
        "button": r.randrange(n),
        "hand_no": 0,
        "until": NIGHT_HANDS,  # the night's last hand
        "hand": None,  # engine.Hand.to_dict() of the hand being played (or just finished)
        "hero": HERO,  # your seat (the feedback snapshot reads it)
        "seq": 0,  # the action number of the hand being shown, for the feedback snapshot
        "salt": None, "hash": None, "shown_no": 0,  # shown_no: the last hand whose Deck # was on a page
        "phase": "act",  # "act": your turn; "result": a hand you saw to showdown is over; "busted": no chips
        "notes": [], "skipped": 0, "autofolded": [],
        "last": None,  # {"no", "hand", "salt", "names"} of the last finished hand
        "memory": bots.new_memory(),
        "hud": {},  # what you've seen the players do (hud.py)
        "buyin": buyin_of(bb),  # everything you've brought to this table, top-ups included
        "hands": 0,  # hands you've been dealt in
        "net": 0,  # your result at this table, hand by hand
        "house_net": 0,  # the bots' result at this table
        "topup": False,  # top up to 100 big blinds before the next hand
    }


def migrate(g: dict) -> dict:
    """Defaults for every key the code reads, for saves from older versions."""
    n = g.setdefault("n", len(g.get("stacks") or []) or 6)
    g.setdefault("id", secrets.token_hex(8))
    g.setdefault("sb", 1)
    g.setdefault("bb", 2)
    g.setdefault("names", [None] + list(bots.BOT_NAMES[:n - 1]))
    g.setdefault("styles", [None] + [sim.DEFAULT_STYLES[i % len(sim.DEFAULT_STYLES)] for i in range(n - 1)])
    g.setdefault("stacks", [buyin_of(g["bb"])] * n)
    g.setdefault("bot_hands", [0] * n)
    g.setdefault("leave_after", [None] * n)
    for k, v in (("button", 0), ("hand_no", 0), ("hand", None), ("salt", None), ("hash", None), ("phase", "act"),
                 ("skipped", 0), ("last", None), ("buyin", g["stacks"][HERO]), ("hands", 0), ("net", 0),
                 ("house_net", 0), ("topup", False), ("hero", HERO), ("seq", 0), ("shown_no", 0)):
        g.setdefault(k, v)
    g.setdefault("until", g["hand_no"] + NIGHT_HANDS)  # a table from before nights gets a whole one from here
    g.setdefault("notes", [])
    g.setdefault("autofolded", [])
    g.setdefault("memory", bots.new_memory())
    g.setdefault("hud", {})
    g["v"] = VERSION
    return g


def night_over(g) -> bool:
    """Whether the hand being shown is the night's last. Only means the night is done once that hand is finished."""
    return g["hand_no"] >= g["until"]


def _replace_bot(g, s, r, avoid=()):
    """A new bot sits in seat s: a name nobody at the table has (nor one leaving), a different style."""
    taken = set(g["names"]) | set(avoid)
    name = r.choice([x for x in bots.BOT_NAMES if x not in taken])
    style = r.choice([x for x in sorted(bots.STYLES) if x != g["styles"][s]])
    g["names"][s], g["styles"][s] = name, style
    g["stacks"][s] = buyin_of(g["bb"])
    g["bot_hands"][s] = 0
    g["leave_after"][s] = _leave_after(r)
    g["memory"].pop(str(s), None)  # what the bots knew about the old player in this seat
    g["hud"].pop(str(s), None)  # and what you did


def bots_come_and_go(g, r=None) -> list[int]:
    """Between hands: bots that are busted, short (below 40 big blinds), far ahead (above 250) or done stand up
    and are replaced.
    Returns the seats that changed."""
    r = r or _sysrand()
    out = []
    for s in range(1, g["n"]):
        la = g["leave_after"][s]
        st = g["stacks"][s]
        if (st < BOT_LEAVES_BELOW_BB * g["bb"] or st > BOT_LEAVES_ABOVE_BB * g["bb"]
                or (la is not None and g["bot_hands"][s] >= la)):
            out.append(s)
    leaving = [g["names"][s] for s in out]
    for s in out:
        _replace_bot(g, s, r, leaving)
    return out


def topup_amount(g, bankroll: int) -> int:
    """Chips that would bring you to 100 big blinds, as far as your bankroll goes."""
    return max(0, min(buyin_of(g["bb"]) - g["stacks"][HERO], bankroll))


class Wallet:
    """Your bankroll, as the table sees it: top-ups are debits (cash_buyin) referring to the table."""

    def __init__(self, store, account_id, autotopup: bool):
        self.store, self.account_id, self.autotopup = store, account_id, autotopup

    def bankroll(self) -> int:
        return self.store.bankroll(self.account_id)

    def top_up(self, g) -> int:
        amt = topup_amount(g, self.bankroll())
        if amt <= 0:
            return 0
        try:
            self.store.add_chips(self.account_id, -amt, "cash_buyin", ref=g["id"])
        except InsufficientChips:  # pragma: no cover - topup_amount is capped at the bankroll
            return 0
        g["stacks"][HERO] += amt
        g["buyin"] += amt
        return amt


def deal(g, wallet: Wallet):
    """Seat new bots and top you up as needed, then deal. Returns the new hand, or None if you have no chips."""
    if g["hand_no"] > 0:
        bots_come_and_go(g)
    short = g["stacks"][HERO] < TOPUP_BELOW_BB * g["bb"]
    if g["topup"] or (wallet.autotopup and short):
        wallet.top_up(g)
    g["topup"] = False
    if g["stacks"][HERO] == 0:
        g["phase"] = "busted"
        return None
    g["hand_no"] += 1
    if g["hand_no"] > 1:
        g["button"] = sim.next_button(g["stacks"], g["button"])
    return tv.new_hand(g, g["stacks"], g["button"], g["sb"], g["bb"])


def book(g, h, auto: bool = False):
    """Book a finished hand: results, the bots' memory, the stacks the next hand starts from, and the career queue
    (career.note_hand; `auto`: you didn't play it to the end yourself)."""
    career.note_hand(g, h, auto)
    bots.observe(g["memory"], h)
    hud.observe(g["hud"], h)
    for s in range(g["n"]):
        d = h.stacks[s] - h.start_stacks[s]
        if s == HERO:
            g["net"] += d
        else:
            g["house_net"] += d
            g["bot_hands"][s] += 1
    g["hands"] += 1
    g["stacks"] = list(h.stacks)
    g["last"] = {"no": g["hand_no"], "hand": h.to_dict(), "salt": g["salt"], "names": list(g["names"]),
                 "shown": tv.shown_hash(g)}


def style_map(g, h) -> dict:
    return {s: g["styles"][s] for s in range(g["n"]) if s != HERO and h.in_hand[s]}


def advance(g, h, rng, autofold: str, wallet: Wallet):
    """Run the table until you have a decision, a hand you were in is over (tv.played, or you showed down), the
    night's last hand is over, or you're out of chips. `autofold` is your auto-fold style key.
    Returns the hand to show (the one being played, or the one just finished)."""
    dealt = 0
    while True:
        sim.bot_turns(h, style_map(g, h), rng, g["memory"], mode="cash")
        if not h.finished:
            if h.to_act != HERO:  # pragma: no cover - the bot code must hand back only on our turn
                raise RuntimeError(f"bots stopped on seat {h.to_act}")
            if dealt < MAX_HANDS_PER_POST and tv.should_autofold(h, autofold, rng, g["memory"], "cash"):
                engine.act(h, HERO, "fold")
                g["autofolded"].append(g["hand_no"])
                continue
            g["phase"] = "act"
            return h
        book(g, h)
        view = engine.public_view(h, HERO)
        if night_over(g):
            g["phase"] = "result"
            return h
        if g["stacks"][HERO] == 0 and not (wallet.autotopup and wallet.bankroll() > 0):
            g["phase"] = "busted"
            return h
        if tv.played(view) or any(e["type"] == "show" and e["seat"] == HERO for e in view["log"]):
            g["phase"] = "result"
            return h
        g["notes"] = (g["notes"] + [tv.summary(g, view, g["hand_no"])])[-2:]
        g["skipped"] += 1
        nxt = deal(g, wallet)
        if nxt is None:
            return h
        h = nxt
        dealt += 1


def finish_for_leaving(g, h, rng):
    """Fold your hand if it's running, let the bots play it out, and book it."""
    if h.finished:
        return h
    if h.to_act == HERO and not h.folded[HERO]:
        engine.act(h, HERO, "fold")
    sim.bot_turns(h, style_map(g, h), rng, g["memory"], mode="cash")
    if not h.finished:  # pragma: no cover - with you folded, only bots are left to act
        raise RuntimeError("hand did not finish")
    book(g, h, auto=True)
    return h


def session_line(g) -> str:
    """Hands played and the result, in chips and big blinds."""
    n, net, bb = g["hands"], g["net"], g["bb"]
    sign = "+" if net > 0 else ("-" if net < 0 else "")
    bbs = abs(net) / bb
    return f"{tv.chips(n)} hand{'' if n == 1 else 's'} · {sign}{tv.chips(abs(net))} ({sign}{bbs:,.0f} bb)"


def to_go(g) -> str:
    left = g["until"] - g["hand_no"]
    return f"{left} to go" if left > 0 else "last hand tonight"


# --- requests ------------------------------------------------------------------------------------------------------
def _store(request):
    return request.app.state.store


def _stats(store, account_id) -> dict:
    st = store.load_game(account_id, STATS_KIND) or {}
    for k, v in (("autotopup", False), ("max_bb", 0), ("sessions", 0), ("hands", 0), ("net", 0),
                 ("house_net", 0), ("last", None), ("won", {})):
        st.setdefault(k, v)
    return st


def _load(store, account_id):
    g = store.load_game(account_id, KIND)
    if g is not None and g.get("v") != VERSION:
        migrate(g)
        store.save_game(account_id, KIND, g)
    return g


def _wallet(store, account_id):
    return Wallet(store, account_id, _stats(store, account_id)["autotopup"])


def _save(store, account_id, g, h):
    g["hand"], g["seq"] = h.to_dict(), h.seq
    tv.mark_shown(g, h)
    career.flush(store, account_id, g, cash=True)
    store.save_game(account_id, KIND, g)
    return tv.redirect("/cash")


def lobby(request):
    acct = require_account(request)
    store = _store(request)
    g = _load(store, acct.id)
    if g:
        return _table(request, acct, store, g)
    n = tv.to_int(request.query_params.get("seats"), 6)
    if n not in FORMATS:
        n = 6
    st = _stats(store, acct.id)
    bank = store.bankroll(acct.id)
    rows = [{"sb": sb, "bb": bb, "name": stake_name(sb, bb), "buyin": buyin_of(bb), "ok": can_sit(bank, bb),
             "need": BUYINS_NEEDED * buyin_of(bb), "won": str(bb) in st["won"]} for sb, bb in STAKES]
    d = default_stake(bank, st["max_bb"])
    return render(request, "cash_lobby.html", account=acct, seats=n, rows=rows,
                  default=stake_name(*d) if d else None, last=st["last"], autotopup=st["autotopup"],
                  night=NIGHT_HANDS, beaten=beaten(st),
                  autofold=tv.autofold_label(tv.autofold_style(store, acct.id)),
                  career={"refill": career.refill_offer(store, acct.id), "bonus": None})


def _table(request, acct, store, g):
    h = engine.Hand.from_dict(g["hand"])
    ctx = tv.table_context(g, h, prefs(request)["size"], request.query_params.get("more") == "1")
    bank = store.bankroll(acct.id)
    st = _stats(store, acct.id)
    behind = ctx["view"]["stacks"][HERO]
    line = f"{session_line(g)} · {to_go(g)}"
    if g["topup"]:
        line += " · top-up next hand"
    done = h.finished and night_over(g)
    can_top = (not done and not g["topup"] and not st["autotopup"] and g["phase"] != "busted"
               and behind < TOPUP_BELOW_BB * g["bb"] and topup_amount(g, bank) > 0)
    rebuy = topup_amount(g, bank) if g["phase"] == "busted" else 0
    cash = {"done": done, "stack": behind, "line": line, "topup": "Top up" if can_top else "",
            "rebuy": f"Rebuy {tv.chips(rebuy)}" if rebuy else "",
            "refill": career.refill_offer(store, acct.id) if g["phase"] == "busted" else 0}
    return render(request, "table.html", account=acct, base="/cash", cash=cash,
                  autofold=tv.autofold_label(tv.autofold_style(store, acct.id)), **ctx)


@tv.posted
def sit(request, form):
    acct = require_account(request)
    store = _store(request)
    n, bb = tv.to_int(form.get("seats")), tv.to_int(form.get("bb"))
    stake = next((s for s in STAKES if s[1] == bb), None)
    if n not in FORMATS or stake is None:
        return tv.redirect("/cash")
    with store.transaction():
        if store.load_game(acct.id, KIND):  # already seated: a double tap sits nobody twice
            return tv.redirect("/cash")
        if not can_sit(store.bankroll(acct.id), bb):
            return tv.redirect(f"/cash?seats={n}")
        g = new_table(n, *stake)
        store.add_chips(acct.id, -g["buyin"], "cash_buyin", ref=g["id"])
        st = _stats(store, acct.id)
        st["max_bb"] = max(st["max_bb"], bb)
        store.save_game(acct.id, STATS_KIND, st)
        wallet = Wallet(store, acct.id, st["autotopup"])
        h = deal(g, wallet)
        h = advance(g, h, tv.rng(), tv.autofold_style(store, acct.id), wallet)
        return _save(store, acct.id, g, h)


@tv.posted
def act(request, form):
    acct = require_account(request)
    store = _store(request)
    with store.transaction():
        g = _load(store, acct.id)
        if not g:
            return tv.redirect("/cash")
        h = engine.Hand.from_dict(g["hand"])
        if g["phase"] != "act" or tv.stale(g, h, form) or h.finished or h.to_act != HERO:
            return tv.redirect("/cash")
        if not apply_action(h, str(form.get("a", ""))):
            return tv.redirect("/cash")
        g["notes"], g["autofolded"], g["skipped"] = [], [], 0
        h = advance(g, h, tv.rng(), tv.autofold_style(store, acct.id), _wallet(store, acct.id))
        return _save(store, acct.id, g, h)


def _next(store, acct, g):
    g["notes"], g["autofolded"], g["skipped"] = [], [], 0
    wallet = _wallet(store, acct.id)
    h = deal(g, wallet)
    if h is None:  # still no chips: stay on the busted screen
        return tv.redirect("/cash")
    h = advance(g, h, tv.rng(), tv.autofold_style(store, acct.id), wallet)
    return _save(store, acct.id, g, h)


@tv.posted
def next_hand(request, form):
    acct = require_account(request)
    store = _store(request)
    with store.transaction():
        g = _load(store, acct.id)
        if not g:
            return tv.redirect("/cash")
        h = engine.Hand.from_dict(g["hand"])
        if g["phase"] != "result" or tv.stale(g, h, form) or night_over(g):
            return tv.redirect("/cash")
        return _next(store, acct, g)


@tv.posted
def topup(request, form):
    """Busted: rebuy now and deal. Otherwise: top up before the next hand (if you're below 50 big blinds)."""
    acct = require_account(request)
    store = _store(request)
    with store.transaction():
        g = _load(store, acct.id)
        if not g:
            return tv.redirect("/cash")
        h = engine.Hand.from_dict(g["hand"])
        if tv.stale(g, h, form):
            return tv.redirect("/cash")
        if g["phase"] == "busted":
            g["topup"] = True
            return _next(store, acct, g)
        behind = h.stacks[HERO]
        if not night_over(g) and behind < TOPUP_BELOW_BB * g["bb"] and topup_amount(g, store.bankroll(acct.id)) > 0:
            g["topup"] = True
            store.save_game(acct.id, KIND, g)
        return tv.redirect("/cash")


@tv.posted
def leave(request, form):
    acct = require_account(request)
    store = _store(request)
    with store.transaction():
        g = _load(store, acct.id)
        if not g or str(form.get("game", "")) != g["id"]:  # a leave button from another table leaves nothing
            return tv.redirect("/cash")
        h = engine.Hand.from_dict(g["hand"])
        finish_for_leaving(g, h, tv.rng())
        out = g["stacks"][HERO]
        if out:
            store.add_chips(acct.id, out, "cash_out", ref=g["id"])
        career.flush(store, acct.id, g, cash=True)
        career.record_session(store, acct.id, g)
        st = _stats(store, acct.id)
        st["sessions"] += 1
        st["hands"] += g["hands"]
        st["net"] += g["net"]
        st["house_net"] += g["house_net"]
        whole, room = night_over(g), str(g["bb"])
        beat = whole and g["net"] > 0
        first = beat and room not in st["won"]
        if beat:
            st["won"][room] = st["won"].get(room, 0) + 1
        st["last"] = {"stake": stake_name(g["sb"], g["bb"]), "n": g["n"], "hands": g["hands"], "net": g["net"],
                      "bb": g["bb"], "out": out, "line": session_line(g), "whole": whole, "beat": beat, "first": first}
        store.save_game(acct.id, STATS_KIND, st)
        store.delete_game(acct.id, KIND)
        return tv.redirect("/cash/over")


def beaten(st) -> int:
    return sum(1 for _, bb in STAKES if str(bb) in st["won"])


def records(store, account_id) -> list[tuple[str, str]]:
    """The profile's line about the rooms."""
    return [("Cash rooms beaten", f"{beaten(_stats(store, account_id))} of {len(STAKES)}")]


def over(request):
    """How the last night went."""
    acct = require_account(request)
    store = _store(request)
    st = _stats(store, acct.id)
    last = st["last"]
    if store.load_game(acct.id, KIND) or not last or "whole" not in last:  # seated, or left before there were nights
        return tv.redirect("/cash")
    return render(request, "cash_over.html", account=acct, last=last, line=night_line(last, beaten(st)))


def night_line(last, n: int) -> str:
    """What the night means for the five rooms (`n`: how many you've beaten)."""
    if not last["whole"]:
        return "You got up early, so this night doesn't count towards beating the room."
    if not last["beat"]:
        return "Finish a night ahead to beat this room."
    if not last["first"]:
        return f"You've beaten the {last['stake']} room again."
    if n == len(STAKES):
        return f"You've beaten the {last['stake']} room, and that's all {n}."
    return f"You've beaten the {last['stake']} room. That's {n} of {len(STAKES)}."


def last_hand(request):
    acct = require_account(request)
    g = _load(_store(request), acct.id)
    return tv.last_hand_page(request, acct, g, "/cash", "/cash", "Table" if g else "Cash night")


def stats(request):
    acct = require_account(request)
    return tv.stats_page(request, acct, _load(_store(request), acct.id), "/cash")


def options(request):
    acct = require_account(request)
    store = _store(request)
    return render(request, "cash_options.html", account=acct,
                  autofold=tv.autofold_label(tv.autofold_style(store, acct.id)),
                  autotopup=_stats(store, acct.id)["autotopup"])


@tv.posted
def options_set(request, form):
    acct = require_account(request)
    store = _store(request)
    with store.transaction():
        if form.get("topup") in ("0", "1"):
            st = _stats(store, acct.id)
            st["autotopup"] = form.get("topup") == "1"
            store.save_game(acct.id, STATS_KIND, st)
    return tv.redirect("/cash/options")


routes = [
    Route("/cash", lobby),
    Route("/cash/sit", sit, methods=["POST"]),
    Route("/cash/act", act, methods=["POST"]),
    Route("/cash/next", next_hand, methods=["POST"]),
    Route("/cash/topup", topup, methods=["POST"]),
    Route("/cash/leave", leave, methods=["POST"]),
    Route("/cash/over", over),
    Route("/cash/last", last_hand),
    Route("/cash/stats", stats),
    Route("/cash/options", options, methods=["GET"]),
    Route("/cash/options", options_set, methods=["POST"]),
]
