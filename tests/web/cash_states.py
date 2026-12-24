"""Hand-built cash table states for layout tests and screenshots: the tallest, widest cash screens we can build
(six seats with the longest bot names, 25/50 stakes, your stack in six digits, bots as deep as they get (a bot above
250 big blinds leaves, so at most 250bb plus one pot: 37,500), a long session line with the top-up link, notes)."""
from __future__ import annotations

import states
from einkpoker.poker import engine
from einkpoker.web import cash, game

LONG = states.LONG


def _table(stacks, button, deck, sb=25, bb=50):
    g = cash.new_table(6, sb, bb)
    g["names"] = [None] + [LONG] * 5
    g["hand_no"], g["button"] = 1234, button
    g["until"] = 1234 + cash.NIGHT_HANDS
    g["salt"] = "00" * 16
    g["hash"] = game.deck_hash(deck, g["salt"])[:8]
    g["hands"], g["net"], g["house_net"] = 1233, -123450, 123450  # -2,469 bb
    g["buyin"] = 987650
    g["hud"] = {str(s): {"hands": 1234, "vpip": 1234, "pfr": 1234, "tb_can": 500, "tb": 500, "aggr": 999, "calls": 9}
                for s in range(6)}
    g["stacks"] = list(stacks)
    return g, engine.new_hand(stacks, button, sb, bb, deck)


def _done(g, h, phase):
    g["hand"], g["phase"] = h.to_dict(), phase
    if h.finished:
        g["last"] = {"no": g["hand_no"], "hand": h.to_dict(), "salt": g["salt"], "names": list(g["names"]),
                     "shown": g["hash"]}
        g["stacks"] = list(h.stacks)
    return g


def short_your_turn() -> dict:
    """You're short (top-up offered), facing a bet and callers on the flop, with notes about skipped hands. (Facing a
    raise, 48bb would leave only All in: the sizes would leave less than half a pot behind.)"""
    deck = states._deck("Ah Kd 2c 3c 4c 5c 6c 7c 8c 9c Tc Jc Qh Qs Qd 9h 8h")
    g, h = _table([2400, 37500, 37500, 37500, 37500, 37500], 0, deck)
    while h.street == "preflop":
        engine.act(h, h.to_act, "call")
    engine.act(h, h.to_act, "raise", 300)
    while h.to_act != 0:
        engine.act(h, h.to_act, "call")
    g["notes"], g["skipped"] = states.NOTES[-2:], 7
    return _done(g, h, "act")


def showdown() -> dict:
    """Everyone all in preflop: six hands shown, side pots, several winners; you saw it, so Next hand."""
    deck = states._deck("As Ks Qs Js Ts 9s 8s 7s 6s 5s 4s 3s Ah Kh Qh Jh Th")
    g, h = _table([123456, 2000, 4000, 29999, 31111, 37500], 0, deck)
    while not h.finished:
        lg = engine.legal(h)
        engine.act(h, h.to_act, "raise", lg.max_raise_to) if lg.max_raise_to is not None else \
            engine.act(h, h.to_act, "call")
    g["topup"] = False
    return _done(g, h, "result")


def busted() -> dict:
    """You shoved 7c 2d into five bigger hands and lost it all: Rebuy is the default, Leave beside it."""
    deck = states._deck("As Ks Qs Js Ts 7c Ah Kh Qh Jh Th 2d 3c 4c 8d 9c 5h")
    g, h = _table([2000, 37500, 4000, 29999, 31111, 37450], 0, deck)
    while not h.finished:
        lg = engine.legal(h)
        engine.act(h, h.to_act, "raise", lg.max_raise_to) if lg.max_raise_to is not None else \
            engine.act(h, h.to_act, "call")
    assert h.stacks[0] == 0
    return _done(g, h, "busted")


def four_raises() -> dict:
    """Six figures behind in a 4-bet pot, facing a flop bet: four raise buttons with the longest amounts."""
    deck = states._deck("Ah Kd 2c 3c 4c 5c 6c 7c 8c 9c Tc Jc Qh Qs Qd 9h 8h")
    g, h = _table([123456, 37500, 37500, 37500, 37500, 37500], 0, deck)
    for k, to in [("fold", None)] * 3 + [("raise", 125), ("fold", None), ("raise", 500), ("raise", 1250),
                                         ("call", None), ("raise", 3000)]:
        engine.act(h, h.to_act, k, to)
    assert h.to_act == 0 and h.street == "flop"
    g["notes"], g["skipped"] = states.NOTES[-2:], 7
    return _done(g, h, "act")


def last_hand() -> dict:
    """The showdown again, as the night's last hand: Cash out is the main button."""
    g = showdown()
    g["until"] = g["hand_no"]
    return g


STATES = {"cash-last-hand": last_hand, "cash-short": short_your_turn, "cash-four-raises": four_raises,
          "cash-showdown": showdown, "cash-busted": busted}  # a finished hand last: the fit test reads its history next


def install(store, account_id: int, g: dict):
    store.save_game(account_id, cash.KIND, g)
