"""The Short Deck: its games and bots, and playing its tables to the end over HTTP."""
import html
import random
import re

import pytest
from starlette.testclient import TestClient

from einkpoker import dice, sealed
from einkpoker.store import Store
from einkpoker.web import cast, deck, liar, sealed_bids, tales
from einkpoker.web.app import create_app
from einkpoker.web.security import COOKIE, hash_token, new_token
from test_fit import check, k  # noqa: F401 - k is a fixture


HOME = "/deck/dice"


# --- the games -----------------------------------------------------------------------------------------------------
def test_raises_go_one_higher_and_no_further():
    assert dice.raises(None, 6, False)[0] == (1, 1) and dice.raises(None, 6, False)[-1] == (2, 6)
    assert dice.raises(None, 20, False)[0] == (2, 1) and dice.raises(None, 20, True)[0] == (5, 2)
    assert dice.raises((2, 4), 6, False) == [(2, 5), (2, 6), (3, 1), (3, 2), (3, 3), (3, 4), (3, 5), (3, 6)]
    assert dice.raises((2, 4), 8, True) == [(2, 5), (2, 6), (3, 2), (3, 3), (3, 4), (3, 5), (3, 6)]
    assert dice.raises((6, 6), 6, False) == []


def test_counting_and_odds():
    assert dice.count([1, 1, 4], 4, False) == 1 and dice.count([1, 1, 4], 4, True) == 3
    hands = [[1, 4, 5], [4, 2], [2]]
    assert dice.stands((3, 4), hands, True) and not dice.stands((3, 4), hands, False)
    assert dice.chance(0, 3, False) == pytest.approx(1) and dice.chance(1, 1, True) == pytest.approx(1 / 3)
    assert dice.chance(4, 3, False) == 0


@pytest.mark.parametrize("wild", [False, True])
def test_everybody_plays_soundly_with_a_slight_tilt(wild):
    """The four styles against each other, in seats drawn at random: no pushovers, no runaways."""
    rng, wins = random.Random(1), dict.fromkeys(dice.STYLES, 0)
    for _ in range(800):
        seats, left, turn = rng.sample(sorted(wins), 4), [5] * 4, 0
        while sum(n > 0 for n in left) > 1:
            hands, bid, by, named = [dice.roll(n, rng) for n in left], None, None, [set() for _ in left]
            while True:
                if left[turn]:
                    others = [f for s in range(4) if s != turn for f in sorted(named[s])]
                    move = dice.decide(hands[turn], sum(left) - left[turn], bid, wild, seats[turn], rng, others)
                    assert move is None or move in dice.raises(bid, sum(left), wild)
                    if move is None:
                        break
                    bid, by = move, turn
                    named[turn].add(move[1])
                turn = (turn + 1) % 4
            turn = turn if dice.stands(bid, hands, wild) else by
            left[turn] -= 1
        wins[seats[max(range(4), key=lambda s: left[s])]] += 1
    print(wild, wins)
    assert all(.16 < n / 800 < .35 for n in wins.values())


def test_the_tell_is_exact_and_the_others_dice_stay_hidden():
    rng = random.Random(4)
    seen = 0
    for _ in range(300):
        g = liar.new_game(1, rng)
        liar.deal(g, 3, rng)
        v = liar.view(g)
        assert "result" not in v and all(s["dice"] == [] for s in v["seats"]) and "hands" not in v
        if g["phase"] == "play" and g["by"] == 3:
            sweet = "lay to that" in g["said"][3]
            assert sweet == dice.is_bluff(g["hands"][3], g["bid"], True)
            seen += sweet
    assert seen > 20


def test_losing_a_doubt_costs_a_die_and_the_last_one_puts_you_out():
    g = liar.new_game(0, random.Random(1))
    g.update(bid=[2, 5], by=3, hands=[[2], [3, 3], [4, 5], [5, 6]], left=[1, 2, 2, 2])
    assert liar.act(g, "doubt", random.Random(1))
    assert g["loser"] == 0 and g["left"] == [0, 2, 2, 2] and liar.done(g) and not liar.won(g)
    assert liar.view(g)["result"] == ["You doubted Scrooge's two fives.",
                                      "There are two, so the bid was good. You lose a die and are out."]
    assert not liar.act(g, "doubt", None) and not liar.next_round(g, None)


