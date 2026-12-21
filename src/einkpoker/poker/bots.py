"""Bots: one decision function, six styles as parameter dicts. Contract: docs/engine-api.md.

`decide(h, seat, style, rng, memory=None, mode="sng") -> (kind, to)`. `mode` is "sng" (a sit-and-go: busting costs
more than the chips, so bots want extra equity before calling off their stack near the money) or "cash" (chips are
chips: no tournament premium).

What a bot may look at: its own hole cards (`h.hole[seat]`), the board, stacks, bets, pots, who has folded, the
action events in `h.log`, and `memory`. It never reads other seats' hole cards, the deck, or the log's "deal"
events (tests/unit/test_bots.py checks this by scrambling them).

`memory` is an optional plain dict (JSON-ready) of what each seat has done in earlier hands, filled by
`observe(memory, h)` after every finished hand. Styles use it through `read` (how much they trust it): the boss
trusts it fully, so it calls a shove-happy player wide and bluffs more at players who fold to bets.

Preflop: hands are ranked by Chen percentile (ranges.py). Open ranges depend on how many players are left to act
(so they widen short-handed); at or below `push_bb` big blinds the bot plays push/fold; facing raises it 3-bets
or calls by thresholds relative to the raiser's estimated range, and against all-ins it compares Monte Carlo
equity with pot odds. Postflop: Monte Carlo equity against opponents' ranges narrowed by their actions, then bet,
call or raise by equity against pot odds, with some bluffs by style.
"""
from .engine import legal
from .equity import Range, equity
from .ranges import pct

BOT_NAMES = (
    "Mabel", "Otis", "Juniper", "Hugo", "Pearl", "Rufus", "Clover",
    "Ike", "Winnie", "Basil", "Tilly", "Ned", "Marigold", "Gus",
)

_BASE = dict(
    open=1.0,         # multiplier on the positional opening range
    limp=0.0,         # top fraction of hands that limp / complete when not opening
    push=1.0,         # multiplier on the push/fold shoving range
    push_bb=12,       # effective stack (in big blinds) at or below which the bot plays push/fold
    three=0.30,       # 3-bet for value with the top `three` share of the raiser's range
    call=0.9,         # call a raise with hands up to `call` x the raiser's range
    bluff3=0.04,      # chance to 3-bet a hand outside the value range (from the top half)
    margin=0.0,       # extra equity wanted over pot odds before calling
    allin=0.12,       # extra equity wanted to call off our stack on the bubble (a rough ICM premium)
    value=0.60,       # equity to bet when checked to
    raise_eq=0.76,    # equity to raise a bet
    bet=0.65,         # bet size as a share of the pot
    bluff=0.12,       # chance to bluff when checked to (heads-up or three-way)
    read=0.4,         # trust in memory about opponents (0 = ignore, 1 = fully)
    exploit=0.0,      # how much bluffing and value thresholds follow opponents' fold-to-bet rate
    iters=150,        # Monte Carlo deals per postflop decision
)

STYLES = {
    "nit": dict(_BASE, allin=0.14, open=0.65, push=0.75, three=0.22, call=0.65, bluff3=0.0, margin=0.05, value=0.66,
                raise_eq=0.82, bet=0.6, bluff=0.03, read=0.3),
    "tag": dict(_BASE),
    "station": dict(_BASE, allin=0.08, open=0.8, limp=0.55, three=0.15, call=2.2, bluff3=0.0, margin=-0.10, value=0.70,
                    raise_eq=0.88, bet=0.5, bluff=0.02, read=0.2),
    "lag": dict(_BASE, allin=0.10, open=1.5, limp=0.0, push=1.25, three=0.40, call=1.1, bluff3=0.10, margin=-0.03,
                value=0.54, raise_eq=0.70, bet=0.75, bluff=0.25, read=0.4),
    "shark": dict(_BASE, open=1.1, push=1.05, three=0.33, call=0.95, bluff3=0.06, value=0.57, raise_eq=0.72,
                  bluff=0.15, read=0.7, exploit=0.5),
    "boss": dict(_BASE, open=1.15, push=1.1, three=0.35, call=1.0, bluff3=0.07, value=0.56, raise_eq=0.72,
                 bluff=0.14, read=1.0, exploit=1.0),
}

