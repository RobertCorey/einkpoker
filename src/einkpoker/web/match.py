"""Adventure, Cup, Tower and Mix it up: single-player modes made of short matches (what's in them: modes.py).

Routes, for each mode (/adventure, /cup, /tower, /mix), plus the menu:
  GET  /modes          the menu: every mode and how far you've got
  GET  /<mode>         the match if one is running, its result if one just ended, otherwise what's next
  POST /<mode>/start   pick a cup or tower (`pick`), or start the next match (`go`: the step it was offered for)
  POST /<mode>/act     your action, as on the sit-and-go
  POST /<mode>/next    from a hand's result, deal the next one
  POST /<mode>/help    use a helper (`h`: "peek" or "swap")
  POST /<mode>/done    from a match's result, move on
  GET  /<mode>/last, /<mode>/stats       as on the other tables
  GET/POST /<mode>/quit                  give up the match, or the cup or tower run; asks first
  GET  /adventure/map  every chapter

A match is a sit-and-go table (game.new_game) with no buy-in, its own blinds, a goal, and sometimes a rule that bends
(`face_up`, `swaps`, the helpers). It's saved under "match_<mode>", so each mode can have one waiting. How far you've
got is saved under "modes" (see `progress`). Nothing here reads or writes the chip ledger: the only rewards are XP
and what the profile says.
"""
from __future__ import annotations

from starlette.routing import Route

from einkpoker.poker import bots, engine, evaluate, sim
from einkpoker.web import career, game, modes
from einkpoker.web import tableview as tv
from einkpoker.web.accounts import require_account
from einkpoker.web.render import prefs, render
from einkpoker.web.tableview import HERO

PROGRESS_KIND = "modes"
XP_WIN = 10  # for a won match, under the daily cap like everything else
STAKE = 500  # what the Stake helper puts in front of you


def kind_of(mode: str) -> str:
    return f"match_{mode}"


# --- a match -------------------------------------------------------------------------------------------------------
def new_match(mode: str, title: str, spec: dict, names=None, helpers=(), talk=None, step=None) -> dict:
    n = len(spec["stacks"])
    g = game.new_game(n, 0)  # names and styles are drawn there; the match's own replace them
    if names:
        g["names"] = [None, *names]
    g["styles"] = [None, *spec["styles"]]
    g["stacks"] = list(spec["stacks"])
    g.update(mode=mode, title=title, step=step, level=spec["level"], every=spec["every"],
             goal=dict(spec.get("goal") or modes.WIN), count=0,
             face_up=bool(spec.get("face_up")), swaps=bool(spec.get("swaps")),
             helpers=list(helpers), used=[], peek=None, swapped=0,  # swapped: the hand you last swapped cards in
             talk=talk, said="", won=None, after=[])
    return g


def deal(g):
    g["hand_no"] += 1
    if g["hand_no"] > 1:
        g["button"] = sim.next_button(g["stacks"], g["button"])
    level = g["level"] + (g["hand_no"] - 1) // g["every"]
    sb, bb = sim.blinds(level * sim.HANDS_PER_LEVEL)
    return tv.new_hand(g, g["stacks"], g["button"], sb, bb)


def counts(goal: str, h) -> bool:
    """Whether a finished hand counts towards a goal that counts hands. Only hands you made chips on do."""
    if h.stacks[HERO] <= h.start_stacks[HERO]:
        return False
    showed = any(e["type"] == "show" for e in h.log)
    if goal == "steals":  # after the flop, or shoving every hand would be the way up
        return not showed and any(e["type"] == "action" and e["seat"] == HERO and e["street"] != "preflop"
                                  and e["action"] in ("bet", "raise") for e in h.log)
    if goal == "made":
        return showed and evaluate.rank7(list(h.hole[HERO]) + list(h.board))[0] >= 2
    return (goal == "pots" and bool(h.board)) or (goal == "showdowns" and showed)


