"""The career layer (einkpoker.web.career) against a real Store with an injected clock: the daily bonus ramp, the
refill, XP with its daily cap, levels and titles, trophies, the profile's stats, and migration 4's backfill."""
import sqlite3
import threading
from datetime import datetime, timezone

import pytest

from einkpoker.store import MIGRATIONS, Store
from einkpoker.web import career, game

DAY = 86400


def ts(text: str) -> float:
    """'2026-12-21 23:59:59' as a UTC timestamp."""
    return datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp()


class Clock:
    def __init__(self, t):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def clock():
    return Clock(ts("2026-12-21 12:00:00"))


@pytest.fixture
def store(tmp_path, clock):
    s = Store(str(tmp_path / "c.sqlite3"), clock=clock)
    yield s
    s.close()


def ledger(store, a, reason):
    return [(r["delta"], r["ref"]) for r in reversed(store.ledger(a, limit=1000)) if r["reason"] == reason]


# --- daily bonus -------------------------------------------------------------------------------------------------
def test_bonus_ramps_500_to_2500_over_five_days_then_stays(store, clock):
    a = store.create_account("A")
    got = []
    for _ in range(6):
        offer = career.bonus_offer(store, a)
        got.append((offer["day"], offer["amount"], career.claim_bonus(store, a)))
        assert career.bonus_offer(store, a) is None  # claimed for today
        clock.t += DAY
    assert got == [(1, 500, 500), (2, 1000, 1000), (3, 1500, 1500), (4, 2000, 2000), (5, 2500, 2500),
                   (6, 2500, 2500)]
    assert store.bankroll(a) == 2500 + 10000
    assert store.net_won(a) == 0  # grants never count
    assert [ref for _, ref in ledger(store, a, "bonus")] == [f"bonus:2026-12-{d}" for d in range(21, 27)]


def test_bonus_resets_after_a_missed_day(store, clock):
    a = store.create_account("A")
    for _ in range(3):
        career.claim_bonus(store, a)
        clock.t += DAY
    clock.t += DAY  # skip a day
    assert career.bonus_offer(store, a) == {"amount": 500, "day": 1}
    assert career.claim_bonus(store, a) == 500
    clock.t += DAY
    assert career.claim_bonus(store, a) == 1000


def test_double_claims_grant_once(store):
    a = store.create_account("A")
    assert career.claim_bonus(store, a) == 500
    assert career.claim_bonus(store, a) == 0
    assert ledger(store, a, "bonus") == [(500, "bonus:2026-12-21")]
    # and the ledger itself refuses a second grant with the same day's ref, whatever the career row says
    store.update_career(a, bonus_day="")
    with pytest.raises(sqlite3.IntegrityError):
        store.add_chips(a, 500, "bonus", ref="bonus:2026-12-21")
    assert career.claim_bonus(store, a) == 0
    assert store.bankroll(a) == 3000


