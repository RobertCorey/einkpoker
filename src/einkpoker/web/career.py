"""The career layer: the daily bonus, the refill, XP and levels, trophies and the profile's stats.

Days are calendar days in UTC, read off `store.now()` (so tests move the store's clock instead of sleeping).

Chips (both are grants: they never count towards net won, store.GRANT_REASONS):
  Daily bonus  once per UTC day: 500, 1,000, 1,500, 2,000 on consecutive days, then 2,500 a day from day 5 on.
               Miss a day and it starts again at 500. Ledger reason "bonus", ref "bonus:<date>".
  Refill       once per UTC day, when your chips (bankroll, plus your stack at a cash table, plus the buy-in of a
               sit-and-go you're playing) are under 500: brings them back to 2,500. Reason "refill", ref
               "refill:<date>".
  A claim runs inside one write transaction and checks the day first, and the ledger's unique index on
  (account, reason, ref) refuses a second grant for the same day, so a double tap or two tabs grant it once.

Status (never chips, docs/design.md principle 5):
  XP           1 per hand you play to the end (not auto-folded, nor folded by leaving the table), 10 per sit-and-go
               finished, 20 more for winning one. At most 300 XP per UTC day.
  Levels       Lv 1 at 0 XP, then 50, 150, 300, 500, 800, 1,200, 1,800, 2,600, 3,600 (Lv 10), then every 1,500 more.
  Titles       two levels each: Newcomer (1-2), Regular (3-4), Grinder (5-6), Shark (7-8), Pro (9-10), Legend (11+).
  Trophies     sit-and-go wins by seats and buy-in, 100 and 1,000 cash hands, a cash session of +100 bb or better,
               and the biggest cash pot won.

The tables report finished hands with `note_hand(g, h)` (cash.book, game._finish_hand), which queues them in
`g["pending"]`; `flush(store, account_id, g)` books the queue (XP, cash results by stake, biggest pot) inside the
same transaction that saves the table.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from starlette.routing import Route

from einkpoker.poker import engine
from einkpoker.web import tableview as tv
from einkpoker.web.accounts import require_account
from einkpoker.web.tableview import HERO

CASH_KIND = "cash"  # cash.KIND (the table you're seated at); cash imports this module, so not imported from there
SNG_KIND = "sng"  # game.KIND (the running sit-and-go)

BONUS_STEP = 500
BONUS_DAYS = 5  # the bonus stops growing on day 5: 2,500
REFILL_BELOW = 500
REFILL_TO = 2500

XP_HAND = 1
XP_SNG = 10
XP_SNG_WIN = 20
XP_DAILY_CAP = 300
LEVELS = (0, 50, 150, 300, 500, 800, 1200, 1800, 2600, 3600)  # XP at which Lv 1..10 start
LEVEL_STEP = 1500  # after Lv 10
TITLES = ("Newcomer", "Regular", "Grinder", "Shark", "Pro", "Legend")

TROPHY_HANDS = (100, 1000)
TROPHY_SESSION_BB = 100
SEAT_NAMES = {2: "Heads-up", 3: "3-seat", 6: "6-seat"}


# --- days ----------------------------------------------------------------------------------------------------------
def utc_day(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).date().isoformat()


def day_before(day: str) -> str:
    return (date.fromisoformat(day) - timedelta(days=1)).isoformat()


# --- daily bonus ---------------------------------------------------------------------------------------------------
def bonus_amount(day_no: int) -> int:
    """The bonus on the day_no-th consecutive day (1-based)."""
    return BONUS_STEP * min(max(day_no, 1), BONUS_DAYS)


def bonus_streak_today(c: dict, today: str) -> int | None:
    """Which day of the streak today's claim would be, or None if today's bonus is already claimed."""
    if c["bonus_day"] == today:
        return None
    return c["bonus_streak"] + 1 if c["bonus_day"] == day_before(today) else 1


def bonus_offer(store, account_id: int) -> dict | None:
    """{"amount", "day"} if today's bonus can be claimed, else None."""
    streak = bonus_streak_today(store.career(account_id), utc_day(store.now()))
    return None if streak is None else {"amount": bonus_amount(streak), "day": streak}


def claim_bonus(store, account_id: int) -> int:
    """Grant today's bonus if it's unclaimed. Returns the chips granted (0 if already claimed today)."""
    with store.transaction():
        today = utc_day(store.now())
        streak = bonus_streak_today(store.career(account_id), today)
        if streak is None or store.has_grant(account_id, "bonus", f"bonus:{today}"):
            return 0
        amt = bonus_amount(streak)
        store.add_chips(account_id, amt, "bonus", ref=f"bonus:{today}")
        store.update_career(account_id, bonus_day=today, bonus_streak=streak)
        return amt


