"""Liar's dice at the Short Deck (deck.py): Rules and bots: einkpoker/dice.py; words: cast.py.

You are seat 0 and three others sit round the table. A round is dealt, bid and shown; whoever is wrong loses a die. The
game ends when you have none left, or nobody else has.
"""
from __future__ import annotations

import secrets

from einkpoker import dice
from einkpoker.web import cast

TABLE = cast.DICE
TEMPLATE = "dice.html"
VERSION = 2
COUNTS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
          "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen", "twenty")
FACES = ("", "one", "two", "three", "four", "five", "six")


def say(n: int, face: int) -> str:
    """"three fives", "one six"."""
    return f"{COUNTS[n]} {FACES[face]}{'' if n == 1 else 'es' if face == 6 else 's'}"


def cap(s: str) -> str:
    return s[0].upper() + s[1:]


# --- the game ------------------------------------------------------------------------------------------------------
def spec_of(g) -> dict:
    return TABLE["games"][g["at"]]


def new_game(at: int, rng) -> dict:
    spec = TABLE["games"][at]
    g = {"v": VERSION, "id": secrets.token_hex(4), "at": at, "hand": 0, "seq": 0,
         "left": [spec["dice"]] * (1 + len(spec["seats"]))}
    deal(g, 0, rng)
    return g


def deal(g, first: int, rng):
    """Everybody rolls. `first` starts, or whoever is next if they're out."""
    seats = len(g["left"])
    g.update(hand=g["hand"] + 1, seq=g["seq"] + 1, phase="play", hands=[dice.roll(n, rng) for n in g["left"]],
             bid=None, by=None, doubter=None, loser=None, said=[""] * seats, named=[[] for _ in range(seats)],
             turn=next(s % seats for s in range(first, first + seats) if g["left"][s % seats]))
    bots(g, rng)


def bots(g, rng):
    """Everybody's turn until it's yours, or somebody doubts."""
    while g["phase"] == "play" and g["turn"]:
        s = g["turn"]
        if g["left"][s]:
            bot(g, s, rng)
        else:
            g["turn"] = (s + 1) % len(g["left"])


def bot(g, seat: int, rng):
    """One bot's turn. It's given its own dice and what everybody at the table can see, never the other dice."""
    spec, own = spec_of(g), g["hands"][seat]
    who = spec["seats"][seat - 1]
    named = [f for s, faces in enumerate(g["named"]) if s != seat for f in faces]
    bid = dice.decide(own, sum(g["left"]) - len(own), g["bid"], spec["wild"], who["style"], rng, named)
    if not bid:
        return settle(g, seat, rng)
    lines = who["lies" if "lies" in who and dice.is_bluff(own, bid, spec["wild"]) else "bids"]
    make_bid(g, seat, bid, rng.choice(lines).format(b=cap(say(*bid)), l=say(*bid)))


def make_bid(g, seat: int, bid, said: str):
    if bid[1] not in g["named"][seat]:
        g["named"][seat].append(bid[1])
    g["said"][seat] = said
    g.update(bid=list(bid), by=seat, turn=(seat + 1) % len(g["left"]))


def settle(g, doubter: int, rng):
    """Somebody doubted: show the dice, and whoever was wrong loses one."""
    stood = dice.stands(g["bid"], g["hands"], spec_of(g)["wild"])
    g.update(doubter=doubter, loser=doubter if stood else g["by"], phase="result")
    g["left"][g["loser"]] -= 1
    seats = spec_of(g)["seats"]
    g["call"] = rng.choice(seats[doubter - 1]["doubt"]) if doubter else ""
    # The last word goes to whoever lost the die, or if that's you, to whoever won it.
    who = g["loser"] or doubter or g["by"]
    lines = seats[who - 1]
    word = rng.choice(lines["wrong" if g["loser"] else "right"]) if g["left"][who] else lines["out"]
    g["word"] = [lines["name"], word]


def act(g, a: str, rng) -> bool:
    """Your move. False if it isn't one you can make now."""
    if g["phase"] != "play":
        return False
    if a == "doubt":
        if not g["bid"]:
            return False
        settle(g, 0, rng)
    else:
        bid = next((x for x in options(g) if a == key(x)), None)
        if not bid:
            return False
        make_bid(g, 0, bid, cap(say(*bid)))
        bots(g, rng)
    g["seq"] += 1
    return True


def key(bid) -> str:
    return f"b{bid[0]}.{bid[1]}"


def options(g) -> list[tuple[int, int]]:
    return dice.raises(g["bid"], sum(len(h) for h in g["hands"]), spec_of(g)["wild"])


def done(g) -> bool:
    return not g["left"][0] or not any(g["left"][1:])


def won(g) -> bool:
    return g["left"][0] > 0


def next_round(g, rng) -> bool:
    """On from a round that's over. False if the game is."""
    if done(g):
        return False
    deal(g, g["loser"], rng)
    return True


# --- the page ------------------------------------------------------------------------------------------------------
def view(g) -> dict:
    """What the page may show. The others' dice are in it only once a round is over."""
    spec, over = spec_of(g), g["phase"] == "result"
    v = {"wild": spec["wild"], "over": over, "hand": g["hand"], "seq": g["seq"], "id": g["id"], "mine": g["hands"][0],
         "total": sum(len(h) for h in g["hands"]), "face": g["bid"][1] if over else 0,
         "seats": [{"name": who["name"], "n": len(g["hands"][s]), "said": g["said"][s], "last": g["by"] == s,
                    "dice": g["hands"][s] if over else []} for s, who in enumerate(spec["seats"], 1)]}
    if g["bid"]:
        v.update(bid=say(*g["bid"]), by="you" if g["by"] == 0 else name(g, g["by"]))
    if over:
        v.update(result=result_lines(g), done=done(g), won=won(g), call=g["call"],
                 word=spec["won" if won(g) else "lost"] if done(g) else g["word"])
        return v
    opts = options(g)
    n0 = g["bid"][0] if g["bid"] else opts[0][0]
    v["rows"] = [{"n": n, "word": COUNTS[n], "bids": [{"face": f, "key": key((n, f)), "ok": (n, f) in opts,
                                                       "label": say(n, f)} for f in range(1, dice.FACES + 1)]}
                 for n in (n0, n0 + 1) if n <= v["total"]]
    if not g["bid"]:  # the main button when there's nothing to doubt yet: the lowest bid on what you hold most of
        best = max(opts, key=lambda b: (dice.count(g["hands"][0], b[1], spec["wild"]), -b[0], b[1]))
        v["first"] = {"key": key(best), "label": say(*best)}
    return v


def name(g, seat: int) -> str:
    return spec_of(g)["seats"][seat - 1]["name"] if seat else "You"


def result_lines(g) -> list[str]:
    n, f = g["bid"]
    there = sum(dice.count(h, f, spec_of(g)["wild"]) for h in g["hands"])
    loser = g["loser"]
    bidder = "your" if g["by"] == 0 else f"{name(g, g['by'])}'s"
    calls = "You doubted" if g["doubter"] == 0 else f"{name(g, g['doubter'])} doubted"
    verdict = "so the bid was good" if there >= n else "so the bid was too high"
    lost = "lose a die" if loser == 0 else "loses a die"
    out = "" if g["left"][loser] else " and are out" if loser == 0 else " and is out"
    return [f"{calls} {bidder} {say(n, f)}.",
            f"There {'is' if there == 1 else 'are'} {COUNTS[there]}, {verdict}. {name(g, loser)} {lost}{out}."]
