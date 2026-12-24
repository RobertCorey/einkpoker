"""The Short Deck's tables (deck.py): who sits at them and what they say.

Everybody here is a famous character, or an author as famous as one, from a text that is out of copyright in the US
(published before 1930), and is the person in that text, not in a later film. The lines are ours. To keep them
sounding like the person, each set is built on habits and phrases from the book named beside it. Write new ones the
same way, with the text open, and keep them short enough to read between two taps.
"""

# --- liar's dice ---------------------------------------------------------------------------------------------------
# style: how they play (dice.STYLES). In "bids", {b} is "Four fives" and {l} is "four fives".
# doubt: calling somebody a liar. right, wrong: after a doubt they won or lost a die by. out: their last die.
QUIXOTE = {  # Don Quixote, tr. Ormsby, 1885: "Lies before me, base clown!", and enchanters to blame for everything
    "name": "Don Quixote", "style": "trusting",
    "bids": ("“{b}, on the faith of a knight.”", "“{b}. I have seen them with these eyes.”",
             "“{b}, in the name of Dulcinea.”", "“{b}. Rocinante himself would say so.”"),
    "doubt": ("“Lies, before me?”", "“Base clown, I doubt it!”"),
    "right": ("“So are wrongs righted.”", "“I had only to look at you.”"),
    "wrong": ("“Some enchanter has been at my dice.”", "“That was my horse's fault, not mine.”"),
    "out": "“The enchanters have won. I go to see to my horse.”",
}
TOM = {  # The Adventures of Tom Sawyer, 1876: "I could lick you with one hand tied behind me", "Less see 'em"
    "name": "Tom Sawyer", "style": "steady",
    "bids": ("“{b}, by jingo.”", "“{b}. I dare you.”", "“{b}, easy.”", "“{b}. Don't you wish you could see?”"),
    "doubt": ("“Shucks! Less see 'em.”", "“You're making that up.”"),
    "right": ("“I could do that with one hand tied behind me.”", "“You bet I knew.”"),
    "wrong": ("“I'd have had it if nobody'd looked.”", "“Well, I let you have that one.”"),
    "out": "“I was tired of it anyway. I'm going a-swimming.”",
}
SCROOGE = {  # A Christmas Carol, 1843: "Humbug!", "Good afternoon!", "I'll retire to Bedlam"
    "name": "Scrooge", "style": "doubter",
    "bids": ("“{b}. Not one more.”", "“{b}, and be quick about it.”", "“{b}. Good afternoon.”",
             "“{b}. I can't afford to be merry.”"),
    "doubt": ("“Humbug!”", "“Bah! Humbug!”"),
    "right": ("“Good afternoon!”", "“I said humbug, and it was.”"),
    "wrong": ("“A poor excuse for picking a man's pocket.”", "“It's humbug still. I won't believe it.”"),
    "out": "“I'll retire to Bedlam.”",
}
ALICE = {  # Alice's Adventures in Wonderland, 1865: "I say what I mean", "there's an atom of meaning in it"
    "name": "Alice", "style": "trusting",
    "bids": ("“{b}, if you please.”", "“I say what I mean, and I mean {l}.”", "“{b}. I counted twice.”",
             "“{b}. It would be rude to say more.”"),
    "doubt": ("“I don't believe there's an atom of truth in it.”", "“What nonsense!”"),
    "right": ("“I thought it was nonsense.”", "“You should say what you mean.”"),
    "wrong": ("“Curiouser and curiouser!”", "“It's really dreadful, the way these dice argue.”"),
    "out": "“Who cares? You're nothing but a box of dice!”",
}
TWAIN = {  # Roughing It, 1872 (the silver mine, the liar at the station) and Life on the Mississippi, 1883
    "name": "Mark Twain", "style": "steady",
    "bids": ("“{b}. I had it from their own lips.”", "“{b}, give or take the truth.”",
             "“{b}. When I was ignorant I'd have said more.”", "“{b}. I've printed worse.”"),
    "doubt": ("“I admire that. I don't believe it, but I admire it.”", "“I've been paid for better lies than that.”"),
    "right": ("“I was in that line of work myself.”", "“It was a good lie. It only wanted dice.”"),
    "wrong": ("“I've paid more to learn less.”", "“Well. Honesty, at this hour.”"),
    "out": "“I used to own a silver mine. I know how to go broke.”",
}
# Silver lies often, and says "lay to that" when he holds none of the number he names, and never otherwise. That is the
# tell, and the game never says so. ("I have a way with me, I have.")
SILVER = {  # Treasure Island, 1883: "Dooty is dooty", "smart as paint", "you may lay to that"
    "name": "Long John Silver", "style": "swindler",
    "bids": ("“{b}, says I.”", "“{b}, by the powers.”", "“{b}, messmates.”", "“Old John makes it {l}.”"),
    "lies": ("“{b}, and you may lay to that.”", "“{b}, my son. You may lay to that.”",
             "“{b}, matey, and you can lay to that.”"),
    "doubt": ("“Avast there! Not in old John's house.”", "“That's a lubber's bid, that is.”"),
    "right": ("“I have a way with me, I have.”", "“Dooty is dooty, messmate.”"),
    "wrong": ("“Shiver my timbers!”", "“Why, you're as smart as paint.”"),
    "out": "“Right you were. I'd sooner have lost the other leg.”",
}

