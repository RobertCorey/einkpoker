# Engine API (contract for `src/einkpoker/poker/`)

Pinned by `tests/acceptance/test_engine.py` and `test_bots_sim.py`. The package is pure Python: no web, database,
clock or global random state. Randomness comes in as a `random.Random` or an explicit deck.

## cards.py
- A card is an int 0..51. `rank = c >> 2` (0 = deuce ... 12 = ace), `suit = c & 3` in the order `"cdhs"`.
- `parse("Ah") -> int`, `fmt(int) -> "Ah"`, `parse_many("Ah Kd") -> list[int]`. Text is always letters (rob's choice), never suit symbols.

## evaluate.py
- `rank7(cards) -> tuple`: works for 5, 6 or 7 cards, returns a comparable tuple (bigger is better) of the best five.
- `category(rank) -> str`: one of "high card", "pair", "two pair", "trips", "straight", "flush", "full house", "quads", "straight flush".
- `describe(rank) -> str`: English, e.g. "pair of nines, king kicker" (for hand history). Flushes list all five ranks, e.g. "flush, A-J-9-6-3", so two flushes can be told apart.

## engine.py
- `new_hand(stacks, button, sb, bb, deck) -> Hand`. A `stacks[i] == 0` seat is empty or busted and is skipped. Blinds go to the next live seats after the button (heads-up: the button posts the small blind). A stack smaller than its blind posts what it has, all in.
- Dealing: one card at a time starting with the first live seat after the button, round robin twice; then flop (3), turn, river from the top of `deck`. No burn cards.
- Effective button: heads-up, the small blind counts as the button even when the real button is on a busted seat. So heads-up the big blind gets the first card and acts first after the flop. Postflop action, showdown order and odd chips all go clockwise from the effective button.
- `Hand` fields: `to_act: int | None`, `finished: bool`, `stacks: list[int]` (chips behind; final once finished), `hole: list[list[int] | None]`, `board: list[int]`, `button`, `street` ("preflop", "flop", "turn", "river", "showdown"), `log` (list of events for hand history), `pots()` / `pot_total()`.
- `legal(h) -> Legal(can_fold, can_check, call_amount, min_raise_to, max_raise_to)`. `call_amount` is capped at the stack. `min_raise_to` / `max_raise_to` are street totals, both `None` when raising isn't allowed (nobody left to raise, or a short all-in didn't reopen the betting). Folding is always legal on your turn, even when checking is free (rob's request).
- `act(h, seat, kind, to=None)`, with `kind` one of "fold", "check", "call", "raise" ("raise" also means an opening bet; `to` is the street total). A "call" with nothing owed is a check. A raise below `min_raise_to` is legal only when it puts the player all in. Anything else raises `IllegalAction` (a `ValueError`).
- Minimum raise: the least raise is to `cur` plus the last full raise (the big blind at the start of each street). If a street opens with an all-in for less than the big blind, the least raise is still to that amount plus a big blind (BB 20, all-in bet of 15: raise to at least 35). A short all-in raise doesn't reopen the betting for players who already acted, including someone who checked before a short all-in bet: they can call or fold only, unless several short all-ins add up to a full raise.
- When betting is closed and at most one player can still act, the remaining streets are dealt out automatically.
- Settlement: uncalled chips go back. Side pots are built by all-in level. Ties split, and the odd chip goes to the first winner clockwise from the button. Folded players' chips stay in the pot.
- No rake in the engine; rake, if any, is the table layer's business.
- `swap_hole(h, seat)`: a house rule for the story modes. On its turn before the flop, `seat` gets the last two cards of the deck instead of its own (a second swap takes the two before them). The deck doesn't change, so its hash still checks. Adds one to `seq`.
- `pots()` returns `[{"amount": int, "eligible": [seat, ...]}, ...]`: main pot first, then side pots by all-in level, including bets on the current street. `eligible` is the seats still in that can win it, in seat order. Once the hand is finished it gives the pots as they were awarded. `pot_total()` is the sum of every seat's chips in the pot.
- `h.to_dict()` is JSON-ready and carries `"v": 1`. `Hand.from_dict(d)` restores it exactly; an older save (no `"v"`, or missing fields) gets defaults for what's missing. It raises `ValueError` for a dict that isn't a saved hand or comes from a newer version.

### What a seat may see: `public_view(h, seat) -> dict`
Bots and the web layer read only this, never the `Hand` itself. JSON-ready. `seat=None` is a spectator.
- No deck. `hole[s]` is a list of card ints for `seat` itself and for seats that showed at showdown, otherwise `None`. `board` is card ints.
- Public state copied from the hand: `v, seat, n, button, sb, bb, sb_seat, bb_seat, street, to_act, finished, seq, start_stacks, stacks, in_hand, folded, bet, committed, acted, acted_at, cur, min_inc, won`, plus `pots` (as `pots()`), `pot_total`, and `legal` (the `Legal` fields as a dict when it is `seat`'s turn, else `None`).
- `log`: `h.log` with every other seat's `"deal"` event changed to `"cards": None`, unless that seat showed.

### Log events (`h.log`)
Plain dicts in order; cards as text. `h.log` itself holds every seat's hole cards in its `"deal"` events, so show players `public_view()`'s log.

| type | fields |
| --- | --- |
| `start` | `button, sb, bb, stacks` (at the start), `sb_seat, bb_seat` |
| `blind` | `seat, blind` (`"sb"` or `"bb"`), `amount` (posted, may be short), `all_in` |
| `deal` | `seat, cards` (e.g. `["Ah", "Kd"]`); one per live seat, in dealing order |
| `action` | `seat, street, action` (`fold, check, call, bet, raise`), `amount` (chips put in by this action), `to` (street total after it; call, bet and raise only), `all_in` |
| `swap` | `seat, old, cards`: `swap_hole`; both are `None` for other seats in `public_view` |
| `uncalled` | `seat, amount`: chips nobody matched, returned |
| `board` | `street` (`flop, turn, river`), `cards` (the new ones), `board` (all so far) |
| `show` | `seat, cards, category, hand` (`describe()`, e.g. `"pair of nines, king kicker"`); clockwise from the effective button, at showdown only |
| `award` | `pot` (index into `pots()`), `amount, seats` (winners, clockwise from the effective button), `amounts` (per winner), `hand` (`None` when uncontested) |
| `end` | `stacks` (final) |

## bots.py and sim.py
- `bots.decide(h, seat, style, rng) -> (kind, to)`, where `style` names a parameter set ("nit", "tag", "station", "lag", "shark", "boss"). Bots may only read public information plus their own hole cards (`h.hole[seat]`); `public_view(h, seat)` is exactly that.
- `sim.play_sng(hero, n_seats=6, start_stack=1500, seed=0, styles=None) -> int`: plays a whole sit-and-go (blinds rise every 10 hands: 10/20, 15/30, 25/50, 50/100, 75/150, 100/200, 150/300, 200/400, then doubling) with `hero` in seat 0 against bots, and returns the hero's finishing place (1 = winner). `hero` is a callable `(hand, seat, legal) -> (kind, to)`.

## Bot memory (added with bots.py)
- `bots.decide(h, seat, style, rng, memory=None)`: `memory` is an optional JSON-ready dict per table (or per sit-and-go). Without it, bots don't adapt.
- `bots.observe(memory, h)`: call once per finished hand. It reads only public action events from `h.log` (never hole cards), and tallies per-seat tendencies: preflop folds, shoves, fold-to-bet.
- Each style has a `read` weight (0..1) for how much it trusts the memory; the boss trusts it fully.
- `sim.bot_turns(h, seats_to_styles, rng, memory=None, mode="sng")` passes the memory and the mode through to every bot decision.

## Game mode (sit-and-go or cash)
- `bots.decide(h, seat, style, rng, memory=None, mode="sng")`: `mode` is `"sng"` (the default) or `"cash"`; anything else raises `ValueError`.
- `"sng"`: bots add a rough ICM premium (the style's `allin`, scaled up on the bubble) to the equity they want before calling off or shoving their stack, because busting costs more than the chips.
- `"cash"`: no ICM premium; chips are worth their face value. The cash tables (`web/cash.py`) pass `mode="cash"` to `sim.bot_turns`; the sit-and-go and `sim.play_sng` use the default.
- Persist the memory with the table's saved state, and migrate it with setdefault like any saved shape.
