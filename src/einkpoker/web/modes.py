"""What's in the single-player modes: the story, the cups, the towers and the twists. Only data and text; match.py
plays them. All free to enter, and they never touch your chips (docs/design.md section 4).

A match is described by a dict:
  names, styles, stacks   the bots from seat 1 on; stacks has yours first
  level, every            the first blind level (sim.BLIND_LEVELS) and how many hands each level lasts
  goal                    see `goal_text`; the default is to win every chip
  face_up, swaps          twists: one card of every bot is face up; you may swap your cards once a hand
The numbers were set by simulation (a decent bot in your seat, 200 to 300 matches each): it wins about half of the
heads-up matches, a fifth to a half of the bigger ones, and shoving every hand does worse in most.
"""
from __future__ import annotations

WIN = {"t": "win"}


def goal_text(goal: dict) -> str:
    n, hands = goal.get("n"), goal.get("hands")
    return {
        "win": "Win every chip.",
        "chips": f"Reach {n or 0:,} chips within {hands} hands.",
        "outlast": f"Be one of the last {n}.",
        "pots": f"Win {n} pots that see a flop within {hands} hands.",
        "steals": f"Bet after the flop and make everyone fold, {n} times within {hands} hands.",
        "showdowns": f"Win {n} showdowns within {hands} hands.",
        "made": f"Win a showdown with two pair or better within {hands} hands.",
    }[goal["t"]]


# --- Adventure: The Silver Button ----------------------------------------------------------------------------------
LAMPS = 3
WAYSTATIONS = (1, 4, 7)  # chapters you walk back to when your last lamp goes out; reaching one relights all three
STORY = "The Silver Button"
PROLOGUE = (
    "Ten years ago you won the Silver Button, the dealer's button of the best card player on the mountain line. "
    "Then came one bad night at the Summit Hotel, and Madame Voss has kept it ever since.",
    "Tonight the last train is going up. There's a card table at every stop.",
)
LAMP_RULE = ("You carry three lamps. A lost match puts one out. When the last goes out, you walk back to the "
             "waystation below.")

# Helpers bend one rule, once a match (docs/design.md: helpers must change a rule or cost something).
HELPERS = {
    "peek": ("Peek", "see one card of the player with the most in the pot"),
    "swap": ("Swap", "before the flop, trade both your cards for two new ones"),
    "stake": ("Stake", "the first time you go broke, you get 500 chips and play on"),
}