def test_a_player_who_is_out_is_skipped():
    rng = random.Random(2)
    g = liar.new_game(0, rng)
    g["left"] = [1, 0, 3, 0]
    liar.deal(g, 3, rng)
    assert g["turn"] == 0 and g["bid"] is None  # seat 3 lost its last die, so the next one with dice starts
    liar.make_bid(g, 0, (1, 2), "")
    liar.bots(g, rng)
    assert g["by"] == 2 or g["doubter"] == 2


def play_dice(at, rng, bids):
    """A whole game with you playing the odds: (won, rounds, whether you lost the first die). Adds each bid of seat 3
    that reached you to `bids`, as (whether he swore to it, whether it was true)."""
    g, first = liar.new_game(at, rng), None
    while True:
        if g["phase"] != "play":
            first = g["loser"] if first is None else first
            if not liar.next_round(g, rng):
                return liar.won(g), g["hand"], first == 0
            continue
        wild, own = liar.spec_of(g)["wild"], g["hands"][0]
        if g["by"] == 3:
            bids.append(("lay to that" in g["said"][3], dice.stands(g["bid"], g["hands"], wild)))
        named = [f for faces in g["named"][1:] for f in faces]
        bid = dice.decide(own, sum(g["left"]) - len(own), g["bid"], wild, "steady", rng, named)
        assert liar.act(g, liar.key(bid) if bid else "doubt", rng)


@pytest.mark.parametrize("at,low,high", [(0, .4, .65), (1, .35, .6)])
def test_a_game_is_long_enough_and_one_die_does_not_decide_it(at, low, high):
    """You play like one of them here, so about half the games should be yours. Heads
    up with three dice, the first version, a game was over in three or four rounds."""
    def rate(some):
        some = list(some)
        return sum(some) / len(some)
    rng, bids = random.Random(9), []
    games = [play_dice(at, rng, bids) for _ in range(800)]
    behind, ahead = rate(g[0] for g in games if g[2]), rate(g[0] for g in games if not g[2])
    rounds = sum(g[1] for g in games) / len(games)
    print(at, rate(g[0] for g in games), rounds, behind, ahead)
    assert low < rate(g[0] for g in games) < high
    assert 11 < rounds < 20
    assert ahead - behind < .4
    if at:  # what Silver swears to is usually false, and the rest usually true
        assert rate(true for swore, true in bids if swore) < .45 < .6 < rate(true for swore, true in bids if not swore)


def test_sealed_bids_rules_and_manners():
    assert sealed.beats(5, 4, False) and not sealed.beats(1, 13, False)
    assert sealed.beats(1, 13, True) and not sealed.beats(13, 1, True) and sealed.beats(13, 12, True)
    cards = list(range(1, 14))
    assert [sealed.manner(cards, c) for c in (1, 5, 6, 8, 9, 13)] == ["low", "low", "", "", "high", "high"]
    assert sealed.manner([4, 9], 9) == ""


def play_sealed(at, pick, rng):
    """A whole game with `pick(g, view)` choosing your cards."""
    g = sealed_bids.new_game(at, rng)
    while g["phase"] == "play":
        v, down = sealed_bids.view(g), g["down"]
        assert "down" not in v and v["his"].count("") == g["hand"] - 1
        if at:  # his manners are always true
            how = sealed.manner(g["his"], down)
            assert v["said"] in {"high": cast.IDLE, "low": cast.EAGER, "": cast.CALM}[how]
        assert sealed_bids.act(g, str(pick(g, v)), rng)
        assert len(g["mine"]) == len(g["his"]) == len(g["prizes"])
    assert g["you"] + g["him"] + g["carry"] == 91
    return sealed_bids.won(g)


def test_reading_holmes_wins_and_bidding_the_worth_does_not():
    rng = random.Random(7)

    def even(g, v):
        return v["even"]["card"]

    def reads_him(g, v):
        how = "high" if v["said"] in cast.IDLE else "low" if v["said"] in cast.EAGER else ""
        could = [c for c in g["his"] if sealed.manner(g["his"], c) == how] or g["his"]
        return max(g["mine"], key=lambda c: 2 * v["worth"] * sum(sealed.beats(c, x, True) for x in could) / len(could)
                   - c)

    assert sum(play_sealed(1, even, rng) for _ in range(200)) < 20
    assert sum(play_sealed(1, reads_him, rng) for _ in range(200)) > 120