def verdict(g) -> bool | None:
    """True: goal reached. False: it can't be any more. None: play on. Call between hands."""
    goal, mine = g["goal"], g["stacks"][HERO]
    alive = sum(1 for x in g["stacks"] if x > 0)
    t = goal["t"]
    if t == "outlast" and (alive <= goal["n"] if mine else game.finish_place(g)[0] <= goal["n"]):
        return True
    if t in ("pots", "steals", "showdowns", "made") and g["count"] >= goal.get("n", 1):
        return True
    if t == "chips" and mine >= goal["n"]:
        return True
    if not mine:
        return False
    if alive == 1:
        return True  # nobody left to play: whatever the goal was, you've done better
    return False if g["hand_no"] >= goal.get("hands", 10 ** 9) else None


def finish(g, h) -> bool:
    """Book a finished hand. Returns True when the match is over (and sets g["won"])."""
    game.finish_hand(g, h)
    g["said"] = say(g, h)
    if counts(g["goal"]["t"], h):
        g["count"] += 1
    g["won"] = verdict(g)
    if g["won"] is False and not g["stacks"][HERO] and "stake" in g["helpers"] and "stake" not in g["used"]:
        g["used"].append("stake")
        g["stacks"][HERO] = STAKE
        g["busted"] = [b for b in g["busted"] if b[0] != HERO]
        g["said"] = f"You're broke. Your stake puts {STAKE} chips in front of you."
        g["won"] = verdict(g)
    return g["won"] is not None


def say(g, h) -> str:
    """A line of table talk when a hand you played ends: from the bot who won the most, or lost the most to you."""
    if not g["talk"]:
        return ""
    net = [a - b for a, b in zip(h.stacks, h.start_stacks, strict=True)]
    up = net[HERO] <= 0
    seat = (max if up else min)(range(1, h.n), key=lambda s: net[s])
    lines = g["talk"]["up" if up else "down"]
    return f"{tv.name(g, seat)}: \"{lines[g['hand_no'] % len(lines)]}\"" if net[seat] else ""


# --- helpers -------------------------------------------------------------------------------------------------------
def can_help(g, h, key: str) -> bool:
    if h.finished or h.to_act != HERO:
        return False
    if key == "swap":
        free = g["swaps"] and g["swapped"] != g["hand_no"]
        return h.street == "preflop" and (free or ("swap" in g["helpers"] and "swap" not in g["used"]))
    return key == "peek" and "peek" in g["helpers"] and "peek" not in g["used"]


def use_help(g, h, key: str) -> bool:
    if not can_help(g, h, key):
        return False
    if key == "swap":
        engine.swap_hole(h, HERO)
        g["swapped"] = g["hand_no"]
        if g["swaps"]:
            return True
    else:
        live = [s for s in range(1, h.n) if h.in_hand[s] and not h.folded[s]]
        g["peek"] = {"hand": g["hand_no"], "seat": max(live, key=lambda s: (h.committed[s], h.stacks[s], -s))}
    g["used"].append(key)
    return True


def goal_line(g) -> str:
    """The table's goal line: what to do and how far along you are."""
    goal, t = g["goal"], g["goal"]["t"]
    n, left = goal.get("n", 1), sum(1 for x in g["stacks"] if x > 0)
    if t == "win":
        return f"Win every chip · {left} left" if g["n"] > 2 else "Win every chip"
    if t == "outlast":
        return f"Be one of the last {n} · {left} left"
    done = f"{g['count']} of {n}"
    what = {"chips": f"Reach {tv.chips(n)}", "made": "Win with two pair or better", "pots": f"{done} pots won",
            "steals": f"{done} pots won by betting", "showdowns": f"{done} showdowns won"}[t]
    return f"{what} · hand {g['hand_no']} of {goal['hands']}"


