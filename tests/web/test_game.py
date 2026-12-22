"""HTTP tests of the table (einkpoker.web.game): setup, buy-ins, stale forms, hidden cards, the deck check, prizes."""
import hashlib
import random
import re

import pytest
from starlette.testclient import TestClient

import states
from einkpoker.poker import bots, engine
from einkpoker.poker.cards import fmt
from einkpoker.web import game
from einkpoker.web.app import create_app
from einkpoker.web.security import COOKIE, hash_token


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(str(tmp_path)), base_url="http://testserver") as c:
        yield c


def store_of(c):
    return c.app.state.store


def aid(c):
    return store_of(c).token_account(hash_token(c.cookies[COOKIE]))[0]


def csrf(c):
    return re.search(r'name="csrf" value="([0-9a-f]+)"', c.get("/play/autofold").text).group(1)


def start(c, seats=6, buyin=250):
    c.get("/play")
    return c.post("/play/start", data={"csrf": csrf(c), "seats": str(seats), "buyin": str(buyin)})


def saved(c):
    return store_of(c).load_game(aid(c), game.KIND)


def form_of(html):
    """The page's POST form: (action, hidden fields, [(name, value) of each submit button])."""
    m = re.search(r'<form method="post" action="(/play/(?:act|next))">(.*?)</form>', html, re.S)
    if not m:
        return None
    hidden = dict(re.findall(r'<input type="hidden" name="(\w+)" value="([^"]*)">', m.group(2)))
    buttons = re.findall(r'<button class="[^"]*" type="submit"(?: name="(\w+)" value="(\w+)")?', m.group(2))
    return m.group(1), hidden, buttons


def tap(c, html, pick=None):
    action, hidden, buttons = form_of(html)
    name, value = pick(buttons) if pick else buttons[-1]  # the last button is the .pri
    data = dict(hidden)
    if name:
        data[name] = value
    return c.post(action, data=data)


def play_until_over(c, pick=None, max_taps=3000, each=None):
    r = c.get("/play")
    for _ in range(max_taps):
        if "data-sng-over" in r.text:
            return r
        if each:
            each(r.text)
        r = tap(c, r.text, pick)
    raise AssertionError("did not finish")


def random_pick(rng):
    return lambda buttons: rng.choice(buttons)


# --- setup -------------------------------------------------------------------------------------------------------
def test_play_offers_formats_with_six_seats_as_default(client):
    t = client.get("/play").text
    assert re.search(r'class="btn pri wide" href="/play/buyin\?seats=6"', t)
    assert 'href="/play/buyin?seats=2"' in t and 'href="/play/buyin?seats=3"' in t


def test_buyin_is_gated_by_bankroll(client):
    t = client.get("/play/buyin?seats=6").text
    assert 'value="250">Buy in 250' in t and 'class="btn pri wide"' in t  # 10% of 2,500 is the default
    assert 'value="100"' in t and 'value="500"' in t and 'value="1000"' not in t
    assert "needs 5,000" in t
    r = client.post("/play/start", data={"csrf": csrf(client), "seats": "6", "buyin": "1000"})
    assert saved(client) is None and store_of(client).bankroll(aid(client)) == 2500
    assert r.url.path == "/play/buyin"


def test_start_debits_the_buyin_once(client):
    start(client)
    start(client)  # a double tap starts nothing more
    rows = store_of(client).ledger(aid(client))
    assert [(r["delta"], r["reason"]) for r in rows] == [(-250, "sng_buyin"), (2500, "start")]
    g = saved(client)
    assert g["n"] == 6 and rows[0]["ref"] == g["id"]
    assert all(game.name(g, s) in bots.BOT_NAMES for s in range(1, 6))


def test_heads_up_and_three_seats(client):
    start(client, 2, 100)
    assert saved(client)["n"] == 2
    t = client.get("/play").text
    assert t.count('<td class="nm">') == 2


def test_post_without_csrf_is_refused(client):
    start(client)
    g = saved(client)
    r = client.post("/play/act", data={"hand": g["hand_no"], "seq": 0, "a": "fold"})
    assert r.status_code == 403 and saved(client) == g