# Opening range (top fraction) by the number of players still to act behind the opener.
_OPEN = {0: 0.0, 1: 0.48, 2: 0.42, 3: 0.27, 4: 0.20, 5: 0.16}
# Push/fold shoving range at 10 big blinds, by players behind; scaled by (10 / stack_bb) ** 0.8.
_PUSH = {0: 1.0, 1: 0.62, 2: 0.42, 3: 0.30, 4: 0.22, 5: 0.17}


def _behind_table(table, n):
    return table.get(n, table[5] * 0.8)


def push_range(stack_bb, behind):
    return min(1.0, max(0.03, _behind_table(_PUSH, behind) * (10.0 / max(stack_bb, 1.0)) ** 0.8))


# ---------- memory ----------

def new_memory():
    return {}


def _stats(memory, seat):
    return memory.setdefault(str(seat), {"hands": 0, "pfr": 0, "shoves": 0, "faced": 0, "folds": 0,
                                         "post_acts": 0, "post_aggr": 0, "pre_faced": 0, "pre_folds": 0})


def observe(memory, h):
    """Add a finished hand's public actions to `memory` (only the action events are read)."""
    seen, raised, shoved = set(), set(), set()
    facing = {}
    for e in h.log:
        if e["type"] == "board":
            facing = {}
        if e["type"] != "action":
            continue
        s, a = e["seat"], e["action"]
        seen.add(s)
        st = _stats(memory, s)
        if e["street"] == "preflop":
            if raised and s not in raised:
                st["pre_faced"] += 1
                st["pre_folds"] += a == "fold"
            if a in ("bet", "raise"):
                raised.add(s)
                if e["all_in"]:
                    shoved.add(s)
        else:
            st["post_acts"] += 1
            if a in ("bet", "raise"):
                st["post_aggr"] += 1
            if facing.get("bet") is not None and facing["bet"] != s:
                st["faced"] += 1
                if a == "fold":
                    st["folds"] += 1
            if a in ("bet", "raise"):
                facing["bet"] = s
    for s in seen:
        st = _stats(memory, s)
        st["hands"] += 1
        st["pfr"] += s in raised
        st["shoves"] += s in shoved


def _blend(prior, count, n, read, k=8.0):
    """Mix a prior rate with an observed one (count of n), smoothed by k pseudo-observations, weighted by read."""
    if read <= 0 or n <= 0:
        return prior
    observed = (count + prior * k) / (n + k)
    return prior + read * (observed - prior)


# ---------- reading the hand ----------

def _parse(h):
    """Public facts about this hand from the action log."""
    pre = []          # preflop actions in order
    post_aggr = {}    # seat -> bets/raises after the flop
    for e in h.log:
        if e["type"] != "action":
            continue
        if e["street"] == "preflop":
            pre.append(e)
        elif e["action"] in ("bet", "raise"):
            post_aggr[e["seat"]] = post_aggr.get(e["seat"], 0) + 1
    return pre, post_aggr


def _players_behind(h, seat):
    """Players still in who haven't acted voluntarily this street and act after `seat`."""
    n = 0
    for i in range(1, h.n):
        s = (seat + i) % h.n
        if h.in_hand[s] and not h.folded[s] and h.stacks[s] > 0 and not h.acted[s]:
            n += 1
    return n