# --- how far you've got --------------------------------------------------------------------------------------------
def progress(store, account_id) -> dict:
    """{"adventure": {"at": next chapter (9: finished), "lamps", "won": {chapter: "won" or "clean"}},
        "cup": {"won": {cup: times}, "run": {"cup", "round", "field": [[name, style] x 7],
                                             "rounds": [[[a, b, winner]]]}},
        "tower": {"won": {tower: times}, "run": {"tower", "floor", "lives"}},
        "mix": {"won": {twist: times}, "played": {twist: times}}}"""
    p = store.load_game(account_id, PROGRESS_KIND) or {}
    a = p.setdefault("adventure", {})
    a.setdefault("at", 1)
    a.setdefault("lamps", modes.LAMPS)
    a.setdefault("won", {})
    for m in ("cup", "tower"):
        p.setdefault(m, {}).setdefault("won", {})
        p[m].setdefault("run", None)
    x = p.setdefault("mix", {})
    x.setdefault("won", {})
    x.setdefault("played", {})
    return p


def helpers_for(p) -> list[str]:
    """The helpers of every chapter you've won."""
    return [c["helper"] for i, c in enumerate(modes.CHAPTERS, 1) if "helper" in c and str(i) in p["adventure"]["won"]]


def unlocked(order, won) -> list[str]:
    """Cups and towers open one at a time: the first, and each one after a win in the one before."""
    keys = list(order)
    return [k for i, k in enumerate(keys) if i == 0 or keys[i - 1] in won]


def times(n: int) -> str:
    return "once" if n == 1 else f"{n:,} times"


# Players of a cup are numbered 0 (you) to 7; the first round pairs neighbours, and winners meet in order.
def _pairs(players) -> list[list]:
    return [[players[i], players[i + 1], None] for i in range(0, len(players), 2)]


def new_cup(key: str, rng) -> dict:
    styles = list(modes.CUPS[key][2])
    if key != "silver":
        rng.shuffle(styles)  # the Silver Cup keeps its order: it gets harder every round
    field = [list(x) for x in zip(rng.sample(list(bots.BOT_NAMES), 7), styles, strict=True)]
    return {"cup": key, "round": 0, "field": field, "rounds": [_pairs(list(range(8)))]}


def cup_opponent(run) -> tuple[str, str]:
    pair = run["rounds"][-1][0]  # you're always in the first pair
    return tuple(run["field"][pair[1] - 1])


def cup_won_round(run, rng) -> bool:
    """You won your match: settle the round's other matches and pair the winners. True if that was the final."""
    for pair in run["rounds"][-1]:
        a, b = pair[0], pair[1]
        if a == HERO:
            pair[2] = HERO
            continue
        sa, sb = (modes.STRENGTH[run["field"][x - 1][1]] for x in (a, b))
        pair[2] = a if rng.random() < sa / (sa + sb) else b
    if len(run["rounds"][-1]) == 1:
        return True
    run["rounds"].append(_pairs([x[2] for x in run["rounds"][-1]]))
    run["round"] += 1
    return False


def step_of(mode, p) -> str:
    """What the mode's next match is, for the Start button: an old page can't start (or skip) another one."""
    if mode == "adventure":
        return str(p["adventure"]["at"])
    run = p[mode]["run"] if mode != "mix" else None
    if not run:
        return ""
    return f"{run['cup']}{run['round']}" if mode == "cup" else f"{run['tower']}{run['floor']}.{run['lives']}"


