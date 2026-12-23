"""SQLite storage: accounts, device tokens, the chip ledger, saved games and analytics events.

One file, `$EINKPOKER_DATA/einkpoker.sqlite3`, in WAL mode. Migrations are numbered lists of SQL statements
tracked by `PRAGMA user_version` and run when a `Store` opens the file. Append new ones; never edit old ones. A
migration that must copy data out of JSON (saved games) also has a Python backfill in `BACKFILLS`, run right after
its statements in the same transaction.

Chips: the bankroll is never stored. It is `SUM(delta)` over the account's ledger rows, and every movement is one row
with a reason from `REASONS`. There is deliberately no way to move chips between accounts (docs/design.md, "Honest
chips"): each row touches one account only.

Concurrency: each thread gets its own connection. Writes that must happen together (debit a buy-in and save the new
game, say) go inside `with store.transaction():`, which takes SQLite's write lock up front (BEGIN IMMEDIATE), so two
requests racing on the same game run one after the other. Transactions nest; only the outermost one commits.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass
from itertools import count

DB_NAME = "einkpoker.sqlite3"
STARTING_CHIPS = 2500

# Every chip movement has one of these reasons. Grants create chips from nothing and don't count towards net won.
GRANT_REASONS = frozenset({"start", "bonus", "refill"})
GAME_REASONS = frozenset({"sng_buyin", "sng_prize", "cash_buyin", "cash_out"})
REASONS = GRANT_REASONS | GAME_REASONS

def _backfill_career(c: sqlite3.Connection):
    """Migration 4: career rows from what M1 kept. Sit-and-go results come from the ledger (a buy-in row and maybe a
    prize row per game id; the last finished game's saved copy gives its exact seats and place, otherwise seats and
    place are read off the prize: 2x the buy-in is a heads-up win, 3x a 3-seat win, 3.9x a 6-seat win, 2.1x 6-seat
    second). Cash hands by stake only where the stake is certain: the table you're seated at, and finished sessions
    when there was only one (or all were at 1/2, the lowest stake). XP: 10 per finished sit-and-go, 20 more per win
    (old hands earn none: auto-folded ones can't be told apart). Everything else starts from zero."""
    for (aid,) in c.execute("SELECT id FROM accounts").fetchall():
        games = {k: json.loads(d) for k, d in c.execute(
            "SELECT kind, data FROM saved_games WHERE account_id=?", (aid,))}
        running = (games.get("sng") or {}).get("id")
        done = games.get("sng_done") or {}
        buyins, prizes, at = {}, {}, {}
        for reason, delta, ref, t in c.execute("SELECT reason, delta, ref, created_at FROM ledger WHERE account_id=? "
                                               "AND reason IN ('sng_buyin','sng_prize') AND ref IS NOT NULL "
                                               "ORDER BY id", (aid,)):
            (buyins if reason == "sng_buyin" else prizes)[ref] = (buyins if reason == "sng_buyin" else prizes).get(
                ref, 0) + abs(delta)
            at[ref] = t
        xp = 0
        for ref, buyin in buyins.items():
            if ref == running:
                continue
            prize = prizes.get(ref, 0)
            if done.get("id") == ref:
                seats, place = done.get("n"), done.get("place")
            else:
                second = 6 * buyin * 35 // 100  # web/game.py prizes(): the winner takes the rest of the pool
                read = {2 * buyin: (2, 1), 3 * buyin: (3, 1), 6 * buyin - second: (6, 1), second: (6, 2)}
                seats, place = read.get(prize, (None, None))
            c.execute("INSERT OR IGNORE INTO sng_results(account_id, game, seats, buyin, place, prize, at) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?)", (aid, ref, seats, buyin, place, prize, at[ref]))
            xp += 10 + (20 if place == 1 else 0)
        cash = games.get("cash")
        if cash and cash.get("hands"):
            c.execute("INSERT INTO cash_stakes(account_id, sb, bb, hands, net) VALUES (?, ?, ?, ?, ?) "
                      "ON CONFLICT(account_id, bb) DO UPDATE SET hands=hands+excluded.hands, net=net+excluded.net",
                      (aid, cash["sb"], cash["bb"], cash["hands"], cash["net"]))
        st = games.get("cash_stats") or {}
        last = st.get("last") or {}
        best = None
        if last.get("bb"):
            best = last.get("net", 0) / last["bb"]
            if st.get("hands") and (st.get("sessions") == 1 or st.get("max_bb") == 2):
                c.execute("INSERT INTO cash_stakes(account_id, sb, bb, hands, net) VALUES (?, ?, ?, ?, ?) "
                          "ON CONFLICT(account_id, bb) DO UPDATE SET hands=hands+excluded.hands, net=net+excluded.net",
                          (aid, last["bb"] // 2, last["bb"], st["hands"], st.get("net", 0)))
        if xp or best is not None:
            c.execute("INSERT INTO career(account_id, xp, best_session_bb) VALUES (?, ?, ?)", (aid, xp, best))


MIGRATIONS: list[list[str]] = [
    # 1: the M1 schema.
    [
        """CREATE TABLE accounts (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            created_at INTEGER NOT NULL)""",
        """CREATE TABLE device_tokens (
            id INTEGER PRIMARY KEY,
            account_id INTEGER NOT NULL REFERENCES accounts(id),
            token_hash BLOB NOT NULL UNIQUE,
            label TEXT,
            created_at INTEGER NOT NULL,
            last_seen_at INTEGER NOT NULL)""",
        "CREATE INDEX device_tokens_account ON device_tokens(account_id)",
        """CREATE TABLE ledger (
            id INTEGER PRIMARY KEY,
            account_id INTEGER NOT NULL REFERENCES accounts(id),
            delta INTEGER NOT NULL,
            reason TEXT NOT NULL,
            ref TEXT,
            created_at INTEGER NOT NULL)""",
        "CREATE INDEX ledger_account ON ledger(account_id)",
        """CREATE TABLE saved_games (
            account_id INTEGER NOT NULL REFERENCES accounts(id),
            kind TEXT NOT NULL,
            data TEXT NOT NULL,
            updated_at INTEGER NOT NULL,
            PRIMARY KEY (account_id, kind))""",
        """CREATE TABLE events (
            id INTEGER PRIMARY KEY,
            at INTEGER NOT NULL,
            account_id INTEGER,
            kind TEXT NOT NULL,
            path TEXT,
            data TEXT NOT NULL)""",
        """CREATE TABLE signups (
            ip_hash BLOB NOT NULL,
            at INTEGER NOT NULL)""",
        "CREATE INDEX signups_ip ON signups(ip_hash, at)",
    ],
    # 2: when each device's cookie was last sent, so it can be re-sent before it expires (accounts.py).
    [
        "ALTER TABLE device_tokens ADD COLUMN issued_at INTEGER NOT NULL DEFAULT 0",
        "UPDATE device_tokens SET issued_at=created_at",
    ],
    # 3: player feedback from the Feedback link (web/feedback.py; read with `python -m einkpoker.feedback`).
    [
        """CREATE TABLE feedback (
            id INTEGER PRIMARY KEY,
            at INTEGER NOT NULL,
            account_id INTEGER REFERENCES accounts(id),
            device BLOB,
            from_path TEXT,
            reasons TEXT NOT NULL,
            text TEXT NOT NULL,
            user_agent TEXT,
            viewport TEXT,
            context TEXT)""",
        "CREATE INDEX feedback_device ON feedback(device, at)",
        "CREATE INDEX feedback_at ON feedback(at)",
    ],
    # 4: the career layer (web/career.py): daily bonus and refill state, XP, cash results by stake, sit-and-go
    # results, and the record needed for trophies. A bonus or refill is granted at most once per account and day:
    # its ledger ref is "bonus:<UTC date>" / "refill:<UTC date>", and this index refuses a second one.
    [
        """CREATE TABLE career (
            account_id INTEGER PRIMARY KEY REFERENCES accounts(id),
            xp INTEGER NOT NULL DEFAULT 0,
            xp_day TEXT NOT NULL DEFAULT '',
            xp_today INTEGER NOT NULL DEFAULT 0,
            bonus_day TEXT NOT NULL DEFAULT '',
            bonus_streak INTEGER NOT NULL DEFAULT 0,
            refill_day TEXT NOT NULL DEFAULT '',
            best_session_bb REAL,
            big_pot INTEGER NOT NULL DEFAULT 0,
            big_pot_bb INTEGER NOT NULL DEFAULT 0)""",
        """CREATE TABLE cash_stakes (
            account_id INTEGER NOT NULL REFERENCES accounts(id),
            sb INTEGER NOT NULL,
            bb INTEGER NOT NULL,
            hands INTEGER NOT NULL DEFAULT 0,
            net INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (account_id, bb))""",
        """CREATE TABLE sng_results (
            id INTEGER PRIMARY KEY,
            account_id INTEGER NOT NULL REFERENCES accounts(id),
            game TEXT NOT NULL,
            seats INTEGER,
            buyin INTEGER NOT NULL,
            place INTEGER,
            prize INTEGER NOT NULL DEFAULT 0,
            at INTEGER NOT NULL,
            UNIQUE (account_id, game))""",
        "CREATE UNIQUE INDEX ledger_grant_once ON ledger(account_id, reason, ref) "
        "WHERE reason IN ('bonus', 'refill') AND ref IS NOT NULL",
    ],
    # 5: pairing codes for linking devices (web/link.py). One row per device showing a code; `used_by` is the device
    # that entered it. Rows and wrong-code counts are dropped once they've expired.
    [
        """CREATE TABLE pairings (
            code TEXT PRIMARY KEY,
            device BLOB NOT NULL UNIQUE,
            account_id INTEGER NOT NULL REFERENCES accounts(id),
            created_at INTEGER NOT NULL,
            expires_at INTEGER NOT NULL,
            used_at INTEGER,
            used_by BLOB)""",
        """CREATE TABLE pairing_misses (
            ip_hash BLOB NOT NULL,
            at INTEGER NOT NULL)""",
        "CREATE INDEX pairing_misses_ip ON pairing_misses(ip_hash, at)",
    ],
]
BACKFILLS = {4: _backfill_career}  # migration number -> fn(connection), run after that migration's statements


class InsufficientChips(Exception):
    """A debit would take the bankroll below zero."""


@dataclass(frozen=True)
class Account:
    id: int
    name: str
    created_at: int


@dataclass(frozen=True)
class Device:
    account_id: int
    last_seen_at: int
    issued_at: int  # when the cookie was last sent to the device


def data_dir() -> str:
    d = os.environ.get("EINKPOKER_DATA")
    if not d:
        raise RuntimeError("set EINKPOKER_DATA to a directory outside the repo (it holds the database and secrets)")
    os.makedirs(d, mode=0o700, exist_ok=True)
    return d


class Store:
    EVENTS_KEEP = 200_000  # analytics keeps the newest this many rows...
    EVENTS_PRUNE_EVERY = 1000  # ...checked every this many inserts (and on the first insert after start)

    def __init__(self, path: str | None = None, clock=time.time):
        self.path = path or os.path.join(data_dir(), DB_NAME)
        self.clock = clock
        self._local = threading.local()
        self._event_inserts = count()
        self.migrate()

    # --- connections and transactions -------------------------------------------------------------------------
    @property
    def conn(self) -> sqlite3.Connection:
        c = getattr(self._local, "conn", None)
        if c is None:
            c = sqlite3.connect(self.path, isolation_level=None, timeout=10)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA journal_mode=WAL")
            c.execute("PRAGMA synchronous=NORMAL")
            c.execute("PRAGMA foreign_keys=ON")
            c.execute("PRAGMA busy_timeout=10000")
            self._local.conn = c
            self._local.depth = 0
        return c

    @contextmanager
    def transaction(self):
        c = self.conn
        if self._local.depth:
            self._local.depth += 1
            try:
                yield c
            finally:
                self._local.depth -= 1
            return
        c.execute("BEGIN IMMEDIATE")
        self._local.depth = 1
        try:
            yield c
        except BaseException:
            c.execute("ROLLBACK")
            raise
        else:
            c.execute("COMMIT")
        finally:
            self._local.depth = 0

    def close(self):
        c = getattr(self._local, "conn", None)
        if c is not None:
            c.close()
            self._local.conn = None

    def now(self) -> int:
        return int(self.clock())

    def migrate(self):
        with self.transaction() as c:
            v = c.execute("PRAGMA user_version").fetchone()[0]
            for i, statements in enumerate(MIGRATIONS[v:], start=v + 1):
                for stmt in statements:
                    c.execute(stmt)
                if i in BACKFILLS:
                    BACKFILLS[i](c)
                c.execute(f"PRAGMA user_version={i}")

    @property
    def schema_version(self) -> int:
        return self.conn.execute("PRAGMA user_version").fetchone()[0]

    # --- accounts and device tokens ---------------------------------------------------------------------------
    def create_account(self, name: str, starting_chips: int = STARTING_CHIPS) -> int:
        with self.transaction() as c:
            aid = c.execute("INSERT INTO accounts(name, created_at) VALUES (?, ?)", (name, self.now())).lastrowid
            if starting_chips:
                self.add_chips(aid, starting_chips, "start")
        return aid

    def account(self, account_id: int) -> Account | None:
        r = self.conn.execute("SELECT id, name, created_at FROM accounts WHERE id=?", (account_id,)).fetchone()
        return Account(r["id"], r["name"], r["created_at"]) if r else None

    def add_token(self, account_id: int, token_hash: bytes, label: str | None = None):
        """Register a device. Only the hash of the cookie token is stored; an account may have many devices."""
        now = self.now()
        self.conn.execute("INSERT INTO device_tokens(account_id, token_hash, label, created_at, last_seen_at, "
                          "issued_at) VALUES (?, ?, ?, ?, ?, ?)", (account_id, token_hash, label, now, now, now))

    def device(self, token_hash: bytes, touch_after: int = 3600) -> Device | None:
        """The device for a token hash, or None. Bumps last_seen_at at most hourly (the returned value is the one
        from before the bump)."""
        r = self.conn.execute("SELECT account_id, last_seen_at, issued_at FROM device_tokens WHERE token_hash=?",
                              (token_hash,)).fetchone()
        if not r:
            return None
        now = self.now()
        if now - r["last_seen_at"] >= touch_after:
            self.conn.execute("UPDATE device_tokens SET last_seen_at=? WHERE token_hash=?", (now, token_hash))
        return Device(r["account_id"], r["last_seen_at"], r["issued_at"])

    def token_account(self, token_hash: bytes, touch_after: int = 3600) -> tuple[int, int] | None:
        """(account_id, last_seen_at) for a device token hash, or None. Bumps last_seen_at at most hourly."""
        d = self.device(token_hash, touch_after)
        return (d.account_id, d.last_seen_at) if d else None

    def mark_token_issued(self, token_hash: bytes):
        """Record that the device's cookie was just sent again."""
        self.conn.execute("UPDATE device_tokens SET issued_at=? WHERE token_hash=?", (self.now(), token_hash))

    def devices(self, account_id: int) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT id, label, created_at, last_seen_at FROM device_tokens WHERE account_id=? "
                                 "ORDER BY id", (account_id,)).fetchall()

    def revoke_token(self, token_hash: bytes):
        self.conn.execute("DELETE FROM device_tokens WHERE token_hash=?", (token_hash,))

    def move_device(self, token_hash: bytes, account_id: int):
        """Point a device at another account. Its token stays the same; the account it leaves is untouched."""
        self.conn.execute("UPDATE device_tokens SET account_id=? WHERE token_hash=?", (account_id, token_hash))

    def has_played(self, account_id: int) -> bool:
        """Whether there's anything on the account to lose: a chip movement after the starting grant, or a game."""
        return self.conn.execute(
            "SELECT EXISTS(SELECT 1 FROM ledger WHERE account_id=? AND reason<>'start') "
            "OR EXISTS(SELECT 1 FROM saved_games WHERE account_id=?)", (account_id, account_id)).fetchone()[0] == 1

    # --- pairing codes (web/link.py) --------------------------------------------------------------------------
    def start_pairing(self, device: bytes, account_id: int, make_code, ttl: int) -> str:
        """A fresh code for this device, replacing any it had. `make_code()` is called until the code is free."""
        now = self.now()
        with self.transaction() as c:
            c.execute("DELETE FROM pairings WHERE expires_at<=? OR device=?", (now, device))
            code = make_code()
            while c.execute("SELECT 1 FROM pairings WHERE code=?", (code,)).fetchone():
                code = make_code()
            c.execute("INSERT INTO pairings(code, device, account_id, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
                      (code, device, account_id, now, now + ttl))
        return code

    def pairing_of(self, device: bytes, account_id: int) -> sqlite3.Row | None:
        """This device's newest unexpired pairing on its current account: the code it's showing, or a finished one
        from either side."""
        return self.conn.execute("SELECT * FROM pairings WHERE (device=? OR used_by=?) AND account_id=? "
                                 "AND expires_at>? "
                                 "ORDER BY COALESCE(used_at, created_at) DESC, used_at IS NULL DESC LIMIT 1",
                                 (device, device, account_id, self.now())).fetchone()

    def live_pairing(self, code: str) -> sqlite3.Row | None:
        """The pairing a code opens: unused, unexpired, and its device still on the account it was made for."""
        return self.conn.execute("SELECT p.* FROM pairings p JOIN device_tokens d ON d.token_hash=p.device "
                                 "AND d.account_id=p.account_id WHERE p.code=? AND p.used_at IS NULL "
                                 "AND p.expires_at>?", (code, self.now())).fetchone()

    def finish_pairing(self, code: str, used_by: bytes, account_id: int, keep: int):
        """Mark a code used. The row stays for `keep` seconds so both devices can show that it worked."""
        now = self.now()
        self.conn.execute("UPDATE pairings SET used_at=?, used_by=?, account_id=?, expires_at=? WHERE code=?",
                          (now, used_by, account_id, now + keep, code))

    def pairing_misses(self, ip_hash: bytes, since: int) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM pairing_misses WHERE ip_hash=? AND at>?",
                                 (ip_hash, since)).fetchone()[0]

    def record_pairing_miss(self, ip_hash: bytes, window: int):
        now = self.now()
        with self.transaction() as c:
            c.execute("DELETE FROM pairing_misses WHERE at<=?", (now - window,))
            c.execute("INSERT INTO pairing_misses(ip_hash, at) VALUES (?, ?)", (ip_hash, now))

    # --- signup rate limit ------------------------------------------------------------------------------------
    def signups_since(self, ip_hash: bytes, since: int) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM signups WHERE ip_hash=? AND at>=?",
                                 (ip_hash, since)).fetchone()[0]

    def record_signup(self, ip_hash: bytes):
        now = self.now()
        with self.transaction() as c:
            c.execute("DELETE FROM signups WHERE at<?", (now - 86400,))
            c.execute("INSERT INTO signups(ip_hash, at) VALUES (?, ?)", (ip_hash, now))

    # --- chips ------------------------------------------------------------------------------------------------
    def add_chips(self, account_id: int, delta: int, reason: str, ref: str | None = None) -> int:
        """Record one chip movement and return the new bankroll. Debits past zero raise InsufficientChips."""
        if reason not in REASONS:
            raise ValueError(f"unknown ledger reason {reason!r}")
        if not isinstance(delta, int) or isinstance(delta, bool) or delta == 0:
            raise ValueError("delta must be a non-zero int")
        if reason in GRANT_REASONS and delta < 0:
            raise ValueError("grants only add chips")
        with self.transaction() as c:
            bal = self.bankroll(account_id) + delta
            if bal < 0:
                raise InsufficientChips(f"bankroll would be {bal}")
            c.execute("INSERT INTO ledger(account_id, delta, reason, ref, created_at) VALUES (?, ?, ?, ?, ?)",
                      (account_id, delta, reason, ref, self.now()))
        return bal

    def bankroll(self, account_id: int) -> int:
        return self.conn.execute("SELECT COALESCE(SUM(delta), 0) FROM ledger WHERE account_id=?",
                                 (account_id,)).fetchone()[0]

    def net_won(self, account_id: int) -> int:
        """Lifetime result at the tables: every movement except grants (start, bonus, refill)."""
        q = "SELECT COALESCE(SUM(delta), 0) FROM ledger WHERE account_id=? AND reason NOT IN (%s)" % ",".join(
            "?" * len(GRANT_REASONS))
        return self.conn.execute(q, (account_id, *sorted(GRANT_REASONS))).fetchone()[0]

    def ledger(self, account_id: int, limit: int = 50) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT id, delta, reason, ref, created_at FROM ledger WHERE account_id=? "
                                 "ORDER BY id DESC LIMIT ?", (account_id, limit)).fetchall()

    def has_grant(self, account_id: int, reason: str, ref: str) -> bool:
        return self.conn.execute("SELECT 1 FROM ledger WHERE account_id=? AND reason=? AND ref=?",
                                 (account_id, reason, ref)).fetchone() is not None

    # --- career (web/career.py) -------------------------------------------------------------------------------
    CAREER_FIELDS = ("xp", "xp_day", "xp_today", "bonus_day", "bonus_streak", "refill_day", "best_session_bb",
                     "big_pot", "big_pot_bb")

    def career(self, account_id: int) -> dict:
        """The account's career row as a dict (defaults if it has none yet)."""
        r = self.conn.execute("SELECT * FROM career WHERE account_id=?", (account_id,)).fetchone()
        if r:
            return {k: r[k] for k in self.CAREER_FIELDS}
        return {"xp": 0, "xp_day": "", "xp_today": 0, "bonus_day": "", "bonus_streak": 0, "refill_day": "",
                "best_session_bb": None, "big_pot": 0, "big_pot_bb": 0}

    def update_career(self, account_id: int, **fields) -> None:
        bad = set(fields) - set(self.CAREER_FIELDS)
        if bad:
            raise ValueError(f"unknown career fields {sorted(bad)}")
        cols = ", ".join(fields)
        marks = ", ".join("?" * len(fields))
        sets = ", ".join(f"{k}=excluded.{k}" for k in fields)
        self.conn.execute(f"INSERT INTO career(account_id, {cols}) VALUES (?, {marks}) "
                          f"ON CONFLICT(account_id) DO UPDATE SET {sets}", (account_id, *fields.values()))

    def add_cash_hands(self, account_id: int, sb: int, bb: int, hands: int, net: int) -> None:
        self.conn.execute("INSERT INTO cash_stakes(account_id, sb, bb, hands, net) VALUES (?, ?, ?, ?, ?) "
                          "ON CONFLICT(account_id, bb) DO UPDATE SET hands=hands+excluded.hands, "
                          "net=net+excluded.net", (account_id, sb, bb, hands, net))

    def cash_stakes(self, account_id: int) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT sb, bb, hands, net FROM cash_stakes WHERE account_id=? AND hands>0 "
                                 "ORDER BY bb", (account_id,)).fetchall()

    def add_sng_result(self, account_id: int, game: str, seats: int, buyin: int, place: int, prize: int) -> bool:
        """Record a finished sit-and-go once (by game id). False if it was already recorded."""
        cur = self.conn.execute("INSERT OR IGNORE INTO sng_results(account_id, game, seats, buyin, place, prize, at) "
                                "VALUES (?, ?, ?, ?, ?, ?, ?)", (account_id, game, seats, buyin, place, prize,
                                                                 self.now()))
        return cur.rowcount == 1

    def sng_results(self, account_id: int) -> list[sqlite3.Row]:
        return self.conn.execute("SELECT game, seats, buyin, place, prize, at FROM sng_results WHERE account_id=? "
                                 "ORDER BY id", (account_id,)).fetchall()

    # --- saved games ------------------------------------------------------------------------------------------
    def save_game(self, account_id: int, kind: str, data) -> None:
        """Store a JSON-serialisable game state, replacing any earlier one of the same kind."""
        blob = json.dumps(data, separators=(",", ":"), sort_keys=True)
        self.conn.execute("INSERT INTO saved_games(account_id, kind, data, updated_at) VALUES (?, ?, ?, ?) "
                          "ON CONFLICT(account_id, kind) DO UPDATE SET data=excluded.data, "
                          "updated_at=excluded.updated_at", (account_id, kind, blob, self.now()))

    def load_game(self, account_id: int, kind: str):
        r = self.conn.execute("SELECT data FROM saved_games WHERE account_id=? AND kind=?",
                              (account_id, kind)).fetchone()
        return json.loads(r["data"]) if r else None

    def game_kinds(self, account_id: int) -> list[str]:
        """The kinds of saved game this account has, in name order."""
        return [r[0] for r in self.conn.execute("SELECT kind FROM saved_games WHERE account_id=? ORDER BY kind",
                                                (account_id,))]

    def delete_game(self, account_id: int, kind: str) -> None:
        self.conn.execute("DELETE FROM saved_games WHERE account_id=? AND kind=?", (account_id, kind))

    # --- analytics --------------------------------------------------------------------------------------------
    def log_event(self, kind: str, data: dict, account_id: int | None = None, path: str | None = None):
        """Store one analytics event. The table is capped at EVENTS_KEEP rows, oldest dropped first. NaN and
        infinity are refused (ValueError): they aren't JSON."""
        blob = json.dumps(data, separators=(",", ":"), allow_nan=False)
        self.conn.execute("INSERT INTO events(at, account_id, kind, path, data) VALUES (?, ?, ?, ?, ?)",
                          (self.now(), account_id, kind, path, blob))
        if next(self._event_inserts) % self.EVENTS_PRUNE_EVERY == 0:
            self.prune_events()

    def prune_events(self, keep: int | None = None):
        keep = self.EVENTS_KEEP if keep is None else keep
        self.conn.execute("DELETE FROM events WHERE id <= (SELECT MAX(id) FROM events) - ?", (keep,))

    def last_event(self, account_id: int, kind: str, skip_path: str | None = None) -> dict | None:
        """The account's newest analytics event of this kind (ignoring those from `skip_path`), or None."""
        r = self.conn.execute("SELECT * FROM events WHERE account_id=? AND kind=? AND path IS NOT ? "
                              "ORDER BY id DESC LIMIT 1", (account_id, kind, skip_path)).fetchone()
        return {**dict(r), "data": json.loads(r["data"])} if r else None

    def events(self, kind: str | None = None, limit: int = 100) -> list[dict]:
        q, args = "SELECT * FROM events", []
        if kind:
            q, args = q + " WHERE kind=?", [kind]
        rows = self.conn.execute(q + " ORDER BY id DESC LIMIT ?", (*args, limit)).fetchall()
        return [{**dict(r), "data": json.loads(r["data"])} for r in rows]

    # --- feedback ---------------------------------------------------------------------------------------------
    def add_feedback(self, account_id: int | None, device: bytes | None, from_path: str, reasons: list[str],
                     text: str, user_agent: str | None = None, viewport: dict | None = None,
                     context: list | None = None) -> int:
        """Store one piece of player feedback. viewport and context are JSON-ready (context: table snapshots)."""
        def js(v):
            return None if v is None else json.dumps(v, separators=(",", ":"), allow_nan=False)
        return self.conn.execute(
            "INSERT INTO feedback(at, account_id, device, from_path, reasons, text, user_agent, viewport, context) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (self.now(), account_id, device, from_path, js(reasons), text, user_agent, js(viewport),
             js(context))).lastrowid

    def feedback_count(self, device: bytes, since: int) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM feedback WHERE device=? AND at>=?",
                                 (device, since)).fetchone()[0]

    def feedback(self, since: int = 0, limit: int = 100) -> list[dict]:
        """Feedback at or after `since`, newest first, with JSON fields decoded (no device hash)."""
        rows = self.conn.execute("SELECT id, at, account_id, from_path, reasons, text, user_agent, viewport, "
                                 "context FROM feedback WHERE at>=? ORDER BY id DESC LIMIT ?",
                                 (since, limit)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            for k in ("reasons", "viewport", "context"):
                d[k] = json.loads(d[k]) if d[k] is not None else None
            out.append(d)
        return out