def test_equal_bids_ride_on_the_next_prize():
    g = sealed_bids.new_game(0, random.Random(1))
    worth = g["prizes"][0]
    assert sealed_bids.act(g, str(g["down"]), random.Random(1))
    assert g["you"] == g["him"] == 0 and g["carry"] == worth
    assert "rides on the next" in sealed_bids.view(g)["last"] and sealed_bids.view(g)["worth"] == worth + g["prizes"][0]
    assert not sealed_bids.act(g, str(g["seen"][0][1]), None)  # spent


def ended(at, by, doubter, stood, left=(5, 5, 5, 5), said="", memory=None):
    """A game where a round has just ended: `by`'s bid was doubted, and was true or not."""
    g = liar.new_game(at, random.Random(1), memory)
    g.update(phase="play", bid=[3, 4], by=by, said=["", "", "", ""], left=list(left), talk=None)
    g["hands"] = [[4 if stood else 2] * n for n in left]
    g["said"][by] = said
    liar.settle(g, doubter, random.Random(1))
    return g


def test_talk_starts_from_what_just_happened():
    assert liar.happened(ended(0, by=2, doubter=3, stood=False)) == {
        "lost", "called Tom Sawyer", "caught", "caught Tom Sawyer", "Scrooge right"}
    assert liar.happened(ended(0, by=1, doubter=3, stood=True, left=(5, 5, 5, 2))) == {
        "lost", "called Don Quixote", "wrong Scrooge", "one Scrooge"}
    g = ended(1, by=3, doubter=0, stood=False, said="“Three fours, and you may lay to that.”")
    assert {"swore Long John Silver", "you right"} <= liar.happened(g)
    assert g["talk"]["lines"][0] == ("Mark Twain", "“You swore to that one.”")
    # Everything a line waits for is something that can happen.
    names = [[w["name"] for w in x["seats"]] + ["you"] for x in cast.DICE["games"]]
    can = {"lost", "caught", "you two", "you right"}
    for table, people in zip(liar.TALK, names, strict=True):
        for x in table["tales"] + table["remarks"]:
            kind, _, who = x["when"].partition(" ")
            assert x["when"] in can or (kind in ("called", "caught", "wrong", "out", "one", "swore") and who in people)
            for who, line in [y for part in x.get("parts", [x.get("lines")]) for y in part]:
                assert who in people and line[0] == "“" and line[-1] == "”"
                assert "lay to that" not in line  # Silver's tell stays at the dice


def test_tales_are_told_in_order_and_carry_on_in_the_next_game():
    memory, heard, rng = {}, [], random.Random(5)
    for _ in range(6):
        g = liar.new_game(0, rng, memory)
        silent = True
        while not liar.done(g):
            if g["phase"] == "talk":
                heard.append(liar.view(g)["talk"])
                liar.next_round(g, rng)
                assert g["phase"] == "play" or g["talk"] is None or g["phase"] == "result"
            elif g["phase"] == "result":
                silent = silent and not g["talk"]
                liar.next_round(g, rng)
            else:
                liar.act(g, "doubt" if g["bid"] else liar.key(liar.options(g)[0]), rng)
        memory = g["memory"]
    told = [x["title"] for x in heard if x["title"]]
    assert len(told) >= 8
    for a, b in zip(told, told[1:], strict=False):  # part after part, then another tale from its beginning
        (ta, na), (tb, nb) = (x.rsplit(", ", 1) for x in (a, b))
        assert (ta == tb and int(nb[0]) == int(na[0]) + 1) or (na == "4 of 4" and nb == "1 of 4" and ta != tb)
    first = next(x for x in heard if x["title"])
    tale = next(x for x in tales.STEAMBOAT["tales"] if first["title"].startswith(x["title"]))
    assert first["lines"][0][1] in (tale["hook"], tale["cold"])