def make_match(mode, p, pick: str) -> dict | None:
    """The match to start: `pick` is a chapter number or a twist; for a cup or tower it must be the current step."""
    if mode == "adventure":
        a = p["adventure"]
        n = tv.to_int(pick, 0)
        if not 1 <= n <= len(modes.CHAPTERS) or not (n == a["at"] or str(n) in a["won"]):
            return None
        c = modes.CHAPTERS[n - 1]
        return new_match(mode, c["place"], c, c["names"], helpers_for(p), c.get("talk"), n)
    if mode == "mix":
        if pick not in modes.TWISTS:
            return None
        name, _, spec = modes.TWISTS[pick]
        return new_match(mode, name, spec, step=pick)
    run = p[mode]["run"]
    if not run or pick != step_of(mode, p):
        return None
    if mode == "cup":
        name, style = cup_opponent(run)
        title = f"{modes.CUPS[run['cup']][0]}, {modes.ROUNDS[run['round']].lower()}"
        return new_match(mode, title, dict(modes.CUP_MATCH, styles=[style]), [name], step=pick)
    name, floors = modes.TOWERS[run["tower"]]
    return new_match(mode, f"{name}, floor {run['floor'] + 1}", floors[run["floor"]], step=pick)


def settle(p, g, rng) -> list[str]:
    """Move your progress on after a match, and say what changed."""
    mode, won = g["mode"], g["won"]
    if mode == "mix":
        x, k = p["mix"], g["step"]
        x["played"][k] = x["played"].get(k, 0) + 1
        if won:
            x["won"][k] = x["won"].get(k, 0) + 1
        return [f"Won {x['won'].get(k, 0):,} of {x['played'][k]:,}."]
    if mode == "adventure":
        return _settle_chapter(p["adventure"], g["step"], won, clean=not g["used"])
    m = p[mode]
    run = m["run"]
    if mode == "cup":
        name = modes.CUPS[run["cup"]][0]
        if not won:
            m["run"] = None
            return [f"You're out of the {name} in the {modes.ROUNDS[run['round']].lower()}."]
        if not cup_won_round(run, rng):
            return [f"You're through. Next, {cup_opponent(run)[0]} in the {modes.ROUNDS[run['round']].lower()}."]
        first = run["cup"] not in m["won"]
        out = [f"The {name} is yours."]
        out += _finished(m, run["cup"], modes.CUPS, first)
        return out
    name, floors = modes.TOWERS[run["tower"]]
    if won:
        run["floor"] += 1
        if run["floor"] < len(floors):
            return [f"Up to floor {run['floor'] + 1} of {len(floors)}."]
        first = run["tower"] not in m["won"]
        return [f"You're at the top of the {name}."] + _finished(m, run["tower"], modes.TOWERS, first)
    run["lives"] -= 1
    if run["lives"]:
        return [f"{run['lives']} {'life' if run['lives'] == 1 else 'lives'} left. Try the floor again."]
    m["run"] = None
    return [f"No lives left. You got to floor {run['floor'] + 1} of {len(floors)}."]


def _finished(m, key, order, first) -> list[str]:
    m["won"][key] = m["won"].get(key, 0) + 1
    m["run"] = None
    keys = list(order)
    i = keys.index(key) + 1
    return [f"The {order[keys[i]][0]} is open."] if first and i < len(keys) else []


def _settle_chapter(a, n, won, clean) -> list[str]:
    last = len(modes.CHAPTERS)
    if won:
        old = a["won"].get(str(n))
        a["won"][str(n)] = "clean" if clean or old == "clean" else "won"
        out = []
        helper = modes.CHAPTERS[n - 1].get("helper")
        if helper and not old:
            name, what = modes.HELPERS[helper]
            out.append(f"New helper, {name}: {what}. Once a match.")
        if n == a["at"]:
            a["at"] = n + 1
            if n + 1 in modes.WAYSTATIONS and a["lamps"] < modes.LAMPS:
                a["lamps"] = modes.LAMPS
                out.append("A waystation: all three lamps are lit again.")
        return out
    if n != a["at"]:
        return ["You've won here before, so it costs you nothing."]
    a["lamps"] -= 1
    if a["lamps"] > 0:
        return [f"A lamp goes out. {a['lamps']} left."]
    a["lamps"] = modes.LAMPS
    a["at"] = max(w for w in modes.WAYSTATIONS if w <= min(n, last))
    place = modes.CHAPTERS[a["at"] - 1]["place"]
    return [f"Your last lamp goes out. You walk back to {place} and light all three again."]


