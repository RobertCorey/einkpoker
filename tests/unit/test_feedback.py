"""The feedback form (web/feedback.py), its store table and the reader CLI (einkpoker.feedback)."""
import io
import json
import re
import sys
import os

import pytest
from starlette.testclient import TestClient

from einkpoker import feedback as cli
from einkpoker.poker import engine
from einkpoker.poker.cards import fmt
from einkpoker.web import feedback as fb
from einkpoker.web.app import create_app

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "web"))
import states  # noqa: E402

CSRF = re.compile(r'name="csrf" value="([0-9a-f]{32})"')


@pytest.fixture
def app(tmp_path):
    return create_app(str(tmp_path))


@pytest.fixture
def client(app):
    c = TestClient(app, base_url="http://testserver", headers={"user-agent": "TestKindle/1.0"})
    c.get("/")  # becomes a guest
    return c


def csrf(client, path="/feedback?from=/play"):
    r = client.get(path)
    assert r.status_code == 200
    return CSRF.search(r.text).group(1)


def account_id(app):
    return app.state.store.conn.execute("SELECT MAX(id) FROM accounts").fetchone()[0]


def post(client, token, **fields):
    data = {"csrf": token, "from": "/play", **fields}
    return client.post("/feedback", data=data, follow_redirects=False)


def test_page_allows_typing_and_has_one_pri(client):
    r = client.get("/feedback?from=/play")
    assert "data-typing-ok" in r.text and r.text.count("pri") == 1 and "<textarea" in r.text
    for _, label in fb.REASONS:
        assert label.replace("'", "&#39;") in r.text
    assert 'href="/play"' in r.text  # Back


def test_chip_only_is_valid_and_goes_back(app, client):
    r = post(client, csrf(client), r="bot")
    assert r.status_code == 303 and r.headers["location"] == "/play?fb=1"
    rows = app.state.store.feedback()
    assert len(rows) == 1
    row = rows[0]
    assert row["reasons"] == ["bot"] and row["text"] == "" and row["from_path"] == "/play"
    assert row["account_id"] == account_id(app) and row["user_agent"] == "TestKindle/1.0"
    page = client.get(r.headers["location"]).text
    assert "Thanks, saved." in page


def test_several_chips_and_text(app, client):
    r = post(client, csrf(client), r=["sizes", "bug", "sizes", "nonsense"], text="  Min raise was 3x.\r\nOdd.  ")
    assert r.status_code == 303
    row = app.state.store.feedback()[0]
    assert row["reasons"] == ["sizes", "bug"] and row["text"] == "Min raise was 3x.\nOdd."


def test_text_only_is_valid_and_capped(app, client):
    r = post(client, csrf(client), text="x" * 5000)
    assert r.status_code == 303
    assert len(app.state.store.feedback()[0]["text"]) == fb.MAX_TEXT


def test_nothing_chosen_is_refused(app, client):
    r = post(client, csrf(client), text="   ")
    assert r.status_code == 400 and "Tap a reason" in r.text
    assert app.state.store.feedback() == []


def test_csrf_required(app, client):
    r = client.post("/feedback", data={"from": "/play", "r": "bug"}, follow_redirects=False)
    assert r.status_code == 403
    r = client.post("/feedback", data={"csrf": "0" * 32, "from": "/play", "r": "bug"}, follow_redirects=False)
    assert r.status_code == 403
    assert app.state.store.feedback() == []


def test_rate_limit_per_device(app, client):
    token = csrf(client)
    for _ in range(fb.PER_HOUR):
        assert post(client, token, r="idea").status_code == 303
    r = post(client, token, r="idea")
    assert r.status_code == 429 and "a lot of feedback" in r.text
    assert len(app.state.store.feedback(limit=1000)) == fb.PER_HOUR
    other = TestClient(app, base_url="http://testserver")  # another device is not limited
    other.get("/")
    assert post(other, csrf(other), r="idea").status_code == 303