def test_everybody_has_something_to_say():
    for at in (0, 1):
        for who in cast.DICE["games"][at]["seats"]:
            assert who["style"] in dice.STYLES and ("lies" in who) == (who["style"] == "swindler")
            for line in who["bids"] + who.get("lies", ()):
                assert "{b}" in line or "{l}" in line
                assert len(line.format(b="Fourteen sixes", l="fourteen sixes")) < 75
    honest = [x for g in cast.DICE["games"] for who in g["seats"] for x in who["bids"]]
    assert not any("lay to that" in x for x in honest) and all("lay to that" in x for x in cast.SILVER["lies"])


# --- over HTTP -----------------------------------------------------------------------------------------------------
@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(str(tmp_path)), base_url="http://testserver") as c:
        c.get("/")
        yield c


def who(c):
    store = c.app.state.store
    return store, store.token_account(hash_token(c.cookies[COOKIE]))[0]


def post(c, path, **data):
    token = re.search(r'name="csrf" value="([^"]+)"', c.get("/settings").text).group(1)
    return c.post(HOME + path, data={"csrf": token, **data})


def saved(c):
    store, aid = who(c)
    return store.load_game(aid, deck.kind_of("dice"))


def ids(g):
    return {"game": g["id"], "seq": g["seq"]}


def state(c):
    return deck.progress(*who(c))["dice"]


def play(c, win):
    """Play the running game out. `win`: everybody else runs out of dice; otherwise you do."""
    store, aid = who(c)
    for _ in range(60):
        g = saved(c)
        if g["phase"] != "play":
            t = c.get(HOME).text
            assert ("No more talk" in t) == (g["phase"] == "talk")
            t2 = post(c, "/next", **ids(g))
            if liar.done(g):
                return html.unescape(t), t2
            continue
        n = g["left"]
        s = next(s for s in (3, 2, 1) if n[s])
        # That player said there's a six for every die: there are none, or all of them are.
        g.update(bid=[sum(n), 6], by=s, hands=[[2 if win else 6] * x for x in n], said=["", "", "", ""], turn=0)
        store.save_game(aid, deck.kind_of("dice"), g)
        page = c.get(HOME).text
        assert page.count("<svg") == n[0] and 'data-hand="' in page
        post(c, "/act", a="doubt", **ids(g))
        assert c.get(HOME).text.count("<svg") == sum(n)
    raise AssertionError("the game never ended")


def test_liars_dice_from_the_rules_to_the_card(client):
    c = client
    assert 'Liar&#39;s dice</a></div>' in c.get("/deck").text
    r = c.get(HOME)
    assert r.url.path == HOME + "/how" and "Four players roll five dice each" in r.text  # the rules, the first time
    assert "an example" in c.get(HOME + "/how?p=2").text
    assert "Don Quixote" in c.get(HOME + "?seen=1").text
    post(c, "/start", go="1")
    assert saved(c) is None  # Silver isn't next yet
    post(c, "/start", go="0")
    assert 'href="/deck/dice" data-running' in c.get("/").text
    assert "Back to the game" in c.get(HOME + "/how?p=2").text
    chips = who(c)[0].bankroll(who(c)[1])

    end, after = play(c, win=False)
    assert "No dice? Then good afternoon" in end and "game 1 of 2" in after.text and state(c)["begun"]
    post(c, "/start", go="0")
    end, after = play(c, win=True)
    assert "A sailor with one leg has it" in end and "Ones is wild" in after.text and "game 2 of 2" in after.text
    post(c, "/start", go="1")
    end, after = play(c, win=False)
    assert "Nobody more welcome" in end and (state(c)["at"], state(c)["won"]) == (1, 0)

    post(c, "/start", go="1")
    end, after = play(c, win=True)
    assert "your ten of diamonds" in end and after.url.path == "/deck"
    assert (state(c)["at"], state(c)["won"]) == (0, 1) and saved(c) is None
    assert "You have 46 of 52" in after.text and "1 of 27 challenges" in c.get("/").text
    assert "Lost cards found" in c.get("/profile?p=5").text
    assert who(c)[0].bankroll(who(c)[1]) == chips


