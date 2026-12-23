"""No-limit hold'em hand state machine. Contract: docs/engine-api.md.

A Hand holds only plain ints, strs, bools, lists and dicts, so `to_dict()` is JSON-ready and `from_dict()` restores
it exactly. Randomness never happens here: the caller passes the deck in dealing order.

Betting model, per street:
- `cur` is the street total to match. Preflop it starts at the big blind even if the big blind was short.
- `min_inc` is the size of the last full raise (the big blind at the start of each street).
- `acted[s]` says s has acted voluntarily this street; `acted_at[s]` is `cur` right after that action.
  A seat may raise if it hasn't acted yet, or if the bet has gone up by at least a full raise since it last acted.
  So a short all-in doesn't reopen the betting, but several short all-ins that add up to a full raise do.
- A seat still has to act while it is in, not all in, and either hasn't acted or is behind `cur`. When it is the
  only one left who isn't all in, it only has to act while it owes chips to someone still in the hand.
- Minimum raise after a short opening all-in: if the first bet of a street (or a short big blind preflop) is an all-in
  for less than the big blind, `cur` becomes that amount but `min_inc` stays the big blind, so the least raise is to
  that amount plus a big blind (big blind 20, all-in bet of 15: next raise at least to 35; calling is 15). A player
  who checked before that short bet only faces less than a full bet, so the betting is not reopened for them: they
  may call or fold but not raise, unless later raises add up to a full raise over their check.

Seat order: the "effective button" is the button, except heads-up, where it is the small blind (the small blind is
the button heads-up, even when the real button sits on a busted seat). Dealing starts with the first live seat after
the effective button, postflop action starts there too, and showdown order and odd chips go clockwise from it.

`Hand.log` events (plain dicts, cards as text). "deal" holds every seat's hole cards, so anything shown to a player
or a bot must come from `public_view(h, seat)`, which hides other players' cards unless they appear in a "show" event:
    {"type": "start", "button", "sb", "bb", "stacks", "sb_seat", "bb_seat"}
    {"type": "blind", "seat", "blind": "sb"|"bb", "amount", "all_in"}
    {"type": "deal", "seat", "cards": ["Ah", "Kd"]}
    {"type": "action", "seat", "street", "action": "fold"|"check"|"call"|"bet"|"raise", "amount", "to"?, "all_in"}
        amount = chips put in by this action; to = street total after it (call, bet, raise only)
    {"type": "swap", "seat", "old", "cards"}                  a story-mode helper changed a hand (swap_hole)
    {"type": "uncalled", "seat", "amount"}                    chips nobody matched, returned
    {"type": "board", "street", "cards", "board"}
    {"type": "show", "seat", "cards", "category", "hand"}     hand = describe(), e.g. "pair of nines, king kicker"
    {"type": "award", "pot": index, "amount", "seats", "amounts", "hand"}   hand is None when uncontested
    {"type": "end", "stacks"}
Other fields: `seq` counts actions and swaps (for stale-form checks), `won[s]` is what s collected from pots,
`sb_seat` and `bb_seat` are the blinds, `committed[s]` is s's total in the pot.

Saved hands carry `"v": VERSION`. `from_dict()` accepts older or partial dicts and fills missing fields with defaults.
"""
import copy
from typing import NamedTuple

from .cards import fmt
from .evaluate import category, describe, rank7

STREETS = ("preflop", "flop", "turn", "river", "showdown")
VERSION = 1


class IllegalAction(ValueError):
    pass


class Legal(NamedTuple):
    can_fold: bool
    can_check: bool
    call_amount: int
    min_raise_to: int | None
    max_raise_to: int | None


_FIELDS = ("n", "button", "sb", "bb", "sb_seat", "bb_seat", "start_stacks", "stacks", "in_hand", "folded", "hole",
           "board", "deck", "deck_pos", "street", "to_act", "finished", "bet", "committed", "acted", "acted_at",
           "cur", "min_inc", "won", "final_pots", "seq", "log")