def _preflop_range(h, s, pre, memory, P):
    """Estimated preflop range (top fraction) for seat s from what it did preflop."""
    st = memory.get(str(s)) if memory else None
    raises_before, kind, all_in, size = 0, None, False, 0
    for e in pre:
        if e["seat"] == s:
            if e["action"] in ("bet", "raise"):
                kind = "open" if raises_before == 0 else ("3bet" if raises_before == 1 else "4bet")
                all_in, size = e["all_in"], e["to"]
            elif e["action"] == "call":
                kind = "limp" if raises_before == 0 else "call"
            elif e["action"] == "check" and kind is None:
                kind = "check"
        if e["action"] in ("bet", "raise"):
            raises_before += 1
    read = P["read"]
    if kind in ("open", "3bet", "4bet") and all_in:
        bb = size / h.bb
        # a deep open shove is unusual, and usually wider than a good player's range
        floor = (0.15 if bb >= 25 else 0.10) if kind == "open" else 0.06
        prior = max(floor, push_range(bb, 3) * (1.0 if kind == "open" else 0.5))
        if st:
            return min(1.0, _blend(prior, st["shoves"], st["hands"], read))
        return prior
    if kind == "open":
        prior = 0.25
        if st:
            return min(1.0, _blend(prior, st["pfr"] * 1.2, st["hands"], read))
        return prior
    if kind == "3bet":
        prior = 0.07
        if st:
            return min(1.0, _blend(prior, st["pfr"] * 0.4, st["hands"], read))
        return prior
    if kind == "4bet":
        return 0.035
    if kind == "call":
        return 0.35
    if kind == "limp":
        return 0.6
    return 1.0


def _bluff_rate(memory, s, read):
    st = memory.get(str(s)) if memory else None
    if not st or st["post_acts"] < 10:
        return 0.35
    observed = min(0.9, 1.5 * st["post_aggr"] / st["post_acts"])
    return 0.35 + read * (observed - 0.35)


def _steal_factor(h, seat, memory, P):
    """How much wider to open when the players left to act fold a lot to raises (exploit styles only)."""
    if not memory or P["exploit"] <= 0:
        return 1.0
    rates = []
    for i in range(1, h.n):
        s = (seat + i) % h.n
        if h.in_hand[s] and not h.folded[s] and not h.acted[s] and h.stacks[s] > 0:
            st = memory.get(str(s))
            rates.append((st["pre_folds"] + 0.6 * 6) / (st["pre_faced"] + 6) if st else 0.6)
    if not rates:
        return 1.0
    # everyone must fold for a steal to work; compare that chance with what a typical table gives
    p_all = 1.0
    for r in rates:
        p_all *= r
    typical = 0.6 ** len(rates)
    return max(0.8, min(3.0, 1.0 + P["exploit"] * (p_all - typical) * 2.5 / (1 - typical + 1e-9)))


def _fold_rate(memory, seats):
    """Average fold-to-bet rate of `seats` (0.4 when unknown)."""
    rates = []
    for s in seats:
        st = memory.get(str(s)) if memory else None
        rates.append((st["folds"] + 0.4 * 6) / (st["faced"] + 6) if st else 0.4)
    return sum(rates) / len(rates) if rates else 0.4


# ---------- actions ----------

def _raise(lg, target, stack_total):
    """('raise', to) clamped to the legal range; goes all in when the raise would leave little behind."""
    if lg.min_raise_to is None:
        return ("call", None)
    to = int(max(lg.min_raise_to, min(lg.max_raise_to, target)))
    if to >= 0.6 * stack_total:
        to = lg.max_raise_to
    return ("raise", to)


def _shove(lg):
    if lg.max_raise_to is None:
        return ("call", None)
    return ("raise", lg.max_raise_to)


def _check_or_fold(lg):
    return ("check", None) if lg.can_check else ("fold", None)


MODES = ("sng", "cash")


def params(style, mode="sng"):
    """The parameter dict for `style` (a name in STYLES, or a dict) in `mode`: "sng" or "cash" (no ICM premium)."""
    P = STYLES[style] if isinstance(style, str) else style
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}")
    if mode == "cash":
        P = dict(P, allin=0.0)  # the ICM premium scales with allin
    return P


def decide(h, seat, style, rng, memory=None, mode="sng"):
    """The bot's action for `seat` (which must be h.to_act): ('fold'|'check'|'call'|'raise', to or None).
    `mode`: "sng" or "cash" (no ICM premium)."""
    P = params(style, mode)
    lg = legal(h)
    if h.to_act != seat or h.finished:
        raise ValueError("not this seat's turn")
    if h.street == "preflop":
        return _preflop(h, seat, P, rng, memory, lg)
    return _postflop(h, seat, P, rng, memory, lg)