def test_two_tabs_at_once_grant_once(tmp_path, clock):
    path = str(tmp_path / "race.sqlite3")
    s = Store(path, clock=clock)
    a = s.create_account("A")
    results, barrier = [], threading.Barrier(8)

    def claim():
        st = Store(path, clock=clock)  # its own connection, like a second request
        barrier.wait()
        results.append(career.claim_bonus(st, a))
        st.close()
    threads = [threading.Thread(target=claim) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [0] * 7 + [500]
    assert s.bankroll(a) == 3000


def test_the_day_turns_at_utc_midnight(store, clock):
    a = store.create_account("A")
    clock.t = ts("2026-12-21 23:59:59")
    assert career.claim_bonus(store, a) == 500
    assert career.claim_bonus(store, a) == 0
    clock.t = ts("2026-12-22 00:00:00")  # one second later: a new day, and the streak goes on
    assert career.bonus_offer(store, a) == {"amount": 1000, "day": 2}
    assert career.claim_bonus(store, a) == 1000
    clock.t = ts("2026-12-23 23:59:59")  # the whole of the 23rd counts as the next day
    assert career.claim_bonus(store, a) == 1500
    clock.t = ts("2026-12-25 00:00:00")  # missed the 24th
    assert career.claim_bonus(store, a) == 500


def test_day_helpers():
    assert career.utc_day(ts("2026-12-31 23:59:59")) == "2026-12-31"
    assert career.utc_day(ts("2027-01-01 00:00:00")) == "2027-01-01"
    assert career.day_before("2027-01-01") == "2026-12-31"
    assert career.day_before("2028-03-01") == "2028-02-29"
    assert [career.bonus_amount(d) for d in range(1, 8)] == [500, 1000, 1500, 2000, 2500, 2500, 2500]


# --- refill --------------------------------------------------------------------------------------------------------
def spend_to(store, a, left):
    store.add_chips(a, left - store.bankroll(a), "sng_buyin", ref="x")


def test_refill_only_under_500_and_back_to_2500(store):
    a = store.create_account("A")
    spend_to(store, a, 500)
    assert career.refill_offer(store, a) == 0 and career.claim_refill(store, a) == 0
    spend_to(store, a, 499)
    assert career.refill_offer(store, a) == 2001
    assert career.claim_refill(store, a) == 2001
    assert store.bankroll(a) == 2500
    assert ledger(store, a, "refill") == [(2001, "refill:2026-12-21")]


def test_refill_once_per_utc_day(store, clock):
    a = store.create_account("A")
    spend_to(store, a, 0)
    assert career.claim_refill(store, a) == 2500
    spend_to(store, a, 0)
    assert career.refill_offer(store, a) == 0 and career.claim_refill(store, a) == 0
    clock.t = ts("2026-12-22 00:00:00")
    assert career.claim_refill(store, a) == 2500
    assert store.net_won(a) == -5000  # the losses count, the refills don't


def test_refill_counts_chips_at_a_cash_table(store):
    a = store.create_account("A")
    spend_to(store, a, 100)
    store.save_game(a, career.CASH_KIND, {"stacks": [450, 200, 200]})
    assert career.chips_total(store, a) == 550
    assert career.refill_offer(store, a) == 0  # 100 + 450 at the table is not broke
    store.save_game(a, career.CASH_KIND, {"stacks": [0, 600, 200]})  # busted at the table
    assert career.refill_offer(store, a) == 2400
    store.delete_game(a, career.CASH_KIND)
    assert career.refill_offer(store, a) == 2400


def test_refill_counts_a_running_sit_and_go_buyin(store):
    a = store.create_account("A")
    spend_to(store, a, 300)
    store.save_game(a, career.SNG_KIND, {"buyin": 250})
    assert career.refill_offer(store, a) == 0  # 300 + 250
    store.save_game(a, career.SNG_KIND, {"buyin": 100})
    assert career.refill_offer(store, a) == 2100
    assert career.claim_refill(store, a) == 2100
    assert career.chips_total(store, a) == 2500


def test_kinds_match_the_table_modules():
    from einkpoker.web import cash
    assert career.CASH_KIND == cash.KIND and career.SNG_KIND == game.KIND


# --- XP and levels -------------------------------------------------------------------------------------------------
def test_level_thresholds_and_titles():
    starts = [career.level_start(lv) for lv in range(1, 14)]
    assert starts == [0, 50, 150, 300, 500, 800, 1200, 1800, 2600, 3600, 5100, 6600, 8100]
    for lv, at in enumerate(starts, start=1):
        assert career.level(at) == lv and (lv == 1 or career.level(at - 1) == lv - 1)
    assert [career.title(lv) for lv in range(1, 14)] == [
        "Newcomer", "Newcomer", "Regular", "Regular", "Grinder", "Grinder", "Shark", "Shark", "Pro", "Pro",
        "Legend", "Legend", "Legend"]
    info = career.level_info(180)
    assert (info["line"], info["next_line"]) == ("Lv 3 Regular", "120 XP to Lv 4")
    assert career.level_info(0)["next_line"] == "50 XP to Lv 2"
    assert career.level_info(5100)["line"] == "Lv 11 Legend"


def test_xp_is_capped_at_300_per_utc_day(store, clock):
    a = store.create_account("A")
    assert career.add_xp(store, a, 250) == 250
    assert career.add_xp(store, a, 100) == 50
    assert career.add_xp(store, a, 1) == 0
    assert store.career(a)["xp"] == 300
    clock.t = ts("2026-12-22 00:00:00")
    assert career.add_xp(store, a, 30) == 30
    assert store.career(a)["xp"] == 330 and store.career(a)["xp_today"] == 30
    assert career.add_xp(store, a, 0) == 0


class FakeHand:
    """Enough of an engine.Hand for note_hand: start and end stacks and an award log."""

    def __init__(self, start, end, won=0):
        self.start_stacks, self.stacks, self._won = start, end, won


@pytest.fixture
def fake_view(monkeypatch):
    def view(h, seat):
        return {"log": [{"type": "award", "seats": [0, 1], "amounts": [h._won, 7]}] if h._won else []}
    monkeypatch.setattr(career.engine, "public_view", view)


def test_hands_earn_xp_unless_auto_folded_and_book_by_stake(store, fake_view):
    a = store.create_account("A")
    g = {"hand_no": 3, "autofolded": [3], "sb": 5, "bb": 10}
    career.note_hand(g, FakeHand([1000, 1000], [995, 1005]))  # hand 3: auto-folded
    g["hand_no"] = 4
    career.note_hand(g, FakeHand([995, 1005], [1200, 800], won=405))
    career.note_hand(g, FakeHand([1200, 800], [1190, 810]), auto=True)  # folded by leaving
    career.note_hand(g, FakeHand([0, 2000], [0, 2000]))  # not dealt in: not a hand of yours
    career.flush(store, a, g, cash=True)
    assert "pending" not in g
    assert store.career(a)["xp"] == 1
    r = store.cash_stakes(a)[0]
    assert (r["sb"], r["bb"], r["hands"], r["net"]) == (5, 10, 3, 190)
    assert (store.career(a)["big_pot"], store.career(a)["big_pot_bb"]) == (405, 10)
    career.flush(store, a, g, cash=True)  # nothing queued: nothing changes
    assert store.cash_stakes(a)[0]["hands"] == 3


def test_sit_and_go_hands_earn_xp_but_are_not_cash_hands(store, fake_view):
    a = store.create_account("A")
    g = {"hand_no": 1}
    career.note_hand(g, FakeHand([1500, 1500], [1400, 1600]))
    career.flush(store, a, g, cash=False)
    assert store.career(a)["xp"] == 1 and store.cash_stakes(a) == []


def test_sit_and_go_xp_once_per_game(store):
    a = store.create_account("A")
    career.record_sng(store, a, {"id": "g1", "n": 6, "buyin": 250, "place": 1, "prize": 975})
    career.record_sng(store, a, {"id": "g1", "n": 6, "buyin": 250, "place": 1, "prize": 975})  # replayed
    assert store.career(a)["xp"] == 30
    career.record_sng(store, a, {"id": "g2", "n": 3, "buyin": 100, "place": 3, "prize": 0})
    assert store.career(a)["xp"] == 40 and len(store.sng_results(a)) == 2


def test_best_session(store):
    a = store.create_account("A")
    career.record_session(store, a, {"hands": 0, "net": 0, "bb": 2})  # sat and left at once: no session
    assert store.career(a)["best_session_bb"] is None
    career.record_session(store, a, {"hands": 40, "net": -60, "bb": 2})
    career.record_session(store, a, {"hands": 90, "net": 1010, "bb": 10})
    career.record_session(store, a, {"hands": 90, "net": 100, "bb": 10})
    assert store.career(a)["best_session_bb"] == 101


# --- stats and trophies --------------------------------------------------------------------------------------------
def test_cash_stats_in_big_blinds_across_stakes():
    rows = [{"sb": 1, "bb": 2, "hands": 300, "net": 600}, {"sb": 5, "bb": 10, "hands": 200, "net": -400}]
    s = career.cash_stats(rows)
    assert s["hands"] == 500 and s["net_bb"] == 300 - 40
    assert s["bb100"] == pytest.approx(52.0)  # 260 bb over 500 hands
    assert [(x["stake"], x["hands"], x["bb100"]) for x in s["stakes"]] == [("1/2", 300, 100.0), ("5/10", 200, -20.0)]
    assert career.cash_stats([])["bb100"] is None


def test_sng_stats():
    rows = [{"place": 1, "prize": 975, "buyin": 250}, {"place": 2, "prize": 525, "buyin": 250},
            {"place": 4, "prize": 0, "buyin": 250}, {"place": 2, "prize": 0, "buyin": 250}]
    s = career.sng_stats(rows)
    assert (s["played"], s["wins"], s["itm"], s["roi"]) == (4, 1, 50.0, 50.0)  # 1,500 back for 1,000
    assert career.sng_stats([]) == {"played": 0, "wins": 0, "itm": None, "roi": None}


def test_signed():
    assert [career.signed(x) for x in (4.25, -0.04, 0, -12.5, 1234.5)] == ["+4.2", "0.0", "0.0", "-12.5", "+1,234.5"]


def test_trophies(store):
    c = store.career(1)
    assert career.trophies(c, {"hands": 99}, []) == []
    rows = [{"place": 1, "seats": 6, "buyin": 250}, {"place": 1, "seats": 6, "buyin": 100},
            {"place": 1, "seats": 6, "buyin": 250}, {"place": 1, "seats": 2, "buyin": 1000},
            {"place": 2, "seats": 3, "buyin": 500}, {"place": 1, "seats": None, "buyin": 100}]
    c.update(best_session_bb=123.4, big_pot=12345, big_pot_bb=20)
    assert career.trophies(c, {"hands": 1000}, rows) == [
        "Heads-up wins: 1,000 ×1", "6-seat wins: 100 ×1, 250 ×2", "First 100 cash hands", "First 1,000 cash hands",
        "Session of +100 bb (best +123 bb)", "Biggest pot won: 12,345 at 10/20"]
    c.update(best_session_bb=99.9)
    assert not any("Session" in t for t in career.trophies(c, {"hands": 0}, []))


def test_profile_of_a_new_player(store):
    a = store.create_account("A")
    p = career.profile(store, a)
    assert p["lv"]["line"] == "Lv 1 Newcomer" and p["cash"]["hands"] == 0 and p["sng"]["played"] == 0
    assert p["trophies"] == [] and p["net_won"] == 0


# --- migration 4 ---------------------------------------------------------------------------------------------------
def test_migration_4_backfills_from_the_ledger_and_saved_games(tmp_path):
    path = str(tmp_path / "m3.sqlite3")
    c = sqlite3.connect(path, isolation_level=None)
    for m in MIGRATIONS[:3]:
        for stmt in m:
            c.execute(stmt)
    c.execute("PRAGMA user_version=3")
    c.execute("INSERT INTO accounts(id, name, created_at) VALUES (1, 'A', 0), (2, 'B', 0)")
    rows = [("start", 2500, None), ("sng_buyin", -100, "hu"), ("sng_prize", 200, "hu"),  # heads-up win
            ("sng_buyin", -250, "six1"), ("sng_prize", 975, "six1"),  # 6-seat win
            ("sng_buyin", -250, "six2"), ("sng_prize", 525, "six2"),  # 6-seat 2nd
            ("sng_buyin", -500, "three"),  # lost
            ("sng_buyin", -100, "last"), ("sng_prize", 300, "last"),  # the saved sng_done says 3 seats, 1st
            ("sng_buyin", -100, "running"),  # still being played: not a result
            ("cash_buyin", -400, "t1"), ("cash_out", 650, "t1")]
    for i, (reason, delta, ref) in enumerate(rows):
        c.execute("INSERT INTO ledger(account_id, delta, reason, ref, created_at) VALUES (1, ?, ?, ?, ?)",
                  (delta, reason, ref, i))
    for kind, data in [("sng", '{"id": "running", "buyin": 100}'),
                       ("sng_done", '{"id": "last", "n": 3, "place": 1, "prize": 300, "buyin": 100}'),
                       ("cash_stats", '{"sessions": 1, "hands": 120, "net": 250, "max_bb": 4, '
                                      '"last": {"bb": 4, "net": 250, "hands": 120}}'),
                       ("cash", '{"sb": 5, "bb": 10, "hands": 30, "net": -40, "stacks": [960, 1000]}')]:
        c.execute("INSERT INTO saved_games(account_id, kind, data, updated_at) VALUES (1, ?, ?, 0)", (kind, data))
    c.execute("INSERT INTO saved_games(account_id, kind, data, updated_at) VALUES (2, 'cash_stats', ?, 0)",
              ('{"sessions": 3, "hands": 500, "net": 900, "max_bb": 10, "last": {"bb": 10, "net": 30}}',))
    c.close()

    s = Store(path)
    assert s.schema_version == len(MIGRATIONS)
    res = {r["game"]: (r["seats"], r["place"], r["prize"]) for r in s.sng_results(1)}
    assert res == {"hu": (2, 1, 200), "six1": (6, 1, 975), "six2": (6, 2, 525), "three": (None, None, 0),
                   "last": (3, 1, 300)}
    assert s.career(1)["xp"] == 5 * 10 + 3 * 20
    assert {r["bb"]: (r["hands"], r["net"]) for r in s.cash_stakes(1)} == {4: (120, 250), 10: (30, -40)}
    assert s.career(1)["best_session_bb"] == 62.5
    st = career.sng_stats(s.sng_results(1))
    assert (st["played"], st["wins"], st["itm"]) == (5, 3, 80.0)
    # B played three sessions at more than one stake: which hands were at which stake isn't known, so none are
    # booked, but the last session still counts as a best session
    assert s.cash_stakes(2) == [] and s.career(2)["best_session_bb"] == 3.0
    s.close()