class Hand:
    """One hand of hold'em. Build it with new_hand(); change it only with act()."""

    def pots(self):
        """[{'amount': int, 'eligible': [seats]}, ...]: main pot first, then side pots. Includes this street's bets.
        Once the hand is finished, these are the pots as they were awarded."""
        return copy.deepcopy(self.final_pots if self.finished else _pots(self))

    def pot_total(self):
        return sum(self.committed)

    def to_dict(self):
        d = copy.deepcopy({f: getattr(self, f) for f in _FIELDS})
        d["v"] = VERSION
        return d

    @classmethod
    def from_dict(cls, d):
        """Restore a Hand saved by to_dict(). Older saves (no "v", or missing fields) get defaults for what's missing.
        Raises ValueError (not KeyError) if the dict can't be a saved hand or is from a newer version."""
        d = _migrate(d)
        h = cls.__new__(cls)
        for f in _FIELDS:
            setattr(h, f, copy.deepcopy(d[f]))
        return h

    def __eq__(self, other):
        return isinstance(other, Hand) and self.to_dict() == other.to_dict()

    def __repr__(self):
        return f"<Hand {self.street} to_act={self.to_act} stacks={self.stacks} finished={self.finished}>"


def _migrate(d):
    if not isinstance(d, dict) or not isinstance(d.get("stacks"), list):
        raise ValueError("not a saved hand: no stacks")
    v = d.get("v", 0)
    if not isinstance(v, int) or v > VERSION:
        raise ValueError(f"saved hand version {v!r} is newer than this engine ({VERSION})")
    d = dict(d)
    d.pop("v", None)
    n = d.get("n", len(d["stacks"]))
    start = next((e for e in d.get("log", []) if isinstance(e, dict) and e.get("type") == "start"), {})
    bb = d.get("bb", start.get("bb", 0))
    defaults = {
        "n": n, "button": start.get("button", 0), "sb": start.get("sb", 0), "bb": bb,
        "sb_seat": start.get("sb_seat"), "bb_seat": start.get("bb_seat"),
        "start_stacks": start.get("stacks", list(d["stacks"])),
        "in_hand": [x > 0 for x in start.get("stacks", d["stacks"])],
        "folded": [False] * n, "hole": [None] * n, "board": [], "deck": [], "deck_pos": 0,
        "street": "preflop", "to_act": None, "finished": False, "bet": [0] * n, "committed": [0] * n,
        "acted": [False] * n, "acted_at": [0] * n, "cur": 0, "min_inc": bb, "won": [0] * n, "final_pots": None,
        "seq": 0, "log": [],
    }
    for f in _FIELDS:
        if f not in d:
            d[f] = defaults[f]
    return d


# ---------- seats ----------

def _live_after(h, seat, live):
    """Seats in `live` clockwise after `seat` (not including it), one full lap."""
    return [(seat + i) % h.n for i in range(1, h.n + 1) if (seat + i) % h.n in live]


def _eff_button(h):
    """The button for seat order: heads-up it is the small blind, even when the real button is on a busted seat."""
    return h.sb_seat if sum(h.in_hand) == 2 else h.button


def _active(h, s):
    """In the hand, not folded, and has chips behind (so can still bet)."""
    return h.in_hand[s] and not h.folded[s] and h.stacks[s] > 0


def _contenders(h):
    return [s for s in range(h.n) if h.in_hand[s] and not h.folded[s]]


def _others_active(h, s):
    return any(_active(h, o) for o in range(h.n) if o != s)


def _owed(h, s):
    owe = min(max(h.cur - h.bet[s], 0), h.stacks[s])
    if not _others_active(h, s):
        # everyone else still in is all in: only match what they have put in, the rest could never be called
        top = max((h.bet[o] for o in _contenders(h) if o != s), default=0)
        owe = min(owe, max(top - h.bet[s], 0))
    return owe


def _needs_to_act(h, s):
    if not _active(h, s):
        return False
    if h.acted[s] and h.bet[s] >= h.cur:
        return False
    if not _others_active(h, s):
        return _owed(h, s) > 0
    return True


def _can_raise(h, s):
    if not _others_active(h, s):
        return False
    if h.bet[s] + h.stacks[s] <= h.cur:
        return False
    return not h.acted[s] or h.cur - h.acted_at[s] >= h.min_inc


def _next_to_act(h, after):
    for i in range(1, h.n + 1):
        s = (after + i) % h.n
        if _needs_to_act(h, s):
            return s
    return None