def preflop_folds(h, seat, style, rng, memory=None, mode="sng"):
    """True when `style` would fold `seat`'s hand right here, before the flop: the same preflop code as decide()
    (position and players left to act, opens, raises and limpers before us, stack depth, the table's size), minus
    the random 3-bet bluffs, so a hand is folded only when the style's ranges say so. Never True after the flop, when
    it isn't `seat`'s turn, or when checking is free. The web table's auto-fold uses this for the player's chosen
    style. `rng` only feeds the Monte Carlo equity of all-in-sized decisions."""
    if h.finished or h.street != "preflop" or h.to_act != seat:
        return False
    lg = legal(h)
    if lg.can_check:
        return False
    P = dict(params(style, mode), bluff3=0.0)
    return _preflop(h, seat, P, rng, memory, lg)[0] == "fold"


def _effective(h, seat):
    mine = h.stacks[seat] + h.bet[seat]
    others = [h.stacks[o] + h.bet[o] for o in range(h.n) if o != seat and h.in_hand[o] and not h.folded[o]]
    return min(mine, max(others, default=0))


_BUBBLE = {3: 1.0, 4: 1.0, 5: 0.7}


def _icm_premium(h, seat, P):
    """Extra equity wanted before risking our tournament: more with more players left, less when we cover.
    Sit-and-go only: decide() zeroes `allin` in cash mode, which makes this 0."""
    alive = sum(h.in_hand)
    if alive <= 2:
        return 0.0
    covered = all(h.stacks[o] + h.bet[o] >= h.stacks[seat] + h.bet[seat]
                  for o in range(h.n) if o != seat and h.in_hand[o] and not h.folded[o] and h.bet[o] > 0)
    # the bubble (three left, two paid) is where busting costs most
    prem = P["allin"] * _BUBBLE.get(alive, 0.3) * (1.0 if covered else 0.5)
    # a short stack outside this pot will likely bust soon: wait for it rather than gamble
    mine = h.start_stacks[seat]
    for o in range(h.n):
        if o != seat and h.in_hand[o] and h.folded[o] and h.start_stacks[o] < min(0.5 * mine, 10 * h.bb):
            return prem * 1.6
    return prem


def _preflop(h, seat, P, rng, memory, lg):
    a, b = h.hole[seat]
    p = pct(a, b)
    bb = h.bb
    pre, _ = _parse(h)
    raises = [e for e in pre if e["action"] in ("bet", "raise")]
    limpers = sum(1 for e in pre if e["action"] == "call") if not raises else 0
    eff_bb = _effective(h, seat) / bb
    behind = _players_behind(h, seat)
    stack_total = h.stacks[seat] + h.bet[seat]
    pot = h.pot_total()
    to_call = lg.call_amount

    if not raises:
        if eff_bb <= P["push_bb"]:
            steal = _steal_factor(h, seat, memory, P)
            if p <= push_range(eff_bb, behind) * P["push"] * steal * (0.7 if limpers else 1.0):
                return _shove(lg)
            if lg.can_check:
                return ("check", None)
            if to_call <= 0.5 * bb and p <= 0.35:  # small blind completes cheaply with a playable hand
                return ("call", None)
            return ("fold", None)
        steal = _steal_factor(h, seat, memory, P)
        open_pct = min(1.0, _behind_table(_OPEN, behind) * P["open"] * steal * (0.7 if limpers else 1.0))
        if p <= open_pct:
            target = (3 if behind == 1 else 2.5) * bb + limpers * bb
            return _raise(lg, target, stack_total)
        if lg.can_check:
            return ("check", None)
        if p <= P["limp"] or (to_call <= 0.5 * bb and p <= max(P["limp"], 0.3)):
            return ("call", None)
        return ("fold", None)

    # facing at least one raise
    last = raises[-1]
    raiser = last["seat"]
    r_pct = _preflop_range(h, raiser, pre, memory, P)
    # everyone who put chips in voluntarily is in our way
    opp_seats = [s for s in range(h.n) if s != seat and h.in_hand[s] and not h.folded[s]
                 and any(e["seat"] == s and e["action"] in ("bet", "raise", "call") for e in pre)]
    committing = to_call >= 0.35 * h.stacks[seat] or last["all_in"] or eff_bb <= P["push_bb"] + 3
    if committing:
        ranges = [Range(_preflop_range(h, s, pre, memory, P)) for s in opp_seats] or [Range(r_pct)]
        eq = equity([a, b], [], ranges, rng, iters=2 * P["iters"])  # our tournament is at stake: look harder
        if lg.max_raise_to is not None and not last["all_in"]:
            # we'd be shoving: count what the raiser must add to call
            risk = h.stacks[seat]
            their_call = min(h.stacks[raiser] + h.bet[raiser], stack_total) - h.bet[raiser]
            need = risk / (pot + risk + their_call)
            fold_eq = 0.25 if len(raises) == 1 else 0.1
            if eq * (1 - fold_eq) + fold_eq * 1.0 >= need + 0.08 + 0.5 * _icm_premium(h, seat, P):
                return _shove(lg)
        need = to_call / (pot + to_call) + max(P["margin"], 0.0) + 0.01 * behind + _icm_premium(h, seat, P)
        if eq >= need:
            return ("call", None)
        return ("fold", None)

    n_raises = len(raises)
    value_cut = r_pct * P["three"] * (0.6 if n_raises >= 2 else 1.0)
    call_cut = r_pct * P["call"] * (0.6 if n_raises >= 2 else 1.0)
    if to_call <= 0.35 * pot:  # getting a good price (e.g. the big blind against a min-raise)
        call_cut *= 1.5
    if behind >= 2:
        call_cut *= 0.85
    if p <= value_cut or p <= 0.012:
        target = h.cur * (3.0 if n_raises == 1 else 2.3) + limpers * bb
        return _raise(lg, target, stack_total)
    if n_raises == 1 and p <= 0.5 and rng.random() < P["bluff3"]:
        return _raise(lg, h.cur * 3.0, stack_total)
    if p <= call_cut:
        return ("call", None)
    return _check_or_fold(lg)