# --- refill --------------------------------------------------------------------------------------------------------
def chips_total(store, account_id: int) -> int:
    """Everything that's yours: the bankroll, your stack at a cash table (as of the start of the hand being played)
    and the buy-in of a sit-and-go you're playing."""
    total = store.bankroll(account_id)
    cash = store.load_game(account_id, CASH_KIND)
    if cash:
        total += cash["stacks"][HERO]
    sng = store.load_game(account_id, SNG_KIND)
    if sng:
        total += sng.get("buyin", 0)
    return total


def refill_offer(store, account_id: int) -> int:
    """The chips a refill would grant now (0 if none is available: not broke, or already claimed today)."""
    if store.career(account_id)["refill_day"] == utc_day(store.now()):
        return 0
    total = chips_total(store, account_id)
    return REFILL_TO - total if total < REFILL_BELOW else 0


def claim_refill(store, account_id: int) -> int:
    with store.transaction():
        today = utc_day(store.now())
        amt = refill_offer(store, account_id)
        if amt <= 0 or store.has_grant(account_id, "refill", f"refill:{today}"):
            return 0
        store.add_chips(account_id, amt, "refill", ref=f"refill:{today}")
        store.update_career(account_id, refill_day=today)
        return amt


# --- XP and levels -------------------------------------------------------------------------------------------------
def level_start(lv: int) -> int:
    """The XP at which level lv starts."""
    if lv <= len(LEVELS):
        return LEVELS[max(lv, 1) - 1]
    return LEVELS[-1] + LEVEL_STEP * (lv - len(LEVELS))


def level(xp: int) -> int:
    lv = 1
    while level_start(lv + 1) <= xp:
        lv += 1
    return lv