# ---------- building a hand ----------

def new_hand(stacks, button, sb, bb, deck):
    """Post blinds, deal two cards each, and return the Hand with `to_act` set (or already finished if nobody can act).

    `stacks[i] == 0` means seat i is empty or busted. `deck` is the cards in dealing order: hole cards one at a time
    from the first live seat after the button, twice round, then flop, turn and river. No burn cards.
    """
    stacks = [int(x) for x in stacks]
    n = len(stacks)
    if any(x < 0 for x in stacks):
        raise ValueError("negative stack")
    live = {i for i in range(n) if stacks[i] > 0}
    if len(live) < 2:
        raise ValueError("need at least two players with chips")
    if not 0 <= button < n:
        raise ValueError("button out of range")
    if not 0 < sb <= bb:
        raise ValueError("need 0 < sb <= bb")
    deck = [int(c) for c in deck]
    if len(set(deck)) != len(deck) or any(not 0 <= c < 52 for c in deck):
        raise ValueError("deck has repeated or invalid cards")
    if len(deck) < 2 * len(live) + 5:
        raise ValueError("deck too short")

    h = Hand.__new__(Hand)
    h.n, h.button, h.sb, h.bb = n, button, sb, bb
    h.start_stacks = list(stacks)
    h.stacks = list(stacks)
    h.in_hand = [i in live for i in range(n)]
    h.folded = [False] * n
    h.hole = [None] * n
    h.board = []
    h.deck = deck
    h.deck_pos = 0
    h.street = "preflop"
    h.to_act = None
    h.finished = False
    h.bet = [0] * n
    h.committed = [0] * n
    h.acted = [False] * n
    h.acted_at = [0] * n
    h.won = [0] * n
    h.final_pots = None
    h.seq = 0
    h.log = []

    order = _live_after(h, button, live)  # first live seat after the button ... the button (or last live seat)
    if len(live) == 2:
        h.sb_seat = button if button in live else order[0]
        h.bb_seat = order[0] if h.sb_seat == button else order[1]
    else:
        h.sb_seat, h.bb_seat = order[0], order[1]
    order = _live_after(h, _eff_button(h), live)  # deal order: heads-up the big blind gets the first card

    h.log.append({"type": "start", "button": button, "sb": sb, "bb": bb, "stacks": list(stacks),
                  "sb_seat": h.sb_seat, "bb_seat": h.bb_seat})
    for seat, kind, amount in ((h.sb_seat, "sb", sb), (h.bb_seat, "bb", bb)):
        paid = _put(h, seat, amount)
        h.log.append({"type": "blind", "seat": seat, "blind": kind, "amount": paid, "all_in": h.stacks[seat] == 0})
    h.cur = max(bb, max(h.bet))
    h.min_inc = bb

    hole = {s: [] for s in order}
    for _ in range(2):
        for s in order:
            hole[s].append(_draw(h))
    for s in order:
        h.hole[s] = hole[s]
        h.log.append({"type": "deal", "seat": s, "cards": [fmt(c) for c in hole[s]]})

    h.to_act = _next_to_act(h, h.bb_seat)
    if h.to_act is None:
        _close_street(h)
    return h


def _put(h, s, amount):
    amount = min(amount, h.stacks[s])
    h.stacks[s] -= amount
    h.bet[s] += amount
    h.committed[s] += amount
    return amount


def _draw(h):
    c = h.deck[h.deck_pos]
    h.deck_pos += 1
    return c


# ---------- acting ----------

def legal(h):
    """What the seat in `h.to_act` may do. A finished hand gets all-False/None."""
    if h.finished or h.to_act is None:
        return Legal(False, False, 0, None, None)
    s = h.to_act
    owe = _owed(h, s)
    if _can_raise(h, s):
        top = h.bet[s] + h.stacks[s]
        lo, hi = min(h.cur + h.min_inc, top), top
    else:
        lo = hi = None
    return Legal(True, owe == 0, owe, lo, hi)