def test_prizes():
    assert game.prizes(6, 250) == [975, 525]
    assert game.prizes(6, 100) == [390, 210]
    assert game.prizes(3, 500) == [1500] and game.prizes(2, 1000) == [2000]


# --- the table ---------------------------------------------------------------------------------------------------
def test_table_page_conventions(client):
    start(client)
    t = client.get("/play").text
    g = saved(client)
    h = engine.Hand.from_dict(g["hand"])
    assert f'data-hand="{g["hand_no"]}" data-seq="{h.seq}"' in t
    assert len(re.findall(r'class="[^"]*\bpri\b', t)) == 1
    assert 'value="fold">Fold' in t
    assert f"Deck #{g['hash']}" in t and len(g["hash"]) == 8


def test_fold_is_offered_on_every_turn_even_when_checking_is_free(client):
    checks = []

    def each(html):
        f = form_of(html)
        if f and f[0] == "/play/act":
            assert ("a", "fold") in f[2]
            if ("a", "check") in f[2]:
                checks.append(1)
    for _ in range(10):  # a calling station can bust before it is ever offered a free check
        start(client, 6, 100)
        play_until_over(client, each=each)
        if checks:
            break
    assert checks


def test_stale_and_replayed_forms_do_nothing(client):
    start(client)
    t = client.get("/play").text
    old = form_of(t)
    tap(client, t)  # the real tap
    g = saved(client)
    for data in [dict(old[1], a="call"), dict(old[1], a="fold"), dict(old[1], hand="999", a="call"),
                 dict(old[1], seq="x", a="call"), {k: v for k, v in old[1].items() if k != "game"}]:
        client.post("/play/act", data=data)
        client.post("/play/next", data=data)
        assert saved(client) == g


def test_illegal_actions_do_nothing(client):
    start(client)
    g = saved(client)
    h = engine.Hand.from_dict(g["hand"])
    base = {"csrf": csrf(client), "game": g["id"], "hand": g["hand_no"], "seq": h.seq}
    for a in ["r1", "r999999", "rx", "allin", "", "raise"]:
        client.post("/play/act", data=dict(base, a=a))
        assert saved(client) == g
    if engine.legal(h).call_amount:
        client.post("/play/act", data=dict(base, a="check"))
        assert saved(client) == g


def hidden_cards_ok(c):
    def each(html):
        g = saved(c)
        h = engine.Hand.from_dict(g["hand"])
        for s in range(1, g["n"]):
            if h.hole[s]:  # nobody's cards while the hand runs, everybody's once it's over
                a, b = fmt(h.hole[s][0]), fmt(h.hole[s][1])
                if h.finished and 'class="seats"' in html:
                    assert f"{a} {b}" in html, "a finished hand shows every player's cards"
                elif not h.finished:
                    assert f"{a} {b}" not in html and f"{b} {a}" not in html, "a bot's hidden cards are on the page"
        assert not re.search(r"[\u2660-\u2667]", html)
        assert "<select" not in html and not re.search(r'<input(?![^>]*type="(hidden|radio)")', html)
    return each


@pytest.mark.parametrize("seed", range(4))
def test_random_play_to_the_end_pays_the_right_prize(client, seed):
    """Random taps (every button, raises included) through a whole sit-and-go: no hidden cards on any page, every
    raise button is accepted, and the bankroll ends at 2,500 - buy-in + prize."""
    seats = (6, 3, 2, 6)[seed]
    start(client, seats, 100)
    rng = random.Random(seed)
    seqs = []

    def each(html):
        hidden_cards_ok(client)(html)
        g = saved(client)
        seqs.append((g["hand_no"], engine.Hand.from_dict(g["hand"]).seq))
    r = play_until_over(client, pick=random_pick(rng), each=each)
    assert len(seqs) == len(set(seqs)), "some tap did nothing"
    done = store_of(client).load_game(aid(client), game.DONE_KIND)
    assert saved(client) is None and 1 <= done["place"] <= seats
    pay = game.prizes(seats, 100)
    prize = pay[done["place"] - 1] if done["place"] <= len(pay) else 0
    assert done["prize"] == prize
    assert store_of(client).bankroll(aid(client)) == 2500 - 100 + prize
    assert (f"Prize</th><td>{prize:,}" if prize else "Prize</th><td>none") in r.text
    assert 'class="btn pri" href="/"' in r.text  # the .pri goes home
    # Play again starts with the setup screen, not the finished game
    assert 'href="/play/buyin?seats=6"' in client.get("/play").text


