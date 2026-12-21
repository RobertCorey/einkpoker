import sqlite3
import threading

import pytest

from einkpoker.store import MIGRATIONS, STARTING_CHIPS, InsufficientChips, Store


@pytest.fixture
def store(tmp_path):
    s = Store(str(tmp_path / "t.sqlite3"))
    yield s
    s.close()


def test_wal_and_migrations(tmp_path, store):
    assert store.conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert store.schema_version == len(MIGRATIONS)
    again = Store(store.path)  # reopening runs no migration twice
    assert again.schema_version == len(MIGRATIONS)


def test_new_account_gets_starting_chips_through_the_ledger(store):
    a = store.create_account("Gray Heron 41")
    assert store.account(a).name == "Gray Heron 41"
    assert store.bankroll(a) == STARTING_CHIPS == 2500
    rows = store.ledger(a)
    assert [(r["delta"], r["reason"]) for r in rows] == [(2500, "start")]
    assert store.net_won(a) == 0


def test_bankroll_is_the_sum_of_the_ledger(store):
    a = store.create_account("A")
    assert store.add_chips(a, -100, "sng_buyin", ref="sng:1") == 2400
    assert store.add_chips(a, 300, "sng_prize", ref="sng:1") == 2700
    assert store.add_chips(a, 500, "bonus") == 3200
    assert store.bankroll(a) == sum(r["delta"] for r in store.ledger(a))
    assert store.net_won(a) == 200  # grants don't count


def test_ledger_refuses_overdrafts_unknown_reasons_and_negative_grants(store):
    a = store.create_account("A")
    with pytest.raises(InsufficientChips):
        store.add_chips(a, -2501, "cash_buyin")
    for bad in [(-5, "bonus"), (5, "gift"), (5, "transfer"), (0, "sng_prize"), (1.5, "sng_prize")]:
        with pytest.raises(ValueError):
            store.add_chips(a, *bad)
    assert store.bankroll(a) == 2500


def test_accounts_are_independent(store):
    a, b = store.create_account("A"), store.create_account("B")
    store.add_chips(a, -1000, "sng_buyin")
    assert store.bankroll(b) == 2500


def test_save_and_load_game(store):
    a = store.create_account("A")
    assert store.load_game(a, "sng") is None
    store.save_game(a, "sng", {"seq": 1, "stacks": [1500, 1500]})
    store.save_game(a, "sng", {"seq": 2, "stacks": [1400, 1600]})
    assert store.load_game(a, "sng") == {"seq": 2, "stacks": [1400, 1600]}
    assert store.load_game(a, "cash") is None
    store.delete_game(a, "sng")
    assert store.load_game(a, "sng") is None


def test_transaction_rolls_back_everything(store):
    a = store.create_account("A")
    with pytest.raises(RuntimeError):
        with store.transaction():
            store.add_chips(a, -500, "sng_buyin")
            store.save_game(a, "sng", {"seq": 1})
            raise RuntimeError("crash mid-request")
    assert store.bankroll(a) == 2500 and store.load_game(a, "sng") is None


def test_transactions_serialise_across_threads(store):
    a = store.create_account("A")
    errors = []

    def debit():
        try:
            for _ in range(25):
                try:
                    store.add_chips(a, -10, "cash_buyin")
                except InsufficientChips:
                    pass
        except Exception as e:  # noqa: BLE001
            errors.append(e)
    ts = [threading.Thread(target=debit) for _ in range(4)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert not errors
    assert store.bankroll(a) == 2500 - 4 * 25 * 10


def test_tokens_are_looked_up_by_hash_and_many_devices_fit(store):
    a = store.create_account("A")
    store.add_token(a, b"\x01" * 32)
    store.add_token(a, b"\x02" * 32, label="phone")
    assert store.token_account(b"\x02" * 32)[0] == a
    assert store.token_account(b"\x03" * 32) is None
    assert len(store.devices(a)) == 2
    with pytest.raises(sqlite3.IntegrityError):
        store.add_token(a, b"\x01" * 32)
    store.revoke_token(b"\x01" * 32)
    assert store.token_account(b"\x01" * 32) is None


def test_signups_window(tmp_path):
    t = [1000.0]
    s = Store(str(tmp_path / "c.sqlite3"), clock=lambda: t[0])
    s.record_signup(b"ip1")
    s.record_signup(b"ip1")
    s.record_signup(b"ip2")
    assert s.signups_since(b"ip1", 0) == 2
    t[0] += 90000  # old rows are pruned after a day
    s.record_signup(b"ip2")
    assert s.signups_since(b"ip1", 0) == 0 and s.signups_since(b"ip2", 0) == 1


def test_events(store):
    store.log_event("load", {"w": 618, "h": 716}, path="/")
    store.log_event("tap", {"x": 1, "y": 2}, account_id=None, path="/")
    assert [e["kind"] for e in store.events()] == ["tap", "load"]
    assert store.events("load")[0]["data"] == {"w": 618, "h": 716}
