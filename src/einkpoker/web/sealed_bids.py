"""Sealed bids at the Short Deck (deck.py): Rules and bots: einkpoker/sealed.py; words: cast.py.

Thirteen prizes, one bid each. The other player's card is chosen and saved before you bid, but the page only gets it
once you have. Holmes's manners, which the page does get, give away roughly how high it is.
"""
from __future__ import annotations

import secrets

from einkpoker import sealed
from einkpoker.web import cast

TABLE = cast.BIDS
TEMPLATE = "sealed.html"
VERSION = 1


def new_game(at: int, rng, memory=None) -> dict:
    cards = list(range(1, sealed.TOP + 1))
    g = {"v": VERSION, "id": secrets.token_hex(4), "at": at, "hand": 0, "seq": 0, "you": 0, "him": 0, "mine": cards,
         "his": cards[:], "prizes": rng.sample(cards, len(cards)), "carry": 0, "seen": [], "last": None}
    turn_up(g, rng)
    return g


def turn_up(g, rng):
    """The next prize, and the other player's card, face down."""
    g.update(hand=g["hand"] + 1, seq=g["seq"] + 1, phase="play")
    sly, prize = TABLE["games"][g["at"]]["sly"], g["prizes"][0]
    if sly:
        g["down"] = sealed.reader(g["his"], g["mine"], prize, prize + g["carry"], g["seen"], sly, rng)
        lines = {"high": cast.IDLE, "low": cast.EAGER, "": cast.CALM}[sealed.manner(g["his"], g["down"])]
    else:
        g["down"] = sealed.plodder(g["his"], prize, bool(g["last"]) and g["last"]["took"] == "you", rng)
        lines = cast.WATSON
    g["said"] = rng.choice(lines)


def act(g, a: str, rng) -> bool:
    """Bid the card named `a`. False if you can't."""
    bid = next((c for c in g["mine"] if a == str(c)), None)
    if g["phase"] != "play" or bid is None:
        return False
    down, sly = g.pop("down"), TABLE["games"][g["at"]]["sly"]
    prize = g["prizes"].pop(0)
    worth = prize + g["carry"]
    took = "" if bid == down else "you" if sealed.beats(bid, down, sly) else "him"
    if took:
        g[took] += worth
    g["carry"] = 0 if took else worth
    g["mine"].remove(bid)
    g["his"].remove(down)
    g["seen"].append([prize, bid])
    g["last"] = {"bid": bid, "down": down, "took": took, "worth": worth}
    if g["prizes"]:
        turn_up(g, rng)
    else:
        g.update(phase="result", seq=g["seq"] + 1, said="")
    return True


def next_round(g, rng) -> bool:
    return False  # the only page to move on from is the end of the game


def won(g) -> bool:
    return g["you"] > g["him"]


def last_line(g) -> str:
    x, name = g["last"], TABLE["games"][g["at"]]["name"]
    if not x:
        return ""
    bids = f"You bid {rank(x['bid'])}, {name} bid {rank(x['down'])}."
    if not x["took"]:
        return f"{bids} Nobody takes the {x['worth']}{', so it rides on the next prize' if g['prizes'] else ''}."
    return f"{bids} {'You take' if x['took'] == 'you' else name + ' takes'} {x['worth']}."


def rank(card: int) -> str:
    return sealed.RANKS[card]


def view(g) -> dict:
    """What the page may show: never the card that's face down."""
    spec = TABLE["games"][g["at"]]
    v = {"name": spec["name"], "sly": spec["sly"], "hand": g["hand"], "seq": g["seq"], "id": g["id"], "you": g["you"],
         "him": g["him"], "last": last_line(g), "said": g["said"], "over": g["phase"] == "result", "won": won(g),
         "his": [rank(c) if c in g["his"] else "" for c in range(1, sealed.TOP + 1)]}
    if v["over"]:
        v["word"] = spec["won" if won(g) else "lost"]
        return v
    prize = g["prizes"][0]
    even = sealed.nearest(g["mine"], prize)
    v.update(prize=f"{rank(prize)}d", worth=prize + g["carry"], carry=g["carry"], left=len(g["prizes"]),
             cards=[{"card": c, "rank": rank(c), "ok": c in g["mine"]} for c in range(1, sealed.TOP + 1)],
             even={"card": even, "rank": rank(even)})
    return v
