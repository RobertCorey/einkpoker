"""Bots, ranges, equity and the SNG simulator (fast tests; the ROI simulations are in tests/acceptance)."""
import json
import random
import time

import pytest

from einkpoker.poker import bots, sim
from einkpoker.poker.cards import parse_many
from einkpoker.poker.engine import Hand, act, new_hand
from einkpoker.poker.equity import Range, equity
from einkpoker.poker.ranges import COMBOS, N_COMBOS, pct

STYLES = ("nit", "tag", "station", "lag", "shark", "boss")


def deck_with(holes, board="", seed=0):
    """A deck that deals `holes` (in dealing order: first seat after the button first) then `board`."""
    hole_cards = [parse_many(x) for x in holes]
    first = [h[0] for h in hole_cards] + [h[1] for h in hole_cards] + parse_many(board)
    rest = [c for c in range(52) if c not in first]
    random.Random(seed).shuffle(rest)
    return first + rest


def random_hands(n, seed=0):
    """Yield (hand, styles) for n random hands played to the end by random styles, pausing at each decision."""
    rng = random.Random(seed)
    for _ in range(n):
        seats = rng.randint(2, 6)
        stacks = [rng.choice([0, 1, 300, 800, 1500, 4000]) if rng.random() < 0.2 else rng.randint(40, 3000)
                  for _ in range(seats)]
        if sum(1 for x in stacks if x) < 2:
            stacks[0] = stacks[1] = 1500
        deck = list(range(52))
        rng.shuffle(deck)
        sb, bb = rng.choice(sim.BLIND_LEVELS[:6])
        h = new_hand(stacks, rng.randrange(seats), sb, bb, deck)
        styles = {s: rng.choice(STYLES) for s in range(seats)}
        yield h, styles, rng


def test_styles_and_names():
    assert set(STYLES) <= set(bots.STYLES)
    keys = set(bots.STYLES["tag"])
    assert all(set(p) == keys for p in bots.STYLES.values())
    assert len(bots.BOT_NAMES) >= 6 and len(set(bots.BOT_NAMES)) == len(bots.BOT_NAMES)
    assert all(name and "Bot" not in name for name in bots.BOT_NAMES)  # plain names (rob)


def test_percentile_table():
    assert len(COMBOS) == N_COMBOS == len(set(COMBOS))
    aa = pct(*parse_many("Ah As"))
    assert aa == pytest.approx(6 / 1326)
    assert pct(*parse_many("As Ah")) == aa
    assert pct(*parse_many("7d 2c")) == 1.0
    assert pct(*parse_many("Ah Kh")) < pct(*parse_many("Ah Kd")) < pct(*parse_many("9h 4d"))
    assert pct(*parse_many("Kc Kd")) < pct(*parse_many("Qc Jc")) < pct(*parse_many("8c 3d"))
    # prefix of COMBOS is the top range
    top = COMBOS[: int(0.1 * N_COMBOS)]
    assert all(pct(a, b) <= 0.11 for a, b in top)


def test_equity_sanity():
    rng = random.Random(3)
    assert equity(parse_many("Ah As"), [], [Range()], rng, 3000) == pytest.approx(0.85, abs=0.03)
    assert equity(parse_many("7c 2d"), [], [Range()], rng, 3000) == pytest.approx(0.35, abs=0.04)
    # a made flush on the river is nearly always good
    assert equity(parse_many("Ah 2h"), parse_many("Kh 9h 4h Tc 3d"), [Range()], rng, 500) > 0.9
    # four opponents cut aces down a lot
    assert equity(parse_many("Ah As"), [], [Range()] * 4, rng, 2000) == pytest.approx(0.56, abs=0.05)
    # narrowing: a top-5% range is tougher than a random one
    ak = parse_many("Ad Kc")
    assert equity(ak, [], [Range(0.05)], rng, 2000) < equity(ak, [], [Range(1.0)], rng, 2000) - 0.1


def test_decisions_are_always_legal():
    """Bots play thousands of random hands to the end; act() raises on anything illegal."""
    decisions = 0
    for h, styles, rng in random_hands(400, seed=1):
        memory = {}
        while not h.finished:
            decisions += len(sim.bot_turns(h, styles, rng, memory))
        bots.observe(memory, h)
        assert sum(h.stacks) == sum(h.start_stacks)
    assert decisions > 400


def blind(h, seat):
    """A copy of h with everything a bot must not see removed: other seats' hole cards, the deck, deal events."""
    d = h.to_dict()
    d["hole"] = [c if s == seat else None for s, c in enumerate(d["hole"])]
    d["deck"] = []
    d["log"] = [e for e in d["log"] if e["type"] != "deal"]
    return Hand.from_dict(d)


def test_bots_never_read_hidden_cards():
    """Same decision with other players' cards, the deck and the deal log stripped out."""
    checked = 0
    for h, styles, rng in random_hands(250, seed=2):
        memory = {}
        while not h.finished:
            s = h.to_act
            k = rng.randrange(1 << 30)
            seen = bots.decide(blind(h, s), s, styles[s], random.Random(k), memory)
            real = bots.decide(h, s, styles[s], random.Random(k), memory)
            assert seen == real
            act(h, s, *real)
            checked += 1
    assert checked > 500


def test_decision_time_budget():
    """The worst case is a multiway postflop pot: keep every decision well under 50 ms."""
    h = new_hand([1500] * 6, 0, 10, 20, list(range(52)))
    for _ in range(5):  # everyone limps, big blind checks
        act(h, h.to_act, "call")
    act(h, h.to_act, "check")
    assert h.street == "flop"
    worst = 0.0
    for style in STYLES:
        for k in range(5):
            t = time.perf_counter()
            bots.decide(h, h.to_act, style, random.Random(k), {})
            worst = max(worst, time.perf_counter() - t)
    assert worst < 0.05, f"slowest decision {worst * 1000:.1f} ms"