def test_the_talk_can_be_turned_off_and_on(client):
    c = client
    store, aid = who(c)
    post(c, "/start", go="0")
    g = ended(0, by=2, doubter=0, stood=False)
    assert g["talk"]
    store.save_game(aid, deck.kind_of("dice"), g)
    assert "Next round" in c.get(HOME).text
    post(c, "/next", **ids(g))
    g = saved(c)
    assert g["phase"] == "talk" and "He likes you" in c.get(HOME).text or "situation" in c.get(HOME).text
    post(c, "/act", a="doubt", **ids(g))  # not a time for bidding
    assert saved(c) == g
    post(c, "/talk", on="0", **ids(g))
    g = saved(c)
    assert g["phase"] != "talk" and g["memory"]["quiet"]
    _, after = play(c, win=False)
    assert state(c)["memory"]["quiet"] and "Talk on" in after.text
    assert "Talk on" not in post(c, "/talk", on="1").text and not state(c)["memory"]["quiet"]


def test_saves_from_the_first_day_still_work(client):
    store, aid = who(client)
    store.save_game(aid, deck.kind_of("dice"), {"v": 1, "id": "ab", "at": 0, "seq": 3, "phase": "play", "you": 2})
    store.save_game(aid, deck.PROGRESS_KIND, {"melville": {"read": 2, "at": 1, "won": 1, "lost": 1}})
    assert "data-running" not in client.get("/").text and "Td found" in client.get("/deck").text
    assert "game 2 of 2" in client.get(HOME + "?seen=1").text
    post(client, "/act", a="doubt", game="ab", seq=3)  # a game under the old rules is dropped
    post(client, "/start", go="1")
    assert saved(client)["left"] == [5, 5, 5, 5]


def test_sealed_bids_from_the_rules_to_the_card(client):
    c, here = client, "/deck/bids"
    store, aid = who(c)
    csrf = re.search(r'name="csrf" value="([^"]+)"', c.get("/settings").text).group(1)

    def send(path, **data):
        return c.post(here + path, data={"csrf": csrf, **data})

    def play_out(win):
        for _ in range(14):
            g = store.load_game(aid, deck.kind_of("bids"))
            t = html.unescape(c.get(here).text)
            if g["phase"] == "result":
                send("/next", **ids(g))
                return t
            assert t.count('name="a"') == len(g["mine"]) + 1 and 'data-hand="' in t
            if g["hand"] == 1:  # more of a lead than there are points
                g["you" if win else "him"] = 100
            store.save_game(aid, deck.kind_of("bids"), g)
            send("/act", a=g["mine"][0], **ids(g))
        raise AssertionError("the game never ended")

    assert c.get(here).url.path == here + "/how" and "Mrs. Hudson" not in c.get(here + "?seen=1").text
    send("/start", go="0")
    before = store.load_game(aid, deck.kind_of("bids"))
    for bad in ("14", "0", "", "doubt", "-1"):
        send("/act", a=bad, **ids(before))
    send("/next", **ids(before))
    assert store.load_game(aid, deck.kind_of("bids")) == before
    assert "You had better try Holmes" in play_out(True)
    assert "an ace beats a king" in c.get(here).text
    send("/start", go="1")
    assert "Practise on Watson" in play_out(False)
    for at in ("0", "1"):  # and that is where a loss sends you
        send("/start", go=at)
        t = play_out(True)
    assert "The king of clubs is yours" in t and "Kc found" in c.get("/deck").text
    assert deck.progress(store, aid)["bids"] == {"begun": True, "at": 0, "won": 1, "memory": {}}
    assert deck.progress(store, aid)["dice"]["begun"] is False  # each table keeps its own place
    assert c.get("/deck/atlantis").url.path == "/deck"


def test_stale_and_illegal_moves_do_nothing(client):
    c = client
    post(c, "/start", go="0")
    g = saved(c)
    for bad in ("doubt", "b4.1", "b2.7", "b1.6", "", "fold"):  # nothing to doubt yet, and no bid like these
        post(c, "/act", a=bad, **ids(g))
    post(c, "/act", a="b2.1", game=g["id"], seq=g["seq"] + 1)
    post(c, "/act", a="b2.1", game="nope", seq=g["seq"])
    post(c, "/next", **ids(g))
    assert saved(c) == g
    post(c, "/act", a="b2.1", **ids(g))
    after = saved(c)
    assert after["seq"] == g["seq"] + 1
    post(c, "/act", a="b2.1", **ids(g))  # a double tap
    assert saved(c) == after