CHAPTERS = (
    {
        "place": "Valley Halt", "names": ["Dot"], "styles": ["station"], "stacks": [1000, 1000], "level": 0, "every": 6,
        "text": "The train is late. Dot, who sells the tickets, deals cards on a suitcase and has never believed a "
                "bluff in her life.",
        "tip": "Dot calls too much. Bet your good hands and don't bluff.",
        "won": "Dot counts what's left of her chips and hands you her pocket mirror. \"Hold it low,\" she says.",
        "helper": "peek",
        "talk": {"up": ["I just had to see it.", "Told you I'd call.", "Any pair will do."],
                 "down": ["I'd call that again.", "Well, now I know.", "Curiosity costs."]},
    },
    {
        "place": "Mill Bridge", "names": ["Abel", "Enoch"], "styles": ["nit", "nit"], "stacks": [1000] * 3,
        "level": 1, "every": 5,
        "text": "Two brothers run the mill and haven't lost a sack of flour in forty years. They play cards the "
                "same way.",
        "tip": "They wait for strong hands. Take the small pots, and get out when they raise.",
        "won": "Enoch folds one last time, out of habit. The train whistles.",
        "talk": {"up": ["Patience.", "We waited for that one.", "Slow and steady."],
                 "down": ["Too rich for us.", "There'll be another.", "Hm."]},
    },
    {
        "place": "The Dining Car", "names": ["Cook", "Baroness", "Purser", "Vicar"],
        "styles": ["station", "lag", "tag", "nit"], "stacks": [1000] * 5, "level": 1, "every": 5,
        "goal": {"t": "outlast", "n": 2},
        "text": "Five chairs, one lamp, and soup sliding across the table at every bend. The conductor will let the "
                "last two players ride on to the signal box.",
        "tip": "You don't need every chip. Let them knock each other out.",
        "won": "The Vicar blesses the pot he didn't win. You step down into the snow with the lamp relit.",
    },
    {
        "place": "Signal Box Nine", "names": ["Fitch"], "styles": ["lag"], "stacks": [1200, 1200], "level": 1,
        "every": 6,
        "text": "Fitch has worked the signals alone all winter and plays as if the line were on fire. He raises "
                "first and looks at his cards later.",
        "tip": "Let him do the betting. Call him down with hands you'd usually fold.",
        "won": "Fitch laughs until he coughs. \"Take these, I've a drawer full,\" he says: two spare cards.",
        "helper": "swap",
        "talk": {"up": ["All clear, full steam!", "Didn't even look.", "Red means go."],
                 "down": ["Again! Again!", "Worth it.", "You looked worried."]},
    },
    {
        "place": "The Snowed-In Inn", "names": ["Greta", "Porter", "Salt"], "styles": ["tag", "station", "lag"],
        "stacks": [700, 1300, 1300, 1300], "level": 1, "every": 6, "goal": {"t": "chips", "n": 1800, "hands": 30},
        "text": "Drifts up to the windows, and all you can afford is the short stack. "
                "Greta wants 1,800 for a sledge to the tunnel.",
        "tip": "With few chips, pick one good spot and put them all in.",
        "won": "Greta counts out the chips twice, then harnesses the dog.",
    },
    {
        "place": "The Tunnel", "names": ["Ilse"], "styles": ["shark"], "stacks": [1000, 1000], "level": 1, "every": 3,
        "text": "Ilse walks the tunnel with one candle, and you play for as long as it burns. She misses nothing.",
        "tip": "The blinds go up every three hands. Waiting loses.",
        "won": "The candle gutters. \"The Voss woman cheats nobody,\" Ilse says. \"She just remembers.\" She slips a "
               "roll of chips into your coat.",
        "helper": "stake",
        "talk": {"up": ["You breathe before you bluff.", "I heard that one coming.", "The candle's shorter."],
                 "down": ["Good.", "I'll remember that.", "Hm. New."]},
    },
    {
        "place": "The Observation Car", "names": ["Colonel", "Pell"], "styles": ["shark", "tag"],
        "stacks": [1200] * 3, "level": 1, "every": 6,
        "text": "Glass on every side and nothing to see but white. The Colonel and his secretary have never lost "
                "to a stranger, and never let one forget it.",
        "tip": "Both of them play well. Steal while they're watching each other.",
        "won": "The Colonel salutes. Pell writes your name in a small book. Ahead, every window of the Summit "
               "Hotel is lit.",
        "talk": {"up": ["Textbook.", "Note that down, Pell.", "As expected."],
                 "down": ["Irregular!", "Strike that, Pell.", "Hm! Well played."]},
    },
    {
        "place": "The Summit Hotel", "names": ["Voss"], "styles": ["boss"], "stacks": [1200, 1800], "level": 1,
        "every": 7,
        "text": "Madame Voss has kept your chair. The Silver Button lies on the green cloth between you. \"I "
                "remember how you play,\" she says. \"Do you?\"",
        "tip": "She learns your habits as you go. Change them.",
        "won": "Madame Voss turns the Silver Button over once and slides it across the cloth. \"Same time next "
               "winter?\" The first train down leaves at dawn. You have time for one more hand.",
        "talk": {"up": ["You did that ten years ago.", "The same old you.", "I've been waiting."],
                 "down": ["That's new.", "Who taught you that?", "Better."]},
    },
)

# --- Cup: three heads-up matches ----------------------------------------------------------------------------------
ROUNDS = ("Quarterfinal", "Semifinal", "Final")
CUPS = {  # key: (name, blurb, the seven bots' styles)
    "paper": ("Paper Cup", "loose and friendly", ("station", "nit", "station", "lag", "nit", "station", "tag")),
    "ink": ("Ink Cup", "solid players", ("tag", "lag", "nit", "tag", "shark", "station", "lag")),
    "silver": ("Silver Cup", "the best bots there are", ("shark", "tag", "boss", "shark", "lag", "tag", "boss")),
}
CUP_MATCH = {"stacks": [1500, 1500], "level": 1, "every": 6}
STRENGTH = {"station": 2, "nit": 3, "lag": 4, "tag": 5, "shark": 6, "boss": 7}  # for the matches you don't play