def act(h, seat, kind, to=None):
    """Apply one action for `seat`. kind: 'fold', 'check', 'call' or 'raise' (also an opening bet; `to` is the
    street total). Raises IllegalAction for anything not allowed."""
    if h.finished:
        raise IllegalAction("the hand is over")
    if seat != h.to_act:
        raise IllegalAction(f"it is seat {h.to_act}'s turn, not seat {seat}'s")
    lg = legal(h)
    s = seat
    entry = {"type": "action", "seat": s, "street": h.street}
    if kind == "fold":
        h.folded[s] = True
        entry.update(action="fold", amount=0)
    elif kind == "check" or (kind == "call" and lg.call_amount == 0):
        if not lg.can_check:
            raise IllegalAction(f"can't check, {lg.call_amount} to call")
        entry.update(action="check", amount=0)
    elif kind == "call":
        paid = _put(h, s, lg.call_amount)
        entry.update(action="call", amount=paid, to=h.bet[s])
    elif kind == "raise":
        if lg.min_raise_to is None:
            raise IllegalAction("raising is not allowed here")
        if isinstance(to, bool) or not isinstance(to, int):
            raise IllegalAction("a raise needs an integer 'to' (the street total)")
        all_in = h.bet[s] + h.stacks[s]
        if to > lg.max_raise_to:
            raise IllegalAction(f"can't raise to {to}, most is {lg.max_raise_to}")
        if to < lg.min_raise_to and to != all_in:
            raise IllegalAction(f"can't raise to {to}, least is {lg.min_raise_to}")
        opening = h.cur == 0
        if to - h.cur >= h.min_inc:
            h.min_inc = to - h.cur
        h.cur = to
        paid = _put(h, s, to - h.bet[s])
        entry.update(action="bet" if opening else "raise", amount=paid, to=to)
    else:
        raise IllegalAction(f"unknown action {kind!r}")
    entry["all_in"] = h.stacks[s] == 0 and not h.folded[s]
    h.acted[s] = True
    h.acted_at[s] = h.cur
    h.seq += 1
    h.log.append(entry)

    if len(_contenders(h)) == 1:
        h.to_act = None
        _close_street(h)
        return
    h.to_act = _next_to_act(h, s)
    if h.to_act is None:
        _close_street(h)


# ---------- streets and settlement ----------

def _close_street(h):
    """Betting on this street is over: return any uncalled chips, then deal on, show down, or award a folded pot."""
    h.to_act = None
    _return_uncalled(h)
    if len(_contenders(h)) == 1:
        _settle(h, showdown=False)
        return
    while True:
        i = STREETS.index(h.street)
        if h.street == "river":
            _settle(h, showdown=True)
            return
        h.street = STREETS[i + 1]
        new = [_draw(h) for _ in range(3 if h.street == "flop" else 1)]
        h.board.extend(new)
        h.log.append({"type": "board", "street": h.street, "cards": [fmt(c) for c in new],
                      "board": [fmt(c) for c in h.board]})
        h.bet = [0] * h.n
        h.acted = [False] * h.n
        h.acted_at = [0] * h.n
        h.cur = 0
        h.min_inc = h.bb
        h.to_act = _next_to_act(h, _eff_button(h))
        if h.to_act is not None:
            return


def _return_uncalled(h):
    top = max(h.committed)
    leaders = [s for s in range(h.n) if h.committed[s] == top]
    if len(leaders) != 1:
        return
    s = leaders[0]
    second = max(h.committed[o] for o in range(h.n) if o != s)
    extra = top - second
    if extra > 0:
        h.committed[s] -= extra
        h.bet[s] -= extra
        h.stacks[s] += extra
        h.log.append({"type": "uncalled", "seat": s, "amount": extra})


def _pots(h):
    """Pots by all-in level. Eligible: contenders who covered the level, or who can still put chips in."""
    contenders = _contenders(h)
    levels = sorted({h.committed[s] for s in contenders if h.stacks[s] == 0} | {max(h.committed)})
    pots, prev = [], 0
    for lv in levels:
        amount = sum(min(c, lv) - min(c, prev) for c in h.committed)
        elig = [s for s in contenders if h.committed[s] >= lv or h.stacks[s] > 0]
        prev = lv
        if amount == 0:
            continue
        if pots and (not elig or pots[-1]["eligible"] == elig):
            pots[-1]["amount"] += amount  # nobody new to contest it: same pot
        else:
            pots.append({"amount": amount, "eligible": elig})
    return pots