def last_hand_deck_check(c, base="/play"):
    """(hand number, the Deck # it says was shown or None, the sha256 prefix of the revealed deck and salt)."""
    t = c.get(f"{base}/last").text
    no = int(re.search(r"<h1>Hand (\d+)", t).group(1))
    pages = int(re.search(r"page 1 of (\d+)", t).group(1))
    t = c.get(f"{base}/last?p={pages}").text
    deck = re.search(r'<p class="mono deck">([2-9TJQKA][cdhs](?: [2-9TJQKA][cdhs]){51})</p>', t).group(1)
    salt = re.findall(r'<p class="mono deck">([0-9a-f]{32})</p>', t)[0]
    full = hashlib.sha256((deck + salt).encode()).hexdigest()
    assert f"<b>{full[:8]}</b>{full[8:]}" in t
    m = re.search(r"the table showed <b>#([0-9a-f]{8})</b>", t)
    if not m:
        assert "Deck # not shown" in t
    return no, m and m.group(1), full[:8]


def check_deck_hashes(c, base, folds=60):
    """Fold through many hands (auto-fold on, so some hands are dealt and finished inside one tap). Every table page
    shows a Deck #; the last-hand page must compare against the # shown for that same hand, or say it wasn't shown."""
    seen, outcomes = {}, set()
    r = c.get(base)
    for _ in range(folds):
        m = re.search(r'data-hand="(\d+)"', r.text)
        if not m:
            break
        shown = re.search(r"Deck #([0-9a-f]{8})", r.text)
        if shown:  # a hand you only see finished (dealt and played out in one tap) shows "Deck # not shown"
            seen[int(m.group(1))] = shown.group(1)
        else:
            assert "Deck #<" in r.text
        r = tap(c, r.text, lambda b: ("a", "fold") if ("a", "fold") in b else b[-1]) if base == "/play" else \
            c.post(_cash_fold(r.text)[0], data=_cash_fold(r.text)[1])
        if "data-hand" not in r.text:
            break
        no, shown, actual = last_hand_deck_check(c, base)
        if no in seen:
            assert shown == seen[no] == actual, f"hand {no}: shown #{seen[no]}, page says #{shown}, deck #{actual}"
            outcomes.add("shown")
        else:
            assert shown is None, f"hand {no} was never on a page, yet the deck check says #{shown} was shown"
            outcomes.add("not shown")
    return outcomes


def _cash_fold(html):
    m = re.search(r'<form method="post" action="(/cash/(?:act|next))">(.*?)</form>', html, re.S)
    data = dict(re.findall(r'<input type="hidden" name="(\w+)" value="([^"]*)">', m.group(2)))
    if m.group(1) == "/cash/act":
        data["a"] = "fold"
    return m.group(1), data


def test_deck_hash_is_revealed_and_checks_out(client):
    """Review fix (flaky in CI): hands dealt and finished inside one tap never showed their Deck #, and the check
    used to compare the last hand's deck with whichever # was on screen before."""
    client.get("/play/autofold")
    client.post("/play/autofold", data={"csrf": csrf(client), "style": "nit"})
    outcomes = set()
    for _ in range(6):
        start(client, 6, 100)
        outcomes |= check_deck_hashes(client, "/play")
        if outcomes == {"shown", "not shown"}:
            break
        store_of(client).delete_game(aid(client), game.KIND)
    assert "shown" in outcomes


def test_deck_check_for_a_hand_never_shown(client):
    """Deterministic: the last hand was dealt and finished inside one tap, so the page says its # wasn't shown."""
    client.get("/")
    states.install(store_of(client), aid(client), states.STATES["showdown"]())
    g = saved(client)
    g["last"]["shown"] = None
    store_of(client).save_game(aid(client), game.KIND, g)
    no, shown, actual = last_hand_deck_check(client)
    assert shown is None and no == g["last"]["no"]
    g["last"]["shown"] = actual
    store_of(client).save_game(aid(client), game.KIND, g)
    assert last_hand_deck_check(client)[1] == actual