# --- requests ------------------------------------------------------------------------------------------------------
def _mode(request) -> str:
    return request.url.path.split("/")[1]


def _store(request):
    return request.app.state.store


def load(store, account_id, mode) -> dict | None:
    g = store.load_game(account_id, kind_of(mode))
    if g is not None and g.get("v") != game.VERSION:
        game.migrate(g)  # the table's part; add defaults here when a match gets new keys
        store.save_game(account_id, kind_of(mode), g)
    return g


def _save(store, account_id, g, h, over):
    """Save the match, and if it's over move your progress on, inside the caller's transaction."""
    mode = g["mode"]
    g["hand"] = h.to_dict()
    tv.mark_shown(g, h)
    career.flush(store, account_id, g, cash=False)
    if over:
        _end(store, account_id, g)
    store.save_game(account_id, kind_of(mode), g)
    return tv.redirect(f"/{mode}")


def _end(store, account_id, g):
    g["phase"] = "over"
    p = progress(store, account_id)
    g["after"] = settle(p, g, tv.rng())
    store.save_game(account_id, PROGRESS_KIND, p)
    if g["won"]:
        career.add_xp(store, account_id, XP_WIN)


def _run(store, account_id, g, h):
    h, over = game.advance(g, h, tv.rng(), tv.autofold_style(store, account_id), finish, deal)
    return _save(store, account_id, g, h, over)


def page(request):
    acct = require_account(request)
    store, mode = _store(request), _mode(request)
    g = load(store, acct.id, mode)
    if g and g["phase"] == "over":
        return _result_page(request, acct, g)
    if g:
        h = engine.Hand.from_dict(g["hand"])
        ctx = tv.table_context(g, h, prefs(request)["size"], request.query_params.get("more") == "1")
        helps = [(k, modes.HELPERS[k][0]) for k in ("peek", "swap") if can_help(g, h, k)]
        return render(request, "table.html", account=acct, base=f"/{mode}", cash=None,
                      autofold=tv.autofold_label(tv.autofold_style(store, acct.id)),
                      match={"line": goal_line(g), "helps": helps,
                             "said": g["said"] if g["phase"] == "result" else ""}, **ctx)
    p = progress(store, acct.id)
    return {"adventure": _adventure_page, "cup": _cup_page, "tower": _tower_page, "mix": _mix_page}[mode](
        request, acct, p)


def _result_page(request, acct, g):
    h = engine.Hand.from_dict(g["hand"])
    story = modes.CHAPTERS[g["step"] - 1]["won"] if g["mode"] == "adventure" and g["won"] else ""
    return render(request, "match_over.html", account=acct, g=g, mode=g["mode"], story=story,
                  results=tv.result_lines(g, tv.table_view(h)) if h.finished else [])


def _adventure_page(request, acct, p):
    a = p["adventure"]
    n = tv.to_int(request.query_params.get("c"), 0)
    if not (n == a["at"] or str(n) in a["won"]):
        if a["at"] > len(modes.CHAPTERS):
            return tv.redirect("/adventure/map")
        n = a["at"] if a["won"] or a["lamps"] < modes.LAMPS else 0
    if n == 0:
        return render(request, "adventure.html", account=acct, title=modes.STORY, prologue=modes.PROLOGUE,
                      rule=modes.LAMP_RULE)
    if n > len(modes.CHAPTERS):
        return tv.redirect("/adventure/map")
    c = modes.CHAPTERS[n - 1]
    return render(request, "adventure.html", account=acct, title=c["place"], n=n, of=len(modes.CHAPTERS), c=c,
                  goal=modes.goal_text(c.get("goal") or modes.WIN), lamps=a["lamps"] if n == a["at"] else None,
                  helpers=", ".join(modes.HELPERS[k][0] for k in helpers_for(p)), chips_in=c["stacks"])


