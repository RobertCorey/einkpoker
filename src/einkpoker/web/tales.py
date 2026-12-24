"""What the people at the liar's dice table (liar.py) say to each other between rounds: tales told a part at a time over
a game or several, and remarks about what just happened.

A tale is something the teller really did in their own book, retold by them, with the others breaking in. Write a new
one with the text open: keep its facts and a few of its phrases, and put the rest in the teller's mouth. A part is one
page on the Kindle at every text size (tests/web/test_deck.py), so four or five short turns.

`when` is what sets it off, about the round that just ended (liar.happened):
  "called X"  X's bid was doubted       "caught X"  and it was false      "wrong X"  X doubted a bid that was true
  "out X"     X lost their last die     "one X"     X is down to one die  "lost"     anybody lost a die
  "you two"   you lost two running      "you right" you caught somebody   "swore X"  X was caught in one of their lies
X is a name or "you". A tale starts with `hook` when that happens. After a couple of quiet rounds it starts anyway, with
`cold`.
"""

STEAMBOAT = {
    "tales": [
        {"title": "Tom's funeral", "who": "Tom Sawyer", "when": "called Tom Sawyer",  # Tom Sawyer, ch. 13-17
         "hook": "“You think THAT was a lie? I've been dead. Ask anybody in St. Petersburg.”",
         "cold": "“Did I say I've been dead? Ask anybody in St. Petersburg.”",
         "parts": [
             [("Scrooge", "“I shall ask nobody. Dead of what?”"),
              ("Tom Sawyer", "“Drowned. Me and Joe Harper and Huck Finn. We'd only gone to Jackson's Island to be "
                             "pirates. "
                             "They fired a cannon off the ferryboat to make us float up. We watched 'em do it.”"),
              ("Don Quixote", "“And you did not call out to them?”"),
              ("Tom Sawyer", "“And spoil it?”")],
             [("Tom Sawyer", "“So one night I swum back to leave Aunt Polly a note, saying we warn't dead.”"),
              ("Scrooge", "“Then she had her note, and there's an end of it.”"),
              ("Tom Sawyer", "“Well. I was under the bed, and I heard her say when the funeral was.”"),
              ("Scrooge", "“You put the note back in your pocket.”"),
              ("Tom Sawyer", "“I put the note back in my pocket. I kissed her, though. She was asleep.”")],
             [("Tom Sawyer", "“Sunday the church was as full as it ever got. The preacher told what fine boys we'd "
                             "been. I "
                             "never knew the half of it.”"),
              ("Don Quixote", "“And where were you?”"),
              ("Tom Sawyer", "“Up in the gallery nobody uses. Huck wanted to leave. He ain't used to being praised.”"),
              ("Scrooge", "“What did it all cost?”"),
              ("Tom Sawyer", "“I didn't ask.”"),
              ("Scrooge", "“No. Nobody ever does.”")],
             [("Tom Sawyer", "“So right when they're all crying, the preacher too, we come up the aisle. Me, then Joe, "
                             "then "
                             "Huck in his rags.”"),
              ("Don Quixote", "“And the lady your aunt?”"),
              ("Tom Sawyer", "“She about smothered me. But nobody went to Huck. So I said it ain't fair, somebody's "
                             "got to "
                             "be glad to see Huck.”"),
              ("Scrooge", "“Hm.”"),
              ("Tom Sawyer", "“What?”"),
              ("Scrooge", "“Nothing. Roll the dice.”")]]},
        {"title": "The giants", "who": "Don Quixote", "when": "called Don Quixote",  # Don Quixote, part 1, ch. 8
         "hook": "“You doubt my word? So did Sancho, on the morning of the giants.”",
         "cold": "“This puts me in mind of the morning I met the giants.”",
         "parts": [
             [("Tom Sawyer", "“What giants?”"),
              ("Don Quixote", "“Thirty of them, or forty, standing on the plain, with arms two leagues long. My squire "
                              "looked "
                              "where I pointed, and saw windmills.”"),
              ("Scrooge", "“How many of them had sails?”"),
              ("Don Quixote", "“All of them.”")],
             [("Don Quixote", "“I told Sancho to stand aside and pray, if he was afraid. Then I commended myself to my "
                              "lady "
                              "Dulcinea, and charged.”"),
              ("Tom Sawyer", "“All by yourself? Bully! What'd they do?”"),
              ("Don Quixote", "“A breeze sprang up, and they began to wave their arms.”"),
              ("Scrooge", "“As windmills will.”"),
              ("Don Quixote", "“As giants will, sir, when they are frightened.”")],
             [("Don Quixote", "“I put my lance into the first of them. He broke it to pieces, and threw me and my "
                              "horse "
                              "across the plain.”"),
              ("Tom Sawyer", "“I'd have gone round behind him.”"),
              ("Don Quixote", "“A giant of that kind has no behind. I looked.”"),
              ("Scrooge", "“And what does a lance cost?”")],
             [("Tom Sawyer", "“So they were windmills.”"),
              ("Don Quixote", "“By then, yes. There is an enchanter who hates me. He had already carried off my "
                              "library. When "
                              "he saw that I was winning, he turned the giants into mills, to rob me of the glory.”"),
              ("Scrooge", "“You were on your back.”"),
              ("Don Quixote", "“He is very quick.”"),
              ("Scrooge", "“I have clients who explain their debts that way.”"),
              ("Don Quixote", "“And do they pay?”"),
              ("Scrooge", "“They do.”")]]},
        {"title": "The door knocker", "who": "Scrooge", "when": "wrong Scrooge",  # A Christmas Carol, stave 1
         "hook": "“I am not myself. I saw a face in my door knocker last night.”",
         "cold": "“Since nobody asks: I saw a face in my door knocker last night.”",
         "parts": [
             [("Tom Sawyer", "“Whose?”"),
              ("Scrooge", "“My partner's. Marley. There was a light about it, like a bad lobster in a dark cellar.”"),
              ("Tom Sawyer", "“What did he say?”"),
              ("Scrooge", "“He was a door knocker. He said nothing. Besides, he has been dead these seven years.”")],
             [("Don Quixote", "“And you went in?”"),
              ("Scrooge", "“It is my door. I looked behind it first, in case the back of his head was there. There "
                          "were "
                          "screws.”"),
              ("Tom Sawyer", "“I'd have run.”"),
              ("Scrooge", "“I went over the rooms. Nobody under the table. Nobody under the bed. Nobody in my "
                          "dressing-gown.”"),
              ("Tom Sawyer", "“You looked in your dressing-gown?”"),
              ("Scrooge", "“It was hanging in a suspicious attitude.”")],
             [("Scrooge", "“Then every bell in the house began to ring, and something came up from the cellar, "
                          "dragging a "
                          "chain. It walked through my door. I had locked that door twice.”"),
              ("Don Quixote", "“An enchanter!”"),
              ("Scrooge", "“A man of business. The chain was cash-boxes, keys, padlocks and ledgers. I could look "
                          "through his "
                          "waistcoat and see the buttons on the back of his coat.”")],
             [("Tom Sawyer", "“So what'd you do?”"),
              ("Scrooge", "“I told him he was an undigested bit of beef. A blot of mustard. A crumb of cheese.”"),
              ("Don Quixote", "“To his face!”"),
              ("Scrooge", "“There was more of gravy than of grave about him, and I said so.”"),
              ("Tom Sawyer", "“What'd he say to that?”"),
              ("Scrooge", "“That there are three more coming. The first is due when the bell strikes one. What time is "
                          "it?”")]]},
    ],
    "remarks": [
        {"when": "out Don Quixote", "lines": [
            ("Don Quixote", "“I am unhorsed.”"),
            ("Tom Sawyer", "“You can hold my dice for me, if you want.”"),
            ("Don Quixote", "“As your squire? I have never seen it from that side.”"),
            ("Scrooge", "“It pays worse.”")]},
        {"when": "out Tom Sawyer", "lines": [
            ("Scrooge", "“Go home to bed, boy.”"),
            ("Tom Sawyer", "“I can't. I ain't supposed to be out of it.”")]},
        {"when": "out Scrooge", "lines": [
            ("Scrooge", "“Ruined, at my age, by a boy and a madman.”"),
            ("Don Quixote", "“Which of us is the madman?”"),
            ("Tom Sawyer", "“Well, I'm twelve or so.”")]},
        {"when": "one you", "lines": [
            ("Don Quixote", "“One die! I set out once with one lance.”"),
            ("Tom Sawyer", "“What happened to it?”"),
            ("Don Quixote", "“Play, friend. Play.”")]},
        {"when": "you two", "lines": [
            ("Tom Sawyer", "“Want to know what I do when I'm losing?”"),
            ("Scrooge", "“You lie.”"),
            ("Tom Sawyer", "“I lie better.”")]},
        {"when": "caught Tom Sawyer", "lines": [
            ("Scrooge", "“In my counting-house you would lose your situation for that.”"),
            ("Tom Sawyer", "“I'd have to get it first. What's it pay?”"),
            ("Scrooge", "“Fifteen shillings a week.”"),
            ("Tom Sawyer", "“Then I'd lose it on purpose.”")]},
        {"when": "caught Don Quixote", "lines": [
            ("Don Quixote", "“I bid what I saw. What was there is another matter.”"),
            ("Scrooge", "“It is the only matter.”"),
            ("Don Quixote", "“You have never been in love, sir.”"),
            ("Scrooge", "“Once. It didn't balance.”")]},
        {"when": "wrong Scrooge", "lines": [
            ("Tom Sawyer", "“You said humbug, and it was true!”"),
            ("Scrooge", "“It was true by accident.”"),
            ("Don Quixote", "“So are most things, sir.”")]},
        {"when": "you right", "lines": [
            ("Scrooge", "“Very well said. No waste about it.”"),
            ("Tom Sawyer", "“He likes you. I'd watch out for that.”")]},
    ],
}

