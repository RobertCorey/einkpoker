"""M1 acceptance (slow, runs in CI): the bot field punishes the lazy strategies that broke rob's last game.

rob beat the old story mode in 35 minutes by shoving every hand. Here, shove-any-two and fold-everything must both
lose chips over many 6-max sit-and-gos (payouts 65% / 35% of six buy-ins), and a decent simple strategy must beat
random clicking.
"""
import random
import statistics

import pytest

sim = pytest.importorskip("einkpoker.poker.sim")

PAYOUT = {1: 3.9, 2: 2.1}  # in buy-ins: 65% and 35% of a 6-player prize pool
N = 400


def roi(hero, n=N):
    places = [sim.play_sng(hero, n_seats=6, seed=s) for s in range(n)]
    return statistics.mean(PAYOUT.get(p, 0.0) for p in places) - 1.0


def shove_any_two(h, seat, lg):
    if lg.max_raise_to is not None:
        return ("raise", lg.max_raise_to)
    return ("call", None)


def fold_everything(h, seat, lg):
    return ("check", None) if lg.can_check else ("fold", None)


def random_clicker_factory(seed):
    rng = random.Random(seed)

    def hero(h, seat, lg):
        opts = [("fold", None), ("call", None)]
        if lg.min_raise_to is not None:
            opts.append(("raise", rng.randint(lg.min_raise_to, lg.max_raise_to)))
        return rng.choice(opts)
    return hero


@pytest.mark.slow
def test_shove_any_two_loses():
    assert roi(shove_any_two) < -0.05


@pytest.mark.slow
def test_folding_everything_loses():
    assert roi(fold_everything) < -0.5


@pytest.mark.slow
def test_random_clicking_loses():
    assert roi(random_clicker_factory(1)) < -0.2


def test_sng_terminates_and_places_are_valid():
    for s in range(5):
        p = sim.play_sng(shove_any_two, n_seats=6, seed=s)
        assert 1 <= p <= 6