def adventure_map(request):
    acct = require_account(request)
    a = progress(_store(request), acct.id)["adventure"]
    rows = [{"n": i, "place": c["place"], "state": a["won"].get(str(i), ""), "here": i == a["at"],
             "open": i == a["at"] or str(i) in a["won"]} for i, c in enumerate(modes.CHAPTERS, 1)]
    return render(request, "adventure_map.html", account=acct, rows=rows, title=modes.STORY, lamps=a["lamps"],
                  done=a["at"] > len(modes.CHAPTERS))


def _picks(order, won, blurb) -> list[dict]:
    ok = unlocked(order, won)
    keys = list(order)
    return [{"key": k, "name": order[k][0], "ok": k in ok,
             "note": (f"{blurb(k)}, won {times(won[k])}" if k in won else blurb(k)) if k in ok
             else f"win the {order[keys[i - 1]][0]} first"} for i, k in enumerate(keys)]


def _default(picks, won) -> dict:
    """The first open one you haven't won, else the last."""
    return next((x for x in picks if x["ok"] and x["key"] not in won), [x for x in picks if x["ok"]][-1])


def _cup_page(request, acct, p):
    m = p["cup"]
    run = m["run"]
    if not run:
        picks = _picks(modes.CUPS, m["won"], lambda k: modes.CUPS[k][1])
        return render(request, "pick.html", account=acct, title="Cup", mode="cup", picks=picks,
                      default=_default(picks, m["won"]),
                      lead="Eight players, one table at a time. Win three heads-up matches in a row and the cup is "
                           "yours. Lose one and you're out.")

    def who(x):
        return "You" if x == HERO else run["field"][x - 1][0]
    rounds = [{"name": name, "pairs": [{"a": who(a), "b": who(b), "won": None if w is None else who(w)}
                                       for a, b, w in (run["rounds"][i] if i < len(run["rounds"]) else [])]}
              for i, name in enumerate(modes.ROUNDS)]
    return render(request, "cup.html", account=acct, title=modes.CUPS[run["cup"]][0], rounds=rounds,
                  opponent=cup_opponent(run)[0], round=modes.ROUNDS[run["round"]].lower(), step=step_of("cup", p),
                  stack=modes.CUP_MATCH["stacks"][0])


def _tower_page(request, acct, p):
    m = p["tower"]
    run = m["run"]
    if not run:
        picks = _picks(modes.TOWERS, m["won"], lambda k: f"{len(modes.TOWERS[k][1])} floors")
        return render(request, "pick.html", account=acct, title="Tower", mode="tower", picks=picks,
                      default=_default(picks, m["won"]),
                      lead="Every floor sets you a task. You have three lives for the whole climb. Lose them all and "
                           "you start again from the ground.")
    name, floors = modes.TOWERS[run["tower"]]
    rows = [{"no": i + 1, "text": modes.goal_text(f["goal"]) if i <= run["floor"] else "?", "done": i < run["floor"],
             "here": i == run["floor"]} for i, f in enumerate(floors)][::-1]
    f = floors[run["floor"]]
    return render(request, "tower.html", account=acct, title=name, rows=rows, lives=run["lives"],
                  floor=run["floor"] + 1, seats=len(f["stacks"]), stack=f["stacks"][HERO], most=max(f["stacks"]),
                  step=step_of("tower", p))


def _mix_page(request, acct, p):
    won = p["mix"]["won"]
    rows = [{"key": k, "name": t[0], "blurb": t[1], "won": won.get(k, 0)} for k, t in modes.TWISTS.items()]
    default = next((r for r in rows if not r["won"]), rows[0])
    return render(request, "mix.html", account=acct, rows=rows, default=default)