def _clockwise_from_button(h, seats):
    b = _eff_button(h)
    return sorted(seats, key=lambda s: (s - b - 1) % h.n)


def _settle(h, showdown):
    h.to_act = None
    contenders = _contenders(h)
    ranks = {}
    if showdown:
        h.street = "showdown"
        for s in _clockwise_from_button(h, contenders):
            ranks[s] = rank7(h.hole[s] + h.board)
            h.log.append({"type": "show", "seat": s, "cards": [fmt(c) for c in h.hole[s]],
                          "category": category(ranks[s]), "hand": describe(ranks[s])})
    h.final_pots = _pots(h)
    for i, pot in enumerate(h.final_pots):
        elig = pot["eligible"]
        if showdown and len(elig) > 1:
            best = max(ranks[s] for s in elig)
            winners = _clockwise_from_button(h, [s for s in elig if ranks[s] == best])
            hand = describe(best)
        else:
            winners, hand = elig, None
        share, odd = divmod(pot["amount"], len(winners))
        amounts = [share + (1 if j < odd else 0) for j in range(len(winners))]
        for s, a in zip(winners, amounts, strict=True):
            h.stacks[s] += a
            h.won[s] += a
        h.log.append({"type": "award", "pot": i, "amount": pot["amount"], "seats": winners, "amounts": amounts,
                      "hand": hand})
    h.finished = True
    h.log.append({"type": "end", "stacks": list(h.stacks)})


# ---------- what one seat may see ----------

def swap_hole(h, seat):
    """A house rule for the story modes: `seat`, on its turn before the flop, throws its two cards away and gets the
    last two cards of the deck. The deck itself doesn't change (the board still comes off its top), so its published
    hash still checks out. Other players see that it happened, never the cards."""
    if h.finished or h.to_act != seat or h.street != "preflop":
        raise IllegalAction("cards can be swapped only on your turn before the flop")
    swaps = sum(1 for e in h.log if e["type"] == "swap")
    top = len(h.deck) - 2 * swaps
    if top - 2 < h.deck_pos + 5:
        raise IllegalAction("not enough cards left to swap")
    old, h.hole[seat] = h.hole[seat], [h.deck[top - 1], h.deck[top - 2]]
    h.seq += 1
    h.log.append({"type": "swap", "seat": seat, "old": [fmt(c) for c in old], "cards": [fmt(c) for c in h.hole[seat]]})


def public_view(h, seat):
    """A JSON-ready dict of what `seat` may know (seat=None: a spectator). Bots and the web layer use only this.

    No deck. `hole[s]` is s's cards (ints) only for `seat` itself and for seats that showed at showdown, else None.
    The log is the same as `h.log` except that other seats' "deal" events have `"cards": None` unless they showed, and
    their "swap" events never have cards.
    `legal` is legal(h) as a dict when it is `seat`'s turn, else None. `pots` is h.pots().
    """
    shown = {e["seat"] for e in h.log if e["type"] == "show"}
    see = shown | ({seat} if seat is not None else set())
    log = []
    for e in h.log:
        if e["type"] == "deal" and e["seat"] not in see:
            e = dict(e, cards=None)
        elif e["type"] == "swap" and e["seat"] != seat:
            e = dict(e, old=None, cards=None)
        log.append(copy.deepcopy(e))
    lg = legal(h)._asdict() if seat is not None and h.to_act == seat and not h.finished else None
    return {
        "v": VERSION, "seat": seat, "n": h.n, "button": h.button, "sb": h.sb, "bb": h.bb,
        "sb_seat": h.sb_seat, "bb_seat": h.bb_seat, "street": h.street, "to_act": h.to_act, "finished": h.finished,
        "seq": h.seq, "start_stacks": list(h.start_stacks), "stacks": list(h.stacks), "in_hand": list(h.in_hand),
        "folded": list(h.folded), "bet": list(h.bet), "committed": list(h.committed), "acted": list(h.acted),
        "acted_at": list(h.acted_at), "cur": h.cur, "min_inc": h.min_inc, "won": list(h.won),
        "board": list(h.board), "hole": [list(c) if c is not None and s in see else None for s, c in enumerate(h.hole)],
        "pots": h.pots(), "pot_total": h.pot_total(), "legal": lg, "log": log,
    }