def _postflop(h, seat, P, rng, memory, lg):
    hole = h.hole[seat]
    pre, post_aggr = _parse(h)
    opps = [s for s in range(h.n) if s != seat and h.in_hand[s] and not h.folded[s]]
    read = P["read"]
    ranges = [Range(_preflop_range(h, s, pre, memory, P), post_aggr.get(s, 0), _bluff_rate(memory, s, read))
              for s in opps]
    eq = equity(hole, h.board, ranges, rng, iters=P["iters"])
    pot = h.pot_total()
    to_call = lg.call_amount
    stack_total = h.stacks[seat] + h.bet[seat]
    fold_rate = _fold_rate(memory, opps)
    ex = P["exploit"]
    # Against players who fold a lot, bluff more and value-bet a little thicker; against callers, the reverse.
    bluff = P["bluff"] * (1 + ex * (fold_rate - 0.4) * 3)
    value = P["value"] + ex * (fold_rate - 0.4) * 0.15
    behind = h.stacks[seat]

    if to_call == 0:
        if lg.min_raise_to is None:
            return ("check", None)
        if eq >= value:
            size = P["bet"] * (1.2 if eq > 0.8 else 1.0)
            return _raise(lg, pot * size, stack_total)
        if len(opps) <= 2 and eq < value - 0.15 and rng.random() < max(0.0, bluff):
            return _raise(lg, pot * P["bet"], stack_total)
        return ("check", None)

    odds = to_call / (pot + to_call)
    if eq >= P["raise_eq"] and lg.min_raise_to is not None:
        return _raise(lg, h.cur + (pot + to_call) * 0.8, stack_total)
    margin = P["margin"]
    if to_call >= 0.5 * behind:  # calling off most of our stack
        margin = max(margin, 0.0) + _icm_premium(h, seat, P) * 0.7
    if eq >= odds + margin:
        return ("call", None)
    # an occasional bluff-raise heads-up before the river, when it isn't simply a call for the rest
    if (lg.min_raise_to is not None and len(opps) == 1 and h.street != "river" and to_call < 0.5 * behind
            and rng.random() < bluff * 0.3 * fold_rate):
        return _raise(lg, h.cur * 2.5, stack_total)
    return ("fold", None)