@pytest.mark.parametrize("given,want", [
    ("/play", "/play"), ("/play/buyin?seats=6", "/play/buyin?seats=6"), ("/play?fb=1", "/play"),
    ("//evil.example/x", "/"), ("https://evil.example/", "/"), ("/\\evil", "/"), ("play", "/"), ("", "/"),
    (None, "/"), ("/feedback?from=/play", "/"), ("/a b", "/"), ("/" + "x" * 400, "/"),
])
def test_safe_from(given, want):
    assert fb.safe_from(given) == want


def test_offsite_from_never_redirects_offsite(client):
    r = post(client, csrf(client, "/feedback?from=//evil.example"), r="bug", **{"from": "//evil.example"})
    assert r.headers["location"] == "/?fb=1"


def test_viewport_from_last_load_beacon(app, client):
    client.get("/r?e=load&w=618&h=716&dh=700&dpr=2&p=/play")
    client.get("/r?e=load&w=618&h=716&dh=716&dpr=2&p=/feedback")  # the form's own load doesn't count
    post(client, csrf(client), r="layout")
    vp = app.state.store.feedback()[0]["viewport"]
    assert vp["w"] == 618 and vp["h"] == 716 and vp["dpr"] == 2 and vp["path"] == "/play" and vp["dh"] == 700


def test_snapshot_has_the_table_but_no_hidden_cards(app, client):
    store = app.state.store
    aid = account_id(app)
    g = states.your_turn_flop()
    states.install(store, aid, g)
    store.save_game(aid, "table_prefs", {"autofold": 30})  # not a table: ignored
    h = engine.Hand.from_dict(g["hand"])
    post(client, csrf(client), r="bot")
    row = store.feedback()[0]
    (snap,) = row["context"]
    assert snap["kind"] == "sng" and snap["hand_no"] == g["hand_no"] and snap["seq"] == h.seq
    v = snap["view"]
    assert v["hole"][0] == h.hole[0] and all(v["hole"][s] is None for s in range(1, h.n))
    assert v["board"] == h.board and v["legal"] is not None
    for e in v["log"]:
        if e["type"] == "deal" and e["seat"] != 0:
            assert e["cards"] is None
    blob = json.dumps(row["context"])
    assert "deck" not in blob and g["salt"] not in blob and "memory" not in blob
    hidden = {fmt(c) for s in range(1, h.n) for c in h.hole[s]}
    assert not any(f'"{c}"' in blob for c in hidden)


def test_snapshot_cash_kinds_and_finished_sng(app):
    store = app.state.store
    aid = store.create_account("t")
    g = states.showdown_side_pots()
    store.save_game(aid, "sng_done", g)
    store.save_game(aid, "cash_6max", dict(g, hand=None))  # between hands: falls back to the last hand
    store.save_game(aid, "cash_broken", {"hand": {"nonsense": 1}})
    kinds = [s["kind"] for s in fb.snapshot(store, aid)]
    assert kinds == ["cash_6max", "sng_done"]
    states.install(store, aid, states.your_turn_flop())
    assert [s["kind"] for s in fb.snapshot(store, aid)] == ["cash_6max", "sng"]


def test_cli_text_and_json(app, client):
    states.install(app.state.store, account_id(app), states.your_turn_flop())
    post(client, csrf(client), r=["bot", "liked"], text="Bot called a 3x raise with nothing.")
    out = io.StringIO()
    assert cli.main([], store=app.state.store, out=out) == 0
    text = out.getvalue()
    assert "Bot did something dumb, I liked this" in text and "> Bot called a 3x raise" in text
    assert "table sng: hand 31" in text and "from /play" in text
    out = io.StringIO()
    cli.main(["--json", "--since", "1"], store=app.state.store, out=out)
    rows = json.loads(out.getvalue())
    assert rows[0]["reasons"] == ["bot", "liked"] and rows[0]["context"][0]["view"]["seq"] > 0
    assert "device" not in rows[0]


def test_cli_since_filters_old(app, client):
    post(client, csrf(client), r="slow")
    app.state.store.conn.execute("UPDATE feedback SET at=at-7200")
    out = io.StringIO()
    cli.main(["--since", "1"], store=app.state.store, out=out)
    assert out.getvalue().strip() == "No feedback."