# --- Tower: five floors, three lives -------------------------------------------------------------------------------
LIVES = 3


def _floor(goal, styles, stacks, level=1, every=6):
    return {"goal": goal, "styles": styles, "stacks": stacks, "level": level, "every": every}


TOWERS = {
    "light": ("Lighthouse", (
        _floor({"t": "pots", "n": 2, "hands": 12}, ["station", "nit"], [1000] * 3),
        _floor({"t": "steals", "n": 2, "hands": 20}, ["nit", "nit"], [1000] * 3),
        _floor({"t": "showdowns", "n": 2, "hands": 15}, ["station", "station"], [1000] * 3),
        _floor({"t": "outlast", "n": 2}, ["station", "lag", "nit"], [800] * 4),
        _floor(WIN, ["lag"], [1000, 1000]),
    )),
    "clock": ("Clock Tower", (
        _floor({"t": "chips", "n": 1600, "hands": 16}, ["station", "tag", "nit"], [800, 1200, 1200, 1200], every=4),
        _floor({"t": "made", "hands": 15}, ["station", "lag"], [1200] * 3, every=5),
        _floor({"t": "steals", "n": 3, "hands": 25}, ["tag", "nit"], [1200] * 3),
        _floor({"t": "outlast", "n": 3}, ["lag", "lag", "station", "tag", "nit"], [600] * 6, every=4),
        _floor(WIN, ["shark"], [1000, 1000], every=4),
    )),
    "mast": ("Radio Mast", (
        _floor({"t": "chips", "n": 1500, "hands": 15}, ["lag", "tag", "shark"], [500, 1200, 1200, 1200], every=4),
        _floor({"t": "steals", "n": 4, "hands": 30}, ["lag", "tag"], [1500] * 3),
        _floor({"t": "showdowns", "n": 2, "hands": 15}, ["station", "shark", "lag"], [1500] * 4),
        _floor(WIN, ["tag", "shark"], [1000] * 3, every=5),
        _floor(WIN, ["boss"], [1000, 1500]),
    )),
}

# --- Mix it up: one match, one twist -------------------------------------------------------------------------------
TWISTS = {  # key: (name, blurb, match)
    "open": ("Face up", "One card of every bot is face up. You start short.",
             {"styles": ["tag", "lag", "shark"], "stacks": [700, 1300, 1300, 1300], "level": 1, "every": 6,
              "face_up": True}),
    "swap": ("Second look", "Swap your cards once a hand. You start short.",
             {"styles": ["shark", "tag"], "stacks": [700, 1300, 1300], "level": 1, "every": 6, "swaps": True}),
    "fast": ("Express", "Six seats, blinds up every three hands.",
             {"styles": ["tag", "station", "lag", "shark", "nit"], "stacks": [1500] * 6, "level": 1, "every": 3}),
    "giant": ("The giant", "One bot has more chips than everyone else.",
              {"styles": ["lag", "station", "tag"], "stacks": [1000, 3500, 1000, 1000], "level": 1, "every": 6}),
    "wild": ("Wild table", "Five bots who raise with anything.",
             {"styles": ["lag"] * 5, "stacks": [1500] * 6, "level": 1, "every": 6}),
    "short": ("Ten blinds", "Everyone has ten big blinds. All in or out.",
              {"styles": ["tag", "shark", "station", "lag"], "stacks": [500] * 5, "level": 2, "every": 6}),
}

MODES = ("adventure", "cup", "tower", "mix")
TITLES = {"adventure": "Adventure", "cup": "Cup", "tower": "Tower", "mix": "Mix it up"}
THINGS = len(CHAPTERS) + len(CUPS) + len(TOWERS) + len(TWISTS)  # everything there is to win in the modes