DICE = {
    "name": "Liar's dice", "line": "Scrooge, Mark Twain, Long John Silver", "card": "Td",
    "how": "how_dice.html", "back": False,  # back: losing the second game sends you to the first
    # Your two games: who sits round the table after you, how many dice each, whether ones are wild. scene: before you
    # play. won, lost: who has the last word, and what they say.
    "games": [
        {"name": "The steamboat", "dice": 5, "wild": False, "seats": [QUIXOTE, TOM, SCROOGE],
         "goal": "the last two win",
         "scene": [("", "A riverboat, after dark. The table has a short leg and somebody's Bible under it."),
                   ("Tom Sawyer", "“Say, sit down! It ain't every day a body gets to lie with grown folks watching.”"),
                   ("Don Quixote", "“A knight does not lie. He has sometimes been misinformed.”"),
                   ("Scrooge", "“Humbug. You'll all lie, and I'll say so before you've finished.”"),
                   ("", "Be one of the last two with dice and you win.")],
         "won": ("Tom Sawyer", "“You want the ten of diamonds? A sailor with one leg has it. Keeps an inn. He's awful "
                               "friendly.”"),
         "lost": ("Scrooge", "“No dice? Then good afternoon.”")},
        {"name": "The Spy-glass inn", "dice": 5, "wild": True, "seats": [ALICE, TWAIN, SILVER],
         "goal": "outlast Silver", "outlast": 3,
         "scene": [("Long John Silver", "“Come in, matey! Ones is wild in this house. They pass for any number you "
                                        "please, same as me.”"),
                   ("Alice", "“I shan't pass for anything. I shall say what I think.”"),
                   ("Mark Twain", "“If our host isn't a liar, he has only missed it by the skin of his teeth. "
                                  "Listen to how he talks.”"),
                   ("", "New rule: ones count as whatever number is bid, and nobody can bid ones. Silver has the card. "
                        "Still have dice when his are gone and you win it.")],
         "won": ("Long John Silver", "“Cleaned out, by the powers! Here's your ten of diamonds, fair and square.”"),
         "lost": ("Long John Silver", "“Come again and have a game with John. Nobody more welcome than yourself.”")},
    ],
}

# --- sealed bids ---------------------------------------------------------------------------------------------------
# From The Adventures of Sherlock Holmes, 1892, and The Sign of the Four, 1890: Holmes is languid one minute and a hound
# on the scent the next. Here he looks idle only over a high card and eager only over a low one. That is his tell.
WATSON = ("“About right, I should say,” says Watson, and puts down a card.",
          "Watson thinks it over and puts down a card.",
          "“I have no theory,” says Watson. “Here is my card.”",
          "“Perfectly simple,” says Watson, and puts down a card.")
IDLE = ("Holmes yawns and lets a card fall.", "Holmes lies back with his eyes shut. A card is on the table.",
        "Holmes looks languidly out at Baker Street and drops a card.")
EAGER = ("Holmes leans in, eyes shining, and plays at once.", "Holmes rubs his hands together. His card is down.",
         "Holmes springs up, plays a card and paces the room.")
CALM = ("Holmes puts his fingertips together, then puts down a card.", "Holmes fills his pipe and puts down a card.")

BIDS = {
    "name": "Sealed bids", "line": "Dr. Watson and Sherlock Holmes", "card": "Kc",
    "how": "how_sealed.html", "back": True,
    "games": [  # sly: an ace beats a king, and the bot is the one that studies you (sealed.reader)
        {"name": "Watson", "sly": False,
         "scene": [("", "221B Baker Street. It is raining, and there hasn't been a murder all week."),
                   ("Watson", "“I bid about what a thing is worth, and a little more if I've just lost one. Holmes "
                              "says you could set a clock by me.”"),
                   ("Holmes", "“I said a calendar.”")],
         "won": ("Watson", "“Well played. You had better try Holmes. He has your king of clubs, and he is bored.”"),
         "lost": ("Watson", "“Never mind. Another game? Mrs. Hudson is bringing the tea.”")},
        {"name": "Holmes", "sly": True,
         "scene": [("Holmes", "“You bid like everybody else: what you did last time, you will do again. I merely keep "
                              "count.”"),
                   ("Watson", "“Don't look so glum. He has habits too. I've been writing them down for years.”"),
                   ("", "New rule: an ace beats a king.")],
         "won": ("Holmes", "“I have been beaten four times. This makes five. The king of clubs is yours.”"),
         "lost": ("Holmes", "“It was simplicity itself. Practise on Watson, and come back.”")},
    ],
}
