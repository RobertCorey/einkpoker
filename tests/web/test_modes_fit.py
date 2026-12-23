"""Every screen of the modes fits both Kindles at the normal and the largest text size, including the tables with a
goal line, helper buttons and table talk, in the tallest states we can build."""
import pytest
import states
from test_fit import check, k  # noqa: F401 - k is a fixture

from einkpoker.poker import engine
from einkpoker.store import Store
from einkpoker.web import match, modes
from einkpoker.web.security import COOKIE, hash_token, new_token

pytestmark = pytest.mark.browser


def as_match(g, mode, spec, helpers=(), talk=None, step=None, title="Radio Mast, floor 5"):
    """A hand-built sit-and-go state (states.py) as a match of `mode`."""
    m = match.new_match(mode, title, spec, helpers=helpers, talk=talk, step=step)
    keep = ("goal", "face_up", "swaps", "helpers", "used", "peek", "swapped", "talk", "mode", "title", "step", "level",
            "every", "count", "won", "after", "said")
    return {**g, **{x: m[x] for x in keep}}


def small(n, mine="Ah Kd", board="Qh Qs Qd 9h 8h", stacks=12345, to=600):
    """Your turn before the flop with n seats, everyone in: the state with the most helper buttons."""
    g, h = states._game(n, [stacks] * n, 0, states.hero_deck(mine, board, n), 27)
    while h.to_act != 0:
        engine.act(h, h.to_act, "raise", to)
        to *= 3
    return states._done(g, h, "act")


ALL = ("peek", "swap", "stake")


def tables():
    c = modes.CHAPTERS
    steals = {"t": "steals", "n": 4, "hands": 30}
    yield "help-2", "adventure", as_match(small(2), "adventure", c[7], ALL, step=8)
    yield "help-3", "adventure", as_match(small(3), "adventure", c[6], ALL, step=7)
    yield "help-4", "adventure", as_match(small(4, to=400), "adventure", c[4], ALL, step=5)
    yield "help-5", "adventure", as_match(small(5, to=400), "adventure", c[2], ALL, step=3)
    g = as_match(small(4, to=400), "mix", modes.TWISTS["open"][2], step="open")
    yield "face-up", "mix", g
    g = as_match(states.four_raises_turn(), "tower", {**modes.TWISTS["fast"][2], "goal": steals}, step="light0.3")
    yield "six", "tower", g
    g = as_match(states.showdown_side_pots(), "tower", {**modes.TWISTS["fast"][2], "goal": steals}, step="light0.3")
    yield "six-over", "tower", g
    g, h = states._game(3, [12345] * 3, 0, states.hero_deck("Ah Kd", "Qh Qs Qd 9h 8h", 3), 27)
    while not h.finished:
        lg = engine.legal(h)
        engine.act(h, h.to_act, *(("raise", lg.max_raise_to) if lg.max_raise_to else ("call",)))
    g = as_match(states._done(g, h, "result"), "adventure", c[6], ALL, step=7)
    g["said"] = max((f'{n}: "{x}"' for ch in c for n in ch["names"] for v in ch.get("talk", {}).values() for x in v),
                    key=len)
    g["notes"] = states.NOTES[-2:]
    yield "talk", "adventure", g


def screens(store, aid):
    """(name, path) after putting the account in each state."""
    def put(p):
        store.save_game(aid, match.PROGRESS_KIND, p)
        for m in modes.MODES:
            store.delete_game(aid, match.kind_of(m))
    n = len(modes.CHAPTERS)
    fresh = match.progress(store, -1)
    put(fresh)
    for path in ("/modes", "/adventure", "/adventure/map", "/cup", "/tower", "/mix"):
        yield "new" + path.replace("/", "-"), path
    p = match.progress(store, -1)
    p["adventure"].update(at=n, lamps=2, won={str(i): "clean" for i in range(1, n)})
    p["cup"]["won"] = {x: 1234 for x in modes.CUPS}
    p["tower"]["won"] = {x: 1234 for x in modes.TOWERS}
    p["mix"]["won"] = {x: 1234 for x in modes.TWISTS}
    put(p)
    for path in ("/modes", "/adventure/map", "/cup", "/tower", "/mix", "/profile?p=5"):
        yield "old" + path.replace("/", "-").replace("?", "-"), path
    for i in range(1, n + 1):
        yield f"chapter-{i}", f"/adventure?c={i}"
    run = match.new_cup("silver", __import__("random").Random(1))
    for f in run["field"]:
        f[0] = states.LONG
    p["cup"]["run"] = run
    for r in range(3):
        put(p)
        yield f"cup-{r}", "/cup"
        yield f"cup-quit-{r}", "/cup/quit"
        match.cup_won_round(run, __import__("random").Random(1))
    for t in modes.TOWERS:
        p["tower"]["run"] = {"tower": t, "floor": 4, "lives": 3}
        put(p)
        yield f"tower-{t}", "/tower"
    for name, mode, g in tables():
        store.save_game(aid, match.kind_of(mode), g)
        yield f"table-{name}", f"/{mode}"
        yield f"quit-{name}", f"/{mode}/quit"
    for i, c in enumerate(modes.CHAPTERS, 1):  # every chapter's ending, with a helper and a waystation announced
        g = as_match(states.showdown_side_pots(), "adventure", c, step=i, title=c["place"])
        old = {str(x): "won" for x in range(1, i)}
        g.update(won=True, phase="over", after=match._settle_chapter({"at": i, "lamps": 1, "won": old}, i, True, False))
        store.save_game(aid, "match_adventure", g)
        yield f"won-{i}", "/adventure"
    g.update(won=False, after=match._settle_chapter({"at": 6, "lamps": 1, "won": {}}, 6, False, False))
    store.save_game(aid, "match_adventure", g)
    yield "lost", "/adventure"


@pytest.mark.parametrize("size,night,zoom", [("pw5", "0", "0"), ("pw5", "1", "3"), ("reader", "0", "3"),
                                             ("pw5", "0", "1"), ("pw5", "0", "2")])
def test_mode_screens_fit(server, data_dir, k, size, night, zoom):  # noqa: F811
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
        k.shot(f"modes-{size}-n{night}-z{zoom}-{name}")
        try:
            check(k, f"{size} z{zoom} {name}")
        except AssertionError as e:
            bad.append(str(e).split("\n")[0])
    s.close()
    assert not bad, "\n".join(bad)
