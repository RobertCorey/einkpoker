"""The Short Deck's words: what you read between games, and what the people in it say.

Each passage is a list of paragraphs. "m" is the author's own words (a "cut" marks where some are left out, and a
speech may start or stop partway); "us" is ours, shown in italics so nobody takes it for the author's. `pages` breaks
a passage into pages that fit the screen at the reader's text size, wherever the page happens to fill up, the way a
printed book does.
"""
from __future__ import annotations

import textwrap

# Lines on a page and characters on a line at each text size (render.SIZES), counted for the widest Kindle font.
PAGE = ((16, 48), (14, 44), (12, 40), (11, 36))
GAP = 0.33  # the space after a paragraph, in lines


def pages(blocks, size: int) -> list[list[tuple[str, str]]]:
    rows, cols = PAGE[size]
    out, page, used = [], [], 0.0
    for kind, text in blocks:
        lines = textwrap.wrap(text, cols, break_on_hyphens=False)
        while lines:
            room = int(rows - used)
            if room < 1 or (room == 1 and len(lines) > 1):  # no paragraph starts with one line at a page's foot
                out.append(page)
                page, used = [], 0.0
                continue
            page.append((kind, " ".join(lines[:room])))
            used += min(room, len(lines)) + GAP
            lines = lines[room:]
    while page and page[-1][0] == "cut":
        page.pop()
    return out + [page] if page else out


CUT = ("cut", ". . .")


def _m(*paragraphs):
    return [("m", p) for p in paragraphs]


# Herman Melville, "The Confidence-Man: His Masquerade", New York, 1857. Chapters I and X; VIII and XLII; XLV.
BOARDING = [
    ("us", "The ten of diamonds went aboard a Mississippi steamboat in 1857 and has not been seen since. It is "
           "somewhere in Herman Melville's novel, The Confidence-Man. The slanted words are ours. The rest are his."),
    *_m("At sunrise on a first of April, there appeared, suddenly as Manco Capac at the lake Titicaca, a man in "
        "cream-colors, at the water-side in the city of St. Louis."),
    CUT,
    *_m("In the same moment with his advent, he stepped aboard the favorite steamer Fidele, on the point of starting "
        "for New Orleans. Stared at, but unsaluted, with the air of one neither courting nor shunning regard, but "
        "evenly pursuing the path of duty, lead it through solitudes or cities, he held on his way along the lower "
        "deck until he chanced to come to a placard nigh the captain's office, offering a reward for the capture of a "
        "mysterious impostor, supposed to have recently arrived from the East; quite an original genius in his "
        "vocation, as would appear, though wherein his originality consisted was not clearly given; but what "
        "purported to be a careful description of his person followed."),
    ("us", "You go aboard behind him. By noon the placard is forgotten and the cabin is full."),
    *_m("Stools, settees, sofas, divans, ottomans; occupying them are clusters of men, old and young, wise and "
        "simple; in their hands are cards spotted with diamonds, spades, clubs, hearts; the favorite games are whist, "
        "cribbage, and brag."),
    CUT,
    *_m("“Come, you say you feel genial, let us do as the rest, and have cards.”",
        "“Thank you, I never play cards.”",
        "“A bottle of wine?”",
        "“Thank you, I never drink wine.”",
        "“Cigars?”",
        "“Thank you, I never smoke cigars.”",
        "“Tell stories?”",
        "“To speak truly, I hardly think I know one worth telling.”",
        "“Seems to me, then, this geniality you say you feel waked in you, is as water-power in a land without mills. "
        "Come, you had better take a genial hand at the cards. To begin, we will play for as small a sum as you "
        "please; just enough to make it interesting.”",
        "“Indeed, you must excuse me. Somehow I distrust cards.”"),
    ("us", "Farther along, a country merchant is watching two boys lose at whist to two men in black. He leans over "
           "to the friendly gentleman beside him."),
    *_m("“I confess I am not familiar with such gentry any further than reading about them in the papers—but those two "
        "are—are sharpers, aint they?”",
        "“Far be from us the captious and fault-finding spirit, my dear sir.”"),
    CUT,
    *_m("“A fresh and liberal construction would teach us to regard those four players—indeed, this whole cabin-full "
        "of players—as playing at games in which every player plays fair, and not a player but shall win.”",
        "“Now, you hardly mean that; because games in which all may win, such games remain as yet in this world "
        "uninvented, I think.”"),
    ("us", "But he lets himself be persuaded, as he has been all day. When the gentleman moves on, the merchant turns "
           "to you. He has dice, he has two hats, and he has perfect faith in everyone aboard."),
]