def title(lv: int) -> str:
    return TITLES[min((lv - 1) // 2, len(TITLES) - 1)]


def level_info(xp: int) -> dict:
    lv = level(xp)
    return {"xp": xp, "level": lv, "title": title(lv), "to_next": level_start(lv + 1) - xp,
            "line": f"Lv {lv} {title(lv)}", "next_line": f"{tv.chips(level_start(lv + 1) - xp)} XP to Lv {lv + 1}"}


def add_xp(store, account_id: int, n: int) -> int:
    """Add up to n XP, within today's cap. Returns the XP actually added."""
    if n <= 0:
        return 0
    with store.transaction():
        c = store.career(account_id)
        today = utc_day(store.now())
        used = c["xp_today"] if c["xp_day"] == today else 0
        got = max(0, min(n, XP_DAILY_CAP - used))
        store.update_career(account_id, xp=c["xp"] + got, xp_day=today, xp_today=used + got)
        return got


# --- what the tables report ----------------------------------------------------------------------------------------
def note_hand(g, h, auto: bool = False) -> None:
    """Queue a finished hand you were dealt into: [counts for XP (0/1), your net, what you won]. `auto` (or the
    hand being in g["autofolded"]) means you didn't play it to the end yourself."""
    if h.start_stacks[HERO] <= 0:
        return
    auto = auto or g.get("hand_no") in g.get("autofolded", [])
    won = 0
    for e in engine.public_view(h, HERO)["log"]:
        if e["type"] == "award":
            won += sum(a for s, a in zip(e["seats"], e["amounts"], strict=True) if s == HERO)
    g.setdefault("pending", []).append([0 if auto else 1, h.stacks[HERO] - h.start_stacks[HERO], won])


def flush(store, account_id: int, g, cash: bool) -> None:
    """Book the hands queued by note_hand: XP, and at a cash table the results by stake and the biggest pot."""
    pending = g.pop("pending", None) or []
    if not pending:
        return
    with store.transaction():
        add_xp(store, account_id, XP_HAND * sum(p[0] for p in pending))
        if cash:
            store.add_cash_hands(account_id, g["sb"], g["bb"], len(pending), sum(p[1] for p in pending))
            best = max(p[2] for p in pending)
            if best > store.career(account_id)["big_pot"]:
                store.update_career(account_id, big_pot=best, big_pot_bb=g["bb"])


def record_session(store, account_id: int, g) -> None:
    """At the end of a cash session (leaving the table): keep the best session, in big blinds."""
    if not g.get("hands"):
        return
    bbs = g["net"] / g["bb"]
    best = store.career(account_id)["best_session_bb"]
    if best is None or bbs > best:
        store.update_career(account_id, best_session_bb=bbs)


def record_sng(store, account_id: int, g) -> None:
    """A sit-and-go is over (g has place and prize): record it once, with its XP."""
    with store.transaction():
        if store.add_sng_result(account_id, g["id"], g["n"], g["buyin"], g["place"], g["prize"]):
            add_xp(store, account_id, XP_SNG + (XP_SNG_WIN if g["place"] == 1 else 0))


# --- stats and trophies --------------------------------------------------------------------------------------------
def signed(x: float, digits: int = 1) -> str:
    s = f"{abs(x):,.{digits}f}"
    return s if round(x, digits) == 0 else ("+" if x > 0 else "-") + s


def bb100(net_bb: float, hands: int) -> float | None:
    return net_bb / hands * 100 if hands else None


def cash_stats(rows) -> dict:
    """rows: (sb, bb, hands, net) by stake. Totals in big blinds: each stake's net divided by its big blind."""
    stakes = []
    hands, net_bb = 0, 0.0
    for r in rows:
        nb = r["net"] / r["bb"]
        hands += r["hands"]
        net_bb += nb
        stakes.append({"stake": f"{tv.chips(r['sb'])}/{tv.chips(r['bb'])}", "hands": r["hands"], "net_bb": nb,
                       "bb100": bb100(nb, r["hands"])})
    return {"hands": hands, "net_bb": net_bb, "bb100": bb100(net_bb, hands), "stakes": stakes}


def sng_stats(rows) -> dict:
    played = len(rows)
    wins = sum(1 for r in rows if r["place"] == 1)
    itm = sum(1 for r in rows if r["prize"] > 0)
    spent = sum(r["buyin"] for r in rows)
    back = sum(r["prize"] for r in rows)
    return {"played": played, "wins": wins, "itm": itm * 100 / played if played else None,
            "roi": (back - spent) * 100 / spent if spent else None}


def trophies(career: dict, cash: dict, sng_rows) -> list[str]:
    """The trophies won, as short text lines."""
    out = []
    wins: dict[int, dict[int, int]] = {}
    for r in sng_rows:
        if r["place"] == 1 and r["seats"] in SEAT_NAMES:
            by = wins.setdefault(r["seats"], {})
            by[r["buyin"]] = by.get(r["buyin"], 0) + 1
    for seats in sorted(wins):
        tiers = ", ".join(f"{tv.chips(b)} ×{n}" for b, n in sorted(wins[seats].items()))
        out.append(f"{SEAT_NAMES[seats]} wins: {tiers}")
    for n in TROPHY_HANDS:
        if cash["hands"] >= n:
            out.append(f"First {tv.chips(n)} cash hands")
    best = career["best_session_bb"]
    if best is not None and best >= TROPHY_SESSION_BB:
        out.append(f"Session of +{TROPHY_SESSION_BB} bb (best {signed(best, 0)} bb)")
    if career["big_pot"]:
        bb = career["big_pot_bb"]
        out.append(f"Biggest pot won: {tv.chips(career['big_pot'])} at {tv.chips(bb // 2)}/{tv.chips(bb)}")
    return out


def summary(store, account_id: int) -> dict:
    """What home shows: level and the offers."""
    return {"lv": level_info(store.career(account_id)["xp"]), "bonus": bonus_offer(store, account_id),
            "refill": refill_offer(store, account_id)}


def profile(store, account_id: int) -> dict:
    c = store.career(account_id)
    cash = cash_stats(store.cash_stakes(account_id))
    rows = store.sng_results(account_id)
    return {"lv": level_info(c["xp"]), "cash": cash, "sng": sng_stats(rows), "trophies": trophies(c, cash, rows),
            "net_won": store.net_won(account_id)}


# --- requests ------------------------------------------------------------------------------------------------------
BACK = ("/", "/cash")  # where a claim may send you back to


def _back(form) -> str:
    b = str(form.get("back", "/"))
    return b if b in BACK else "/"


@tv.posted
def bonus(request, form):
    acct = require_account(request)
    claim_bonus(request.app.state.store, acct.id)
    return tv.redirect(_back(form))


@tv.posted
def refill(request, form):
    acct = require_account(request)
    claim_refill(request.app.state.store, acct.id)
    return tv.redirect(_back(form))


routes = [
    Route("/bonus", bonus, methods=["POST"]),
    Route("/refill", refill, methods=["POST"]),
]