SPY_GLASS = {
    "tales": [
        {"title": "The leg", "who": "Long John Silver", "when": "lost",  # Treasure Island, ch. 7, 10, 11, 31
         "hook": "“Don't take on about a die, matey. I lost a leg.”",
         "cold": "“You'll have been wondering about the leg.”",
         "parts": [
             [("Alice", "“How did you come to lose it?”"),
              ("Long John Silver", "“A broadside, missy, when I was quartermaster to Cap'n Flint. Old Pew lost his "
                                   "eyes by the "
                                   "same one.”"),
              ("Mark Twain", "“I heard you lost it in the Navy, serving under Admiral Hawke.”"),
              ("Long John Silver", "“That's how I tells it to squires.”")],
             [("Long John Silver", "“It was a master surgeon as took it off. Out of college and all. Latin by the "
                                   "bucket.”"),
              ("Alice", "“Did it hurt very much?”"),
              ("Long John Silver", "“I hadn't the Latin to say, missy.”"),
              ("Mark Twain", "“What became of him?”"),
              ("Long John Silver", "“Hanged like a dog at Corso Castle, and dried in the sun with the rest. I never "
                                   "went in "
                                   "for Latin.”")],
             [("Alice", "“Was Captain Flint a nice man?”"),
              ("Long John Silver", "“There was some that was feared of Pew, and some that was feared of Flint. Flint "
                                   "his own "
                                   "self was feared of me.”"),
              ("Mark Twain", "“He tells that to children.”"),
              ("Long John Silver", "“Flint went ashore once with his gold and six men to bury it. He come back by "
                                   "himself, in "
                                   "a little boat.”"),
              ("Alice", "“But where were the six?”"),
              ("Long John Silver", "“That's what we asked him.”")],
             [("Alice", "“Did anybody ever find the gold?”"),
              ("Long John Silver", "“My parrot's named for the Cap'n. ‘Pieces of eight!’ she says. ‘Pieces of eight!’ "
                                   "All "
                                   "night, till I puts a cloth on her.”"),
              ("Alice", "“Perhaps she knows where it is.”"),
              ("Long John Silver", "“If she did, missy, would I be keeping an inn?”"),
              ("Mark Twain", "“I notice he didn't say no.”")]]},
        {"title": "Smiley's frog", "who": "Mark Twain", "when": "caught",  # The Celebrated Jumping Frog
         "hook": "“That was a bet Jim Smiley would have made. He'd bet on anything.”",
         "cold": "“I once heard about a man named Jim Smiley, who'd bet on anything.”",
         "parts": [
             [("Mark Twain", "“If there were two birds on a fence, he'd bet you which one would fly first. When the "
                             "parson's "
                             "wife was sick he offered two and a half that she wouldn't get well.”"),
              ("Alice", "“How horrid! He said it to the parson?”"),
              ("Mark Twain", "“The parson had just told him she was better. Smiley said it before he thought.”"),
              ("Long John Silver", "“Did he get any takers?”")],
             [("Mark Twain", "“He caught a frog one day, and said he'd educate him. For three months he did nothing "
                             "but sit in "
                             "his back yard and teach that frog to jump.”"),
              ("Alice", "“What was his name?”"),
              ("Mark Twain", "“Daniel Webster.”"),
              ("Alice", "“I meant the frog's.”"),
              ("Mark Twain", "“So did I.”")],
             [("Mark Twain", "“A stranger looked in the box and said, ‘I don't see no points about that frog that's "
                             "any "
                             "better than any other frog.’ Smiley put up forty dollars. The stranger was sorry, but he "
                             "hadn't "
                             "got a frog. So Smiley said, hold mine, and I'll go to the swamp and get you one.”"),
              ("Long John Silver", "“He never left it with him.”"),
              ("Mark Twain", "“He did.”"),
              ("Long John Silver", "“Oh, matey.”")],
             [("Mark Twain", "“The stranger got a teaspoon and filled Daniel with quail shot, pretty near up to his "
                             "chin. Then "
                             "they set the two of them down and gave the word. The new frog hopped off. Daniel heaved, "
                             "and "
                             "shrugged, and stayed where he was.”"),
              ("Alice", "“Poor thing!”"),
              ("Mark Twain", "“And the man took the forty dollars, and said it again at the door. ‘I don't see no "
                             "points about "
                             "that frog.’”"),
              ("Long John Silver", "“I know that man.”"),
              ("Mark Twain", "“I expect you see him when you shave.”")]]},
        {"title": "The stolen tarts", "who": "Alice", "when": "called Alice",  # Alice in Wonderland, ch. 11-12
         "hook": "“I don't think that's fair. It's just like the trial.”",
         "cold": "“I was at a trial once where the rules were worse than these.”",
         "parts": [
             [("Mark Twain", "“Who was up?”"),
              ("Alice", "“The Knave of Hearts. He'd stolen some tarts. They were on a table in the middle of the "
                        "court.”"),
              ("Long John Silver", "“All of 'em? Then where's the crime?”"),
              ("Alice", "“The jury were writing down their own names, in case they forgot them before the end.”"),
              ("Mark Twain", "“I've reported on that jury.”")],
             [("Alice", "“The first witness was the Hatter, and he'd brought his tea. The King told him not to be "
                        "nervous, or "
                        "he'd have him executed on the spot.”"),
              ("Long John Silver", "“That'd steady a man.”"),
              ("Alice", "“He bit a piece out of his teacup.”"),
              ("Mark Twain", "“What did he know about the tarts?”"),
              ("Alice", "“Nothing. So the jury wrote down three dates, and added them up, and turned the answer into "
                        "shillings and pence.”")],
             [("Alice", "“Then it was my turn, and I'd begun to grow. The King read out Rule Forty-two. All persons "
                        "more than "
                        "a mile high must leave the court.”"),
              ("Mark Twain", "“Were you a mile high?”"),
              ("Alice", "“Certainly not. And he'd only just written it. He said it was the oldest rule in the book, so "
                        "I said "
                        "it ought to be Number One.”"),
              ("Long John Silver", "“You'd have made a sea-lawyer, missy.”")],
             [("Alice", "“The Queen wanted the sentence first and the verdict afterwards.”"),
              ("Mark Twain", "“I've worked for editors like that.”"),
              ("Alice", "“I said it was nonsense, and she shouted, ‘Off with her head!’ And nobody moved, because they "
                        "were "
                        "only a pack of cards. They all flew up at me, and I woke.”"),
              ("Long John Silver", "“And who got the tarts?”"),
              ("Alice", "“Do you know, nobody ever asked.”")]]},
    ],
    "remarks": [
        {"when": "out Alice", "lines": [
            ("Alice", "“I've gone out altogether, like a candle.”"),
            ("Mark Twain", "“What does the flame look like afterwards?”"),
            ("Alice", "“I tried to think of that the last time.”")]},
        {"when": "out Mark Twain", "lines": [
            ("Long John Silver", "“There's a glass of rum for them as goes out.”"),
            ("Mark Twain", "“Then I've been playing this wrong.”")]},
        {"when": "swore Long John Silver", "lines": [
            ("Mark Twain", "“You swore to that one.”"),
            ("Long John Silver", "“I swears to all sorts, messmate. It's a manner of speaking.”"),
            ("Alice", "“You should say what you mean.”"),
            ("Long John Silver", "“And where'd be the game in that?”")]},
        {"when": "one Long John Silver", "lines": [
            ("Mark Twain", "“One die and one leg. He's running out of everything but parrot.”"),
            ("Long John Silver", "“A man with one of a thing looks after it.”")]},
        {"when": "one you", "lines": [
            ("Alice", "“You've only one left. You must be very careful of it.”"),
            ("Mark Twain", "“One's plenty. I came into the world with less.”")]},
        {"when": "you two", "lines": [
            ("Long John Silver", "“You've a good honest face, matey.”"),
            ("Mark Twain", "“He means it kindly. He means to have the rest of your dice by ten o'clock.”")]},
        {"when": "caught Alice", "lines": [
            ("Long John Silver", "“Why, missy! That was a lie.”"),
            ("Alice", "“It was a guess that came out wrong.”"),
            ("Mark Twain", "“That's how I got into newspapers.”")]},
        {"when": "caught Mark Twain", "lines": [
            ("Alice", "“You made that up!”"),
            ("Mark Twain", "“I remembered it a little before it happened.”")]},
        {"when": "you right", "lines": [
            ("Long John Silver", "“I see it when you come in. Sharp, I says.”"),
            ("Mark Twain", "“He said that to the last one.”"),
            ("Alice", "“What happened to the last one?”"),
            ("Long John Silver", "“Roll up, roll up!”")]},
    ],
}