# --- on the Kindle -------------------------------------------------------------------------------------------------
def screens(store, aid):
    def put(world, at=0, won=0, game=None):
        p = deck.progress(store, aid)
        p[world] = {"begun": True, "at": at, "won": won, "memory": {"quiet": won > 0}}
        store.save_game(aid, deck.PROGRESS_KIND, p)
        store.delete_game(aid, deck.kind_of(world))
        if game:
            store.save_game(aid, deck.kind_of(world), game)
    store.delete_game(aid, deck.PROGRESS_KIND)
    yield "hub-new", "/deck"
    for w in deck.GAMES:
        put(w, won=1)
        for p in (1, 2):
            yield f"{w}-how-{p}", f"/deck/{w}/how?p={p}"
        for at in (0, 1):
            put(w, at, won=1)
            yield f"{w}-start-{at}", f"/deck/{w}"
    yield "hub-won", "/deck"
    for at in (0, 1):
        g = liar.new_game(at, random.Random(2))
        put("dice", at, game=g)
        yield f"dice-open-{at}", HOME
        for s, who in enumerate(liar.spec_of(g)["seats"], 1):
            line = max(who["bids"] + who.get("lies", ()), key=len)
            liar.make_bid(g, s, (7, 3), line.format(b="Seven threes", l="seven threes"))
        put("dice", at, game=g)
        yield f"dice-turn-{at}", HOME
        g["hands"] = [[3] * 5] * 4
        liar.act(g, "doubt", random.Random(1))
        g["call"], g["word"] = cast.TWAIN["doubt"][0], ["Long John Silver", cast.TWAIN["out"]]
        put("dice", at, game=g)
        yield f"dice-result-{at}", HOME
        g["left"][0] = 0
        put("dice", at, game=g)
        yield f"dice-over-{at}", HOME
        g = ended(at, by=2, doubter=1, stood=False)
        g["phase"] = "talk"
        told = [[(x["who"], max(x["hook"], x["cold"], key=len))] + part if n == 0 else part
                for x in liar.TALK[at]["tales"] for n, part in enumerate(x["parts"])]
        for n, lines in enumerate(told + [x["lines"] for x in liar.TALK[at]["remarks"]]):
            g["talk"] = {"title": "A title, 1 of 4", "lines": lines}
            put("dice", at, game=g)
            yield f"talk-{at}-{n}", HOME
        rng = random.Random(3)
        g = sealed_bids.new_game(at, rng)
        put("bids", at, game=g)
        yield f"bids-first-{at}", "/deck/bids"
        sealed_bids.act(g, str(g["down"]), rng)  # a tie, which has the longest result
        g["said"] = max(cast.IDLE + cast.WATSON, key=len)
        put("bids", at, game=g)
        yield f"bids-tie-{at}", "/deck/bids"
        while g["phase"] == "play":
            sealed_bids.act(g, str(g["mine"][0]), rng)
        g["you"], g["him"] = 0, 91
        put("bids", at, game=g)
        yield f"bids-over-{at}", "/deck/bids"


@pytest.mark.browser
@pytest.mark.parametrize("size,night,zoom", [("pw5", "0", "0"), ("pw5", "1", "3"), ("reader", "0", "3"),
                                             ("pw5", "0", "1"), ("pw5", "0", "2")])
def test_deck_screens_fit(server, data_dir, k, size, night, zoom):  # noqa: F811
    s = Store(f"{data_dir}/einkpoker.sqlite3")
    aid = s.create_account("Gray Heron 41")
    tok = new_token()
    s.add_token(aid, hash_token(tok))
    k.fresh(size)
    k.ctx.add_cookies([{"name": COOKIE, "value": tok, "url": server.url},
                       {"name": "ep_night", "value": night, "url": server.url},
                       {"name": "ep_size", "value": zoom, "url": server.url}])
    bad = []
    for name, path in screens(s, aid):
        k.goto(server.url + path)
        k.shot(f"deck-{size}-n{night}-z{zoom}-{name}")
        try:
            nat = check(k, f"{size} z{zoom} {name}")
            print(name, nat)
        except AssertionError as e:
            bad.append(str(e).split("\n")[0])
    s.close()
    assert not bad, "\n".join(bad)