NO_TRUST = [
    ("us", "The merchant shakes your hand. The ten of diamonds? Why, he had it this morning. He lent it to a "
           "gentleman, a most feeling man, and strangely can't recall his face. You ask along the deck. One had a "
           "weed in his hat, one a gray coat, one a big brass plate. They all wanted the same thing. A widow on a "
           "sofa remembers him well."),
    *_m("“By the way, madam, may I ask if you have confidence?”",
        "“Really, sir—why, sir—really—I—”",
        "“Could you put confidence in me for instance?”",
        "“Really, sir—as much—I mean, as one may wisely put in a—a—stranger, an entire stranger, I had almost said,” "
        "rejoined the lady, hardly yet at ease in her affability, drawing aside a little in body, while at the same "
        "time her heart might have been drawn as far the other way."),
    CUT,
    *_m("“Entire stranger!” with a sigh. “Ah, who would be a stranger? In vain, I wander; no one will have confidence "
        "in me.”",
        "“You interest me,” said the good lady, in mild surprise. “Can I any way befriend you?”",
        "“No one can befriend me, who has not confidence.”"),
    CUT,
    *_m("“You are unjust, sir,” rejoins the good lady with heightened interest; “but it may be that something "
        "untoward in your experiences has unduly biased you. Not that I would cast reflections. Believe me, I—yes, "
        "yes—I may say—that—that——”",
        "“That you have confidence? Prove it. Let me have twenty dollars.”",
        "“Twenty dollars!”",
        "“There, I told you, madam, you had no confidence.”",
        "The lady was, in an extraordinary way, touched. She sat in a sort of restless torment, knowing not which way "
        "to turn. She began twenty different sentences, and left off at the first syllable of each."),
    CUT,
    *_m("“Grieve not for that, madam,” rising and folding up the bank-notes. “This is an inconsiderable sum, I admit, "
        "but,” taking out his pencil and book, “though I here but register the amount, there is another register, "
        "where is set down the motive. Good-bye; you have confidence.”"),
    ("us", "It is nearly midnight when you find him, in the barber's shop, looking up at a sign."),
    *_m("“No Trust?” “No trust means distrust; distrust means no confidence. Barber,” turning upon him excitedly, "
        "“what fell suspiciousness prompts this scandalous confession?”"),
    CUT,
    *_m("“Now you speak a little in my line, sir,” said the barber, not unrelieved at this return to plain talk; “that "
        "notification I find very useful, sparing me much work which would not pay. Yes, I lost a good deal, off and "
        "on, before putting that up,” gratefully glancing towards it."),
    ("us", "The gentleman sees you in the mirror. He draws up a stool, puts four dice in his hat, and lays the ten of "
           "diamonds on the counter where you can both see it. In his game, he says, the ones go in disguise. Behind "
           "him the barber points at the sign."),
]

LAMP = [
    ("us", "He lifts his hat. There is nothing left under it. He looks at the empty counter, and at you, with what "
           "would pass on any other face for respect, and slides the card across. Then an old man wanders in, asking "
           "the way to his state-room, and the gentleman rises to help."),
    *_m("“Ah, my way now,” cried the old man, peering before him, “where lies my way to my state-room?”",
        "“I have indifferent eyes, and will show you; but, first, for the good of all lungs, let me extinguish this "
        "lamp.”",
        "The next moment, the waning light expired, and with it the waning flames of the horned altar, and the waning "
        "halo round the robed man's brow; while in the darkness which ensued, the cosmopolitan kindly led the old man "
        "away. Something further may follow of this Masquerade."),
    ("us", "That is the end of the book. The ten of diamonds is in your pocket. The deck has 46 cards now, and six are "
           "still out."),
]

MELVILLE = {
    "title": "The Confidence-Man", "by": "Herman Melville, 1857", "card": "Td", "card_name": "ten of diamonds",
    "chapters": [BOARDING, NO_TRUST, LAMP],
    # Your two games: who, how they play (dice.STYLES), how many dice each, whether ones count as any number.
    "games": [
        {"name": "The merchant", "style": "trusting", "dice": 3, "wild": False,
         "about": "The merchant believes whatever he's told, and he never lies: he only names a number he has.",
         "lost": "The merchant wins, and is sorry about it. He offers you another game at once."},
        {"name": "The gentleman", "style": "swindler", "dice": 4, "wild": True,
         "about": "Ones are in disguise now: they count as whatever number was named, and nobody may name them. And "
                  "the gentleman lies. Listen to how he does it.",
         "lost": "The gentleman keeps the card and is gone before you can stand up. Only the merchant knows him by "
                 "sight, and the merchant wants another game first."},
    ],
}

# What they say with a bid ({b}: "Three fives", {l}: "three fives"). The gentleman speaks SWEET only when he holds none
# of the number he names. That is the tell. The widow's story is where you learn it, and the game never says so.
TRUSTING = ("“{b},” says the merchant, and shows you an honest face.", "“{b}. I'm sure you have some too.”",
            "“I can say {l}, thank goodness.”", "The merchant counts on his fingers. “{b}.”")
PLAIN = ("“{b},” he says.", "“I make it {l}.”", "He looks under his hat. “{b}.”", "“{b}. Your turn, I believe.”")
SWEET = ("“{b}. You have confidence in me, I hope?”",
         "“{b},” he sighs. “Ah, if only strangers would trust one another.”",
         "“{b}. I say it as one who has confidence in you.”", "“{b}. But no one will have confidence in me.”")