def test_bot_turns_stops_for_the_human():
    h = new_hand([1500] * 6, 0, 10, 20, list(range(52)))
    taken = sim.bot_turns(h, {s: "tag" for s in range(1, 6)}, random.Random(0))
    assert h.finished or h.to_act == 0
    assert all(s != 0 for s, _, _ in taken)
    assert h.seq == len(taken)


def test_blind_schedule():
    assert sim.HANDS_PER_LEVEL == 10
    assert sim.BLIND_LEVELS[0] == (10, 20) and sim.BLIND_LEVELS[-1] == (200, 400)
    assert [sim.blinds(i) for i in (0, 9, 10, 79)] == [(10, 20), (10, 20), (15, 30), (200, 400)]
    assert sim.blinds(80) == (400, 800) and sim.blinds(95) == (800, 1600)


def test_play_sng_is_deterministic_and_validates_styles():
    def caller(h, seat, lg):
        return ("call", None)
    a = [sim.play_sng(caller, seed=s) for s in range(5)]
    assert a == [sim.play_sng(caller, seed=s) for s in range(5)]
    assert all(1 <= p <= 6 for p in a)
    assert 1 <= sim.play_sng(caller, n_seats=3, styles=["nit", "boss"], seed=1) <= 3
    with pytest.raises(ValueError):
        sim.play_sng(caller, n_seats=3, styles=["nit"])


def test_memory_is_json_and_counts_public_actions():
    memory = bots.new_memory()
    h = new_hand([1500] * 3, 0, 10, 20, list(range(52)))
    act(h, 0, "raise", 1500)  # seat 0 shoves
    act(h, 1, "fold")
    act(h, 2, "fold")
    bots.observe(memory, h)
    assert json.loads(json.dumps(memory)) == memory
    assert memory["0"]["shoves"] == 1 and memory["0"]["pfr"] == 1
    assert memory["1"]["pre_faced"] == 1 and memory["1"]["pre_folds"] == 1


def shove_spot(boss_hole):
    """Seat 0 (under the gun, 6-max, 10/20) moves in for 1500; return the hand with seat 1 (the boss) to act."""
    # button 3: seat 4 posts the small blind, seat 5 the big blind, seat 0 acts first; dealing starts at seat 4
    by_seat = {0: "2c 3d", 1: boss_hole, 2: "4c 5d", 3: "6h 8d", 4: "9d Ts", 5: "Jd 2s"}
    h = new_hand([1500] * 6, 3, 10, 20, deck_with([by_seat[s] for s in (4, 5, 0, 1, 2, 3)]))
    act(h, 0, "raise", 1500)
    assert h.to_act == 1
    return h


def maniac_memory(hands=30):
    m = bots.new_memory()
    m["0"] = {"hands": hands, "pfr": hands, "shoves": hands, "faced": 0, "folds": 0, "post_acts": 0,
              "post_aggr": 0, "pre_faced": 0, "pre_folds": 0}
    return m


def test_boss_calls_a_known_shover_wide():
    """Pocket eights fold to a deep under-the-gun shove from an unknown, but call someone who shoves every hand."""
    def calls(hole, style, memory):
        h = shove_spot(hole)
        return sum(bots.decide(h, 1, style, random.Random(k), memory)[0] == "call" for k in range(10))
    assert calls("8h 8c", "boss", {}) <= 2
    assert calls("8h 8c", "boss", maniac_memory()) >= 8
    assert calls("Kh Kc", "nit", {}) == 10  # premium hands call anyway
    assert calls("7h 2d", "boss", maniac_memory()) == 0


def test_boss_bluffs_more_into_players_who_fold():
    """Heads-up on a dry flop with air: the boss bets more often at a player who folds to bets."""
    # heads-up: seat 0 is the button and small blind; postflop the big blind (seat 1) acts first
    h0 = new_hand([1500, 1500], 0, 10, 20, deck_with(["Kh Qs", "7c 2d"], "As 8h 3c"))  # seat 1 is dealt first
    act(h0, 0, "call")
    act(h0, 1, "check")
    assert h0.street == "flop" and h0.to_act == 1
    act(h0, 1, "check")
    assert h0.to_act == 0  # the boss (seat 0) with 7c 2d is checked to
    folder = {"1": {"hands": 40, "pfr": 2, "shoves": 0, "faced": 40, "folds": 38, "post_acts": 40,
                    "post_aggr": 1, "pre_faced": 10, "pre_folds": 9}}
    caller = {"1": dict(folder["1"], folds=2)}

    def bets(memory):
        return sum(bots.decide(h0, 0, "boss", random.Random(k), memory)[0] == "raise" for k in range(200))
    assert bets(folder) > bets(caller) + 20


def test_every_style_can_play_heads_up_and_short():
    for style in STYLES:
        h = new_hand([60, 3000], 1, 10, 20, list(range(52)))
        while not h.finished:
            s = h.to_act
            act(h, s, *bots.decide(h, s, style, random.Random(s), {}))
        assert sum(h.stacks) == 3060


def test_decide_refuses_the_wrong_seat():
    h = new_hand([1500] * 3, 0, 10, 20, list(range(52)))
    with pytest.raises(ValueError):
        bots.decide(h, (h.to_act + 1) % 3, "tag", random.Random(0))
