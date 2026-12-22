"""Hand-built table states for layout tests and screenshots: the tallest screens we can think of.

Each builder returns a saved-game dict (as einkpoker.web.game stores it) with the longest bot names.
"""
from __future__ import annotations

from einkpoker.poker import engine
from einkpoker.poker.cards import parse_many
from einkpoker.web import game

LONG = "Marigold"
NOTES = [f"Hand {i}: auto-folded 7c 2d. Marigold wins 1,234 with two pair, queens and nines, ace kicker."
         for i in range(1, 6)]


def _deck(text: str) -> list[int]:
    head = parse_many(text)
    return head + [c for c in range(52) if c not in head]


def _game(n: int, stacks, button: int, deck, hand_no: int = 31) -> tuple[dict, engine.Hand]:
    g = game.new_game(n, 250)
    g["names"] = [None] + [LONG] * (n - 1)
    g["hand_no"] = hand_no
    g["hud"] = {str(s): {"hands": 1234, "vpip": 1234, "pfr": 1234, "tb_can": 500, "tb": 500, "aggr": 999, "calls": 9}
                for s in range(n)}
    g["button"] = button
    g["salt"] = "00" * 16
    g["hash"] = game.deck_hash(deck, g["salt"])[:8]
    sb, bb = 100, 200
    return g, engine.new_hand(stacks, button, sb, bb, deck)


def _done(g, h, phase):
    g["hand"] = h.to_dict()
    g["phase"] = phase
    if h.finished:
        g["last"] = {"no": g["hand_no"], "hand": h.to_dict(), "salt": g["salt"], "shown": g["hash"]}
        g["stacks"] = list(h.stacks)
    return g


def your_turn_flop() -> dict:
    """Six seats, a flop bet and a raise in front of you, notes about skipped hands."""
    g, h = _game(6, [12345] * 6, 0, _deck("Ah Kd 2c 3c 4c 5c 6c 7c 8c 9c Tc Jc Qh Qs Qd 9h 8h"))
    while h.street == "preflop":
        engine.act(h, h.to_act, "call")  # everyone limps; the big blind checks
    engine.act(h, h.to_act, "raise", 1200)
    engine.act(h, h.to_act, "raise", 3600)
    while h.to_act != 0:
        engine.act(h, h.to_act, "call")
    g["notes"], g["skipped"] = NOTES[-2:], 7  # the table shows the last two and a count
    return _done(g, h, "act")


def bot_all_in_facing_you() -> dict:
    """You are on the button; under the gun shoves, one bot calls, and you must decide."""
    g, h = _game(6, [12345] * 6, 0, _deck("Ah Kd"))
    engine.act(h, 3, "raise", 12345)
    engine.act(h, 4, "call")
    engine.act(h, 5, "fold")
    assert h.to_act == 0
    return _done(g, h, "act")


def showdown_side_pots() -> dict:
    """Everyone all in preflop with different stacks: six hands shown, several pots, several winners."""
    deck = _deck("As Ks Qs Js Ts 9s 8s 7s 6s 5s 4s 3s Ah Kh Qh Jh Th")
    g, h = _game(6, [1500, 300, 600, 900, 1200, 1500], 0, deck)
    while not h.finished:
        lg = engine.legal(h)
        if lg.max_raise_to is not None:
            engine.act(h, h.to_act, "raise", lg.max_raise_to)
        else:
            engine.act(h, h.to_act, "call")
    return _done(g, h, "result")


def four_raises_turn() -> dict:
    """Your turn to bet on the turn, deep: the widest raise row (All in, 150%, 33%, 75%), with notes."""
    g, h = _game(6, [12345] * 6, 0, _deck("Ah Kd 2c 3c 4c 5c 6c 7c 8c 9c Tc Jc Qh Qs Qd 9h 8h"))
    for k, to in [("fold", None)] * 3 + [("raise", 500), ("call", None), ("call", None),
                                         ("check", None), ("check", None), ("raise", 500), ("call", None),
                                         ("call", None), ("check", None), ("check", None)]:
        engine.act(h, h.to_act, k, to)
    assert h.to_act == 0 and h.street == "turn"
    g["notes"], g["skipped"] = NOTES[-2:], 7
    return _done(g, h, "act")


def hero_deck(mine: str, board: str, n: int = 6) -> list[int]:
    """A deck that deals you (seat 0, on the button) `mine` and then `board`; the bots get whatever is left."""
    want = parse_many(mine) + parse_many(board)
    rest = iter(c for c in range(52) if c not in want)
    first = [next(rest) for _ in range(n - 1)] + [want[0]] + [next(rest) for _ in range(n - 1)] + [want[1]]
    return first + want[2:] + list(rest)


def river_fold() -> dict:
    """No showdown: you called under the gun's open on the button, checked to the river and folded to a bet. The
    hand's result stays on screen (rob, 2026-12-21), with notes about earlier skipped hands."""
    g, h = _game(6, [12345] * 6, 0, hero_deck("Jh Td", "9c 4d 2s Kh 3c"))
    for k, to in [("raise", 500), ("fold", None), ("fold", None), ("call", None), ("fold", None),
                  ("fold", None)] + [("check", None)] * 4 + [("raise", 1100), ("fold", None)]:
        engine.act(h, h.to_act, k, to)
    assert h.finished
    g["notes"], g["skipped"] = NOTES[-2:], 7
    return _done(g, h, "result")


def flop_words() -> dict:
    """Your turn on the flop with a made hand: its words beside your cards."""
    g, h = _game(6, [12345] * 6, 0, hero_deck("Ah Kd", "As 9c 4d 2s Kh"))
    for k, to in [("raise", 500), ("fold", None), ("fold", None), ("call", None), ("fold", None),
                  ("fold", None), ("raise", 700)]:
        engine.act(h, h.to_act, k, to)
    assert h.to_act == 0 and h.street == "flop"
    return _done(g, h, "act")


def river_words() -> dict:
    """The longest hand words there are ("two pair, queens and sevens, three kicker") next to a six-figure pot."""
    g, h = _game(6, [123456] * 6, 0, hero_deck("Qh 7d", "Qs 7c 3h 3d 2s"))
    for k, to in [("raise", 20000), ("call", None), ("call", None), ("call", None), ("call", None),
                  ("call", None)] + [("check", None)] * 10 + [("check", None), ("raise", 30000)]:
        engine.act(h, h.to_act, k, to)
    while h.to_act != 0:
        engine.act(h, h.to_act, "call")
    assert h.street == "river"
    g["notes"], g["skipped"] = NOTES[-2:], 7
    return _done(g, h, "act")


STATES = {"your-turn": your_turn_flop, "bot-all-in": bot_all_in_facing_you, "four-raises": four_raises_turn,
          "flop-words": flop_words, "river-words": river_words, "river-fold": river_fold,
          "showdown": showdown_side_pots}  # showdown last: the fit test reads its hand history next


def install(store, account_id: int, g: dict):
    store.save_game(account_id, game.KIND, g)