def test_a_hand_dealt_and_finished_in_one_tap_is_marked_not_shown():
    g = game.new_game(6, 100)
    h = game.deal(g)
    game.tv.mark_shown(g, h)  # saved mid-hand: the page shows hand 1's #
    assert game.tv.shown_hash(g) == g["hash"]
    h = game.deal(g)  # hand 2 dealt and (say) auto-folded before any page
    assert game.tv.shown_hash(g) is None and h is not None


def test_last_hand_pages_cover_the_whole_log(client):
    start(client)
    r = client.get("/play")
    no = saved(client)["hand_no"]
    while saved(client) and saved(client)["hand_no"] == no:
        r = tap(client, r.text)
    t = client.get("/play/last").text
    pages = int(re.search(r"page 1 of (\d+)", t).group(1))
    text = " ".join(client.get(f"/play/last?p={p}").text for p in range(1, pages + 1))
    assert "Blinds 10/20" in text and "You get " in text and (" wins " in text or " win " in text)
    assert client.get("/play/last?p=999").status_code == 200 and client.get("/play/last?p=x").status_code == 200


def test_last_hand_before_any_hand(client):
    assert "No hand has been played yet" in client.get("/play/last").text


def test_autofold_skips_bad_hands_with_a_summary(client):
    client.get("/play/autofold")
    tok = csrf(client)
    r = client.post("/play/autofold", data={"csrf": tok, "style": "nit", "back": "/play"})
    assert r.status_code == 200 and r.url.path == "/play"
    assert 'value="nit"' in client.get("/play/autofold").text
    assert re.search(r'class="btn sty on" type="submit" name="style" value="nit"', client.get("/play/autofold").text)
    client.post("/play/autofold", data={"csrf": tok, "style": "maniac"})  # not a style: ignored
    assert re.search(r'class="btn sty on" type="submit" name="style" value="nit"', client.get("/play/autofold").text)
    start(client)
    assert '<span class="zl">Auto-fold</span><span class="zs">Fold</span>: Nit</a>' in client.get("/play").text
    notes = []

    def each(html):
        notes.extend(re.findall(r'<p class="note">(Hand \d+: auto-folded [^<]+)</p>', html))
    for _ in range(8):  # calling every hand can bust before a bad hand comes along: play games until one does
        play_until_over(client, each=each)
        if notes:
            break
        start(client)
    assert notes


def test_place_counts_players_busted_in_the_same_hand():
    g = {"stacks": [0, 0, 500, 0, 0, 1000], "busted": [[3, 4, 900], [0, 9, 300], [1, 9, 200], [4, 9, 800]]}
    assert game.place_of(g) == 4  # two still alive, and seat 4 started the hand with more
    assert game.place_of({"stacks": [100, 0], "busted": [[1, 3, 50]]}) == 1


def _busted_with(start_stacks, hero_start, alive=1):
    """Six seats; `alive` still have chips; you and seats 1.. bust on hand 9 with the given start stacks."""
    stacks = [0] * 6
    for s in range(5, 5 - alive, -1):
        stacks[s] = 1000
    busted = [[0, 9, hero_start]] + [[i + 1, 9, x] for i, x in enumerate(start_stacks)]
    return {"n": 6, "buyin": 100, "stacks": stacks, "busted": busted}