def status(p) -> dict[str, str]:
    """One line per mode for the menu."""
    a, last = p["adventure"], len(modes.CHAPTERS)
    out = {"adventure": f"{modes.STORY}: finished" if a["at"] > last
           else f"Chapter {a['at']} of {last}: {modes.CHAPTERS[a['at'] - 1]['place']}"}
    r = p["cup"]["run"]
    out["cup"] = (f"{modes.CUPS[r['cup']][0]}: {modes.ROUNDS[r['round']].lower()} next" if r
                  else f"{len(p['cup']['won'])} of {len(modes.CUPS)} cups won")
    r = p["tower"]["run"]
    out["tower"] = (f"{modes.TOWERS[r['tower']][0]}: floor {r['floor'] + 1}" if r
                    else f"{len(p['tower']['won'])} of {len(modes.TOWERS)} towers climbed")
    out["mix"] = f"{len(p['mix']['won'])} of {len(modes.TWISTS)} twists won"
    return out


BLURBS = {"adventure": "Ride up the mountain and win back what you lost.", "cup": "Three heads-up matches, one trophy.",
          "tower": "A task on every floor. Three lives.", "mix": "One match, one bent rule."}


def menu(request):
    acct = require_account(request)
    store = _store(request)
    lines = status(progress(store, acct.id))
    tiles = [{"mode": m, "title": modes.TITLES[m], "blurb": BLURBS[m], "line": lines[m]} for m in modes.MODES]
    for t in tiles:
        g = load(store, acct.id, t["mode"])
        if g and g["phase"] != "over":
            t["line"] = f"At the table: {g['title']}"
    return render(request, "modes.html", account=acct, tiles=tiles)


@tv.posted
def start(request, form):
    acct = require_account(request)
    store, mode = _store(request), _mode(request)
    with store.transaction():
        if load(store, acct.id, mode):  # one match at a time: a double tap starts nothing
            return tv.redirect(f"/{mode}")
        p = progress(store, acct.id)
        pick = str(form.get("pick", ""))
        if pick and mode in ("cup", "tower"):
            order = modes.CUPS if mode == "cup" else modes.TOWERS
            if not p[mode]["run"] and pick in unlocked(order, p[mode]["won"]):
                p[mode]["run"] = (new_cup(pick, tv.rng()) if mode == "cup"
                                  else {"tower": pick, "floor": 0, "lives": modes.LIVES})
                store.save_game(acct.id, PROGRESS_KIND, p)
            return tv.redirect(f"/{mode}")
        g = make_match(mode, p, str(form.get("go", "")))
        if not g:
            return tv.redirect(f"/{mode}")
        return _run(store, acct.id, g, deal(g))


def _current(store, acct, mode, form, phase):
    """(match, hand) if the form is for what's on the table now and it's in `phase`, else (None, None)."""
    g = load(store, acct.id, mode)
    if not g or g["phase"] != phase:
        return None, None
    h = engine.Hand.from_dict(g["hand"])
    return (None, None) if tv.stale(g, h, form) else (g, h)


def _clear_notes(g):
    g["notes"], g["autofolded"], g["skipped"] = [], [], 0


@tv.posted
def act(request, form):
    acct = require_account(request)
    store, mode = _store(request), _mode(request)
    with store.transaction():
        g, h = _current(store, acct, mode, form, "act")
        if not g or h.finished or h.to_act != HERO or not game.apply_action(h, str(form.get("a", ""))):
            return tv.redirect(f"/{mode}")
        _clear_notes(g)
        return _run(store, acct.id, g, h)


@tv.posted
def next_hand(request, form):
    acct = require_account(request)
    store, mode = _store(request), _mode(request)
    with store.transaction():
        g, _ = _current(store, acct, mode, form, "result")
        if not g:
            return tv.redirect(f"/{mode}")
        _clear_notes(g)
        return _run(store, acct.id, g, deal(g))


@tv.posted
def help_(request, form):
    acct = require_account(request)
    store, mode = _store(request), _mode(request)
    with store.transaction():
        g, h = _current(store, acct, mode, form, "act")
        if not g or not use_help(g, h, str(form.get("h", ""))):
            return tv.redirect(f"/{mode}")
        return _save(store, acct.id, g, h, False)


