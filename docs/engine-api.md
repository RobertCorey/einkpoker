# Engine API (contract for `src/einkpoker/poker/`)

Pinned by `tests/acceptance/test_engine.py` and `test_bots_sim.py`. The package is pure Python: no web, database,
clock or global random state. Randomness comes in as a `random.Random` or an explicit deck.

## cards.py
- A card is an int 0..51. `rank = c >> 2` (0 = deuce ... 12 = ace), `suit = c & 3` in the order `"cdhs"`.
- `parse("Ah") -> int`, `fmt(int) -> "Ah"`, `parse_many("Ah Kd") -> list[int]`. Text is always letters (rob's choice), never suit symbols.

## evaluate.py
- `rank7(cards) -> tuple`: works for 5, 6 or 7 cards, returns a comparable tuple (bigger is better) of the best five.
- `category(rank) -> str`: one of "high card", "pair", "two pair", "trips", "straight", "flush", "full house", "quads", "straight flush".
- `describe(rank) -> str`: English, e.g. "pair of nines, king kicker" (for hand history).

## engine.py
- `new_hand(stacks, button, sb, bb, deck) -> Hand`. A `stacks[i] == 0` seat is empty or busted and is skipped. Blinds go to the next live seats after the button (heads-up: the button posts the small blind). A stack smaller than its blind posts what it has, all in.
- Dealing: one card at a time starting with the first live seat after the button, round robin twice; then flop (3), turn, river from the top of `deck`. No burn cards.
- `Hand` fields: `to_act: int | None`, `finished: bool`, `stacks: list[int]` (chips behind; final once finished), `hole: list[list[int] | None]`, `board: list[int]`, `button`, `street` ("preflop", "flop", "turn", "river", "showdown"), `log` (list of events for hand history), `pots()` / `pot_total()`.
- `legal(h) -> Legal(can_fold, can_check, call_amount, min_raise_to, max_raise_to)`. `call_amount` is capped at the stack. `min_raise_to` / `max_raise_to` are street totals, both `None` when raising isn't allowed (nobody left to raise, or a short all-in didn't reopen the betting). Folding is always legal on your turn, even when checking is free (rob's request).
- `act(h, seat, kind, to=None)`, with `kind` one of "fold", "check", "call", "raise" ("raise" also means an opening bet; `to` is the street total). A "call" with nothing owed is a check. A raise below `min_raise_to` is legal only when it puts the player all in. Anything else raises `IllegalAction` (a `ValueError`).
- When betting is closed and at most one player can still act, the remaining streets are dealt out automatically.
- Settlement: uncalled chips go back. Side pots are built by all-in level. Ties split, and the odd chip goes to the first winner clockwise from the button. Folded players' chips stay in the pot.
- No rake in the engine; rake, if any, is the table layer's business.

## bots.py and sim.py
- `bots.decide(h, seat, style, rng) -> (kind, to)`, where `style` names a parameter set ("nit", "tag", "station", "lag", "shark", "boss"). Bots may only read public information plus their own hole cards (`h.hole[seat]`).
- `sim.play_sng(hero, n_seats=6, start_stack=1500, seed=0, styles=None) -> int`: plays a whole sit-and-go (blinds rise every 10 hands: 10/20, 15/30, 25/50, 50/100, 75/150, 100/200, 150/300, 200/400, then doubling) with `hero` in seat 0 against bots, and returns the hero's finishing place (1 = winner). `hero` is a callable `(hand, seat, legal) -> (kind, to)`.