def test_same_hand_busts_place_by_starting_stack():
    """Review fix: you used to get the better place outright on a tie. Bigger start stack places better; exact ties
    share the prizes of the places involved, rounded down (the house keeps the odd chip)."""
    g = _busted_with([500], hero_start=300)  # seat 1 started bigger: it's 2nd, you're 3rd
    assert game.finish_place(g) == (3, 0)
    g = _busted_with([200], hero_start=300)  # you started bigger: 2nd, paid
    assert game.finish_place(g) == (2, 0) and game.prize_for(g, 2, 0) == 210
    g = _busted_with([300], hero_start=300)  # a tie for 2nd and 3rd: 210 + 0 split two ways
    assert game.finish_place(g) == (2, 1) and game.prize_for(g, 2, 1) == 105
    g = _busted_with([300, 300], hero_start=300)  # three-way tie for 2nd to 4th: 210 // 3
    assert game.finish_place(g) == (2, 2) and game.prize_for(g, 2, 2) == 70
    g = {"n": 6, "buyin": 100, "stacks": [0] * 6, "busted": [[0, 9, 400], [1, 9, 400]]}  # heads-up end, a tie
    assert game.finish_place(g) == (1, 1) and game.prize_for(g, 1, 1) == (390 + 210) // 2
    g = {"n": 6, "buyin": 33, "stacks": [0] * 6, "busted": [[0, 9, 400], [1, 9, 400]]}
    pay = game.prizes(6, 33)
    assert game.prize_for(g, 1, 1) == (pay[0] + pay[1]) // 2 and 2 * game.prize_for(g, 1, 1) <= sum(pay)


def test_a_tie_shows_on_the_results_page(client):
    start(client, 6, 100)
    g = saved(client)
    g.update(place=2, tied=1, prize=105, phase="over")
    store_of(client).save_game(aid(client), game.DONE_KIND, g)
    store_of(client).delete_game(aid(client), game.KIND)
    t = client.get("/play/over").text
    assert "You tied for 2nd of 6" in t and "105" in t


def test_a_form_from_an_earlier_game_does_nothing_in_the_next(client):
    """Review fix: hand and action numbers restart at every game, so the game id must be in every form."""
    start(client)
    t = client.get("/play").text
    old = form_of(t)
    assert old[1]["game"] == saved(client)["id"]
    g = saved(client)
    g["id"] = "0123456789abcdef"  # the next game, at the same hand and action numbers
    store_of(client).save_game(aid(client), game.KIND, g)
    for a in ("fold", "call", old[2][-1][1]):
        client.post(old[0], data=dict(old[1], a=a))
        assert saved(client) == g, "a form from the earlier game acted in this one"
    t = client.get("/play").text
    assert 'name="game" value="0123456789abcdef"' in t
    tap(client, t)
    assert saved(client) != g  # the current page's form still works


def test_old_shape_game_is_migrated(client):
    """Review fix: VERSION is read. A save from before ids, skip counts, autofold lists and bust records loads,
    plays and gets a stable id."""
    start(client)
    g = saved(client)
    for k in ("v", "id", "skipped", "autofolded", "busted", "notes", "memory", "hash", "last"):
        g.pop(k, None)
    store_of(client).save_game(aid(client), game.KIND, g)
    t = client.get("/play").text
    assert "data-hand" in t
    m = saved(client)
    assert m["v"] == game.VERSION and m["id"] and m["busted"] == [] and m["skipped"] == 0 and m["notes"] == []
    assert client.get("/play").text.count(f'value="{m["id"]}"') >= 1 and saved(client)["id"] == m["id"]
    tap(client, t)
    assert saved(client) is None or saved(client)["hand"] != m["hand"] or saved(client)["phase"] != m["phase"]
    assert game.migrate({})["v"] == game.VERSION  # even an empty dict gets every key


def test_handlers_do_not_block_the_event_loop():
    """Review fix: sqlite and the bots' Monte Carlo run in the thread pool, not on the event loop."""
    import inspect

    from einkpoker.web import cash
    for mod in (game, cash):
        for r in mod.routes:
            fn = r.endpoint
            if inspect.iscoroutinefunction(fn):  # an async handler may only read the form and hand off
                assert "run_in_threadpool" in inspect.getsource(fn), f"{mod.__name__} {r.path} blocks the loop"


@pytest.mark.parametrize("which", sorted(states.STATES))
def test_built_states_render(client, which):
    client.get("/")
    states.install(store_of(client), aid(client), states.STATES[which]())
    t = client.get("/play").text
    assert "Marigold" in t and "Bot · " not in t and len(re.findall(r'class="[^"]*\bpri\b', t)) == 1
    if which == "bot-all-in":
        assert "raised to 12,345, all in" in t and "Call 12,345" in t and 'class="btn rz"' not in t
    if which == "showdown":
        assert t.count(" wins ") + t.count(" win ") >= 1 and "Next hand" in t