@tv.posted
def done(request, form):
    acct = require_account(request)
    store, mode = _store(request), _mode(request)
    with store.transaction():
        g = load(store, acct.id, mode)
        if g and g["phase"] == "over" and str(form.get("game", "")) == g["id"]:
            store.delete_game(acct.id, kind_of(mode))
    return tv.redirect(f"/{mode}")


def quit_page(request):
    acct = require_account(request)
    store, mode = _store(request), _mode(request)
    g = load(store, acct.id, mode)
    p = progress(store, acct.id)
    if g and g["phase"] != "over":
        what, token = g["title"], g["id"]
        cost = {"adventure": "It counts as a lost match.", "cup": "You'd be out of the cup.",
                "tower": "It costs a life.", "mix": "It counts as a lost match."}[mode]
    elif not g and mode in ("cup", "tower") and p[mode]["run"]:
        run = p[mode]["run"]
        what = modes.CUPS[run["cup"]][0] if mode == "cup" else modes.TOWERS[run["tower"]][0]
        token, cost = step_of(mode, p), "You'd start again from the beginning."
    else:
        return tv.redirect(f"/{mode}")
    return render(request, "quit.html", account=acct, mode=mode, what=what, token=token, cost=cost)


@tv.posted
def quit_(request, form):
    acct = require_account(request)
    store, mode = _store(request), _mode(request)
    token = str(form.get("what", ""))
    with store.transaction():
        g = load(store, acct.id, mode)
        if g:
            if g["phase"] != "over" and token == g["id"]:
                g["won"] = False
                _end(store, acct.id, g)
                store.save_game(acct.id, kind_of(mode), g)
            return tv.redirect(f"/{mode}")
        p = progress(store, acct.id)
        if mode in ("cup", "tower") and p[mode]["run"] and token == step_of(mode, p):
            p[mode]["run"] = None
            store.save_game(acct.id, PROGRESS_KIND, p)
        return tv.redirect(f"/{mode}")


def last_hand(request):
    acct = require_account(request)
    mode = _mode(request)
    g = load(_store(request), acct.id, mode)
    label = "Results" if g and g["phase"] == "over" else "Table"
    return tv.last_hand_page(request, acct, g, f"/{mode}", f"/{mode}", label)


def stats(request):
    acct = require_account(request)
    mode = _mode(request)
    return tv.stats_page(request, acct, load(_store(request), acct.id, mode), f"/{mode}")


def records(store, account_id) -> list[tuple[str, str]]:
    """The profile's Modes page."""
    p = progress(store, account_id)
    a = p["adventure"]["won"]
    return [("Chapters won", f"{len(a)} of {len(modes.CHAPTERS)}"),
            ("Without a helper", str(sum(1 for v in a.values() if v == "clean"))),
            *((name, f"won {times(p['cup']['won'][k])}" if k in p["cup"]["won"] else "–")
              for k, (name, *_) in modes.CUPS.items()),
            ("Towers climbed", f"{len(p['tower']['won'])} of {len(modes.TOWERS)}"),
            ("Twists won", f"{len(p['mix']['won'])} of {len(modes.TWISTS)}")]


routes = [Route("/modes", menu), Route("/adventure/map", adventure_map)]
for _m in modes.MODES:
    routes += [
        Route(f"/{_m}", page),
        Route(f"/{_m}/start", start, methods=["POST"]),
        Route(f"/{_m}/act", act, methods=["POST"]),
        Route(f"/{_m}/next", next_hand, methods=["POST"]),
        Route(f"/{_m}/help", help_, methods=["POST"]),
        Route(f"/{_m}/done", done, methods=["POST"]),
        Route(f"/{_m}/last", last_hand),
        Route(f"/{_m}/stats", stats),
        Route(f"/{_m}/quit", quit_page, methods=["GET"]),
        Route(f"/{_m}/quit", quit_, methods=["POST"]),
    ]
