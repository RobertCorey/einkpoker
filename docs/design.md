# Design: play-money hold'em for e-ink browsers

Status: **approved direction** (rob, 2026-12-20). Name: **Einkpoker**. Decisions: solo vs bots first, **single player only** (rob, 2026-12-22; human multiplayer is dropped, not postponed), launch on a cheap VPS, story campaign brought forward (section 4).
Sources: `docs/research/play-money-poker.md` (how social poker apps work), `kindle-lessons.md` (rob's portal), `test-kindle.md` (real device), `marketing.md` ($250 plan).

## 1. What we're building, in one paragraph
A free poker site that feels like a calm, honest version of Zynga Poker and is built first for the Kindle's browser. You open it and you're already playing: no sign-up, no typing. You climb a ladder of sit-and-gos and cash stakes against clearly labelled bots, and earn titles and trophies. There are no other people at the tables, so nobody waits, and when a hand ends you see everyone's cards. A daily "hand of the day" puzzle gives people a reason to come back and something to share. Chips are free, can't be bought, sold, gifted or cashed out, and there are no ads. It works in any browser, but every screen is designed for a 618x716 e-ink page turned by a right thumb.

## 2. Principles (each one is a test, not a slogan)
1. **One tap, one repaint.** Every action is a form POST then redirect. No animations. A screen fits without scrolling (height <= 696 px at 618 wide in the Kindle stand-in font).
2. **No typing ever required.** No dropdowns, no text input in the game. Bet sizes are buttons.
3. **Right thumb.** The most-used button sits bottom-right, always in the same place.
4. **Honest chips.** Nothing for sale, no prizes, no transfers, no fake "players online". The site says plainly that every other player is a bot (rob dropped per-name "Bot" labels, 2026-12-20).
5. **Status, not chips, is the reward.** Levels, titles and trophies never pay chips.
6. **A stale page is harmless.** Every form carries the hand and action number; old ones do nothing.

## 3. Mapping from social poker apps: keep / adapt / drop
| Social-app concept | Decision | On the Kindle |
|---|---|---|
| Free starting chips, daily bonus | **Keep (Replay numbers)** | 2,500 to start. Daily bonus ramps 500 -> 2,500 over 5 days, resets if you miss a day. |
| "Broke" handling | **Adapt** | Below 500 you can claim a refill to 2,500 once a day. A lifetime **net won** figure ignores refills and bonuses, so the score stays real. |
| Hourly bonuses, spin wheels, slots, post-loss pop-ups, chip shop, ads for chips | **Drop** | These only exist to sell chips, and they drive the "rigged" complaints. |
| Stake rooms unlocked by level | **Adapt** | Stakes unlock by **bankroll** (buy-in <= 20% of bankroll), so you have to manage it. This was rob's explicit ask. |
| XP, levels, titles, badges | **Keep, status only** | Daily XP cap (Replay-style). Badges for behaviour (win a heads-up, survive a bad beat, 7-day streak). |
| Leagues and leaderboards | **Drop** | Single player. Your own records (net won, bb/100 by stake, trophies) are on the profile. |
| Cash tables, 6-max and 9-max | **Adapt** | Solo cash **nights** vs bots, 6-max or heads-up: 60 hands, then you cash out (section 4). No 9-max (it doesn't fit the screen). |
| Sit-and-go | **Keep, as the core** | 2-, 3- and 6-seat SNGs vs bots with a fixed blind schedule (blinds go up every N hands, not by clock), and trophies. A 6-max SNG fits one sitting. |
| Multi-table tournaments | **Later** | Solo, against a field of bots, if it's wanted. |
| Spin & Go multiplier | **Adapt** | A 3-max SNG whose prize multiplier is revealed as text before the deal. The prize is trophy tiers, not chips beyond the buy-in. |
| Fast-fold, multi-tabling | **Drop** | Polling can't reseat players instantly. |
| Action timer, time bank | **Adapt** | No timer: the bots wait for you. |
| Pre-actions (Check/Fold, Call Any) | **Keep, important** | Plus rob's **auto-fold** for the worst X% of hands, opt-in. Folding is offered every turn, even when checking is free. |
| Bet slider | **Drop** | Up to eight preset buttons in size order (docs/research/bet-sizing.md). |
| Hand history | **Keep** | "Last hand" and "My hands" as text pages, ideal on e-ink. This answers the "rigged" complaint directly. |
| Free-text chat, gifts, emotes | **Drop / adapt** | Bot table talk may come from a canned line bank. No gifts. |
| Friends and private tables | **Drop** | Single player. |
| Showing "players online" | **Drop** | Never show a number that isn't true. |
| Certified RNG badge | **Adapt** | Shuffle with a cryptographic random source and publish a hash of the deck before each hand, revealed afterwards in the hand history, so anyone can check the deck wasn't changed. |
| HUD stats | **Keep, basic** | VPIP/PFR and hands beside each player, more on a stats page, counted only from public actions (rob, 2026-12-22). |
| Cards at the end of a hand | **Show all** | Everyone's, folded hands included. Only possible because everyone else is a bot. |
| Hints (pot odds, equity) | **Drop** | rob called them useless or overpowered. Any helpers must change a rule or cost something (e.g. "see one mucked card" costs XP), which suits the story chapters. |

## 4. Modes at launch
1. **Ladder (solo, the core).** Pick a format and a stake from the bankroll-gated list, play against bots, done in 10-30 minutes. The bots are rebuilt from the portal's style ideas (nit, station, LAG, shark, and a boss that adapts), and they must call shoves wide enough that shoving any two cards loses money over time. A simulation test enforces that.
2. **Hand of the day.** One staged spot a day (e.g. "Turn, 2/3 pot bet into you, you hold Qh Jh"). You pick an action; you see the result and how others chose. It's shareable as an image or QR code, and it's the main marketing hook.
3. **The modes** (rob, 2026-12-23, after the main menu of Mario Tennis: "take inspiration from this adventure mode, other modes", all single player). Code: `web/match.py`; story, cups, floors and twists: `web/modes.py`. All are free to enter and never touch chips, so the rewards are XP, the profile's Modes page and the next thing opening up. Losing has to cost something, or shoving every hand is the fastest way through, so there are lamps, lives and knockouts.
   - **Adventure: The Short Deck** (rob, 2026-12-24: "like a poker after dark thing" but a single-player adventure, going through different games with different people at them, who are famous characters, or authors as famous as theirs). Seven cards are missing from the deck and each is won back at its own table: read the rules, beat an easier game, then a rule changes and you play whoever has the card. Code: `web/deck.py`; the people and their lines: `web/cast.py`. Open so far:
     - **Liar's dice** (`dice.py`, `web/liar.py`): four at the table, five dice each. Don Quixote, Tom Sawyer and Scrooge first, where the last two with dice win; then Alice, Mark Twain and Long John Silver with ones wild, where you win by outlasting Silver. A game is about 13 rounds. All of them play one sound way with a slight tilt (rob: "there's basic fundamentals, so it should be like a slight variation"), and playing just as well as they do wins about half the games. Silver has a tell: what he swears to ("you may lay to that") he holds none of, and it's usually false.
     - **Talk between rounds** (`web/tales.py`), because one-line reactions can't carry a person (rob, 2026-12-24). About every other round somebody speaks, on a page of its own: a remark about what just happened, or the next part of a tale they tell from their own book while the others break in. What happened decides who starts (Tom, called a liar, says he's been dead). Tales carry on from game to game, so a loss still gets you the next part. One tap goes on, and "No more talk" turns it off.
     - **Sealed bids** (`sealed.py`, `web/sealed_bids.py`), the old card game Goofspiel: thirteen prizes, one card each for every one, and a card played is gone. Dr. Watson bids what a prize is worth, a little more after losing one. Sherlock Holmes studies how you bid, an ace beats a king, and he looks idle when he bids high and eager when he bids low. Bidding what a prize is worth almost never beats Holmes, thinking about what's left wins about one time in three, and reading his manners about five in six. Lose to him and you start again with Watson.
     - Rules for the people: a text published before 1930, the person as in that text, and lines of our own built on its phrases and habits, short enough to read between taps. No excerpts: a hundred words out of a novel gave neither the book nor a reason to play (rob, 2026-12-24). The game needn't be in the book; when fidelity and fun conflict, fun wins (rob). A new table is a module like those two, its people in `cast.py`, and a line in `deck.GAMES`.
   - **Adventure: The Silver Button.** The hold'em story, listed under The Short Deck until three of its tables are open. Eight chapters up a mountain railway, one kind of opponent each, ending with the boss. Three lamps; lose the last and you walk back to the waystation below (chapters 1, 4 and 7). Winning chapters 1, 4 and 6 earns a helper that bends one rule once a match: Peek (one card of one player), Swap (two new cards before the flop), Stake (500 chips the first time you're broke). A chapter won without one is a clean win.
   - **Cup.** An eight-player knockout, heads-up, three wins in a row. Three cups, each opened by the one before.
   - **Tower.** Five floors, a task on each (win pots, reach a stack, outlast, make bots fold after the flop), three lives a climb. Three towers. Pots taken before the flop don't count, so shoving doesn't climb.
   - **Mix it up.** One match with one twist: one card of every bot face up, a swap every hand, fast blinds, a giant stack, a wild table, ten big blinds.

4. **Cash night** (rob, 2026-12-24: "a sense of beginning and ending", not "an infinite tech demo"). Code: `web/cash.py`. A night is 60 hands, then the table closes. Finish a whole night ahead and you've beaten that room; there are five, one per stake. Getting up early is always allowed and keeps your chips, but doesn't count. The bankroll still gates the stakes.

**The whole game can be finished.** Home counts the challenges beaten: every chapter, cup, tower, twist, cash room and Short Deck table, 27 in all (`home.TO_BEAT`). A new mode should have an end, and add to that count.

## 5. Multiplayer: dropped
rob, 2026-12-22: "pivot to single player experience". The plan for slow tables between people is in this file's git history. Don't build for it: a feature may assume that every opponent is a bot.

## 6. Accounts and login (no typing)
- **Guest first.** The first visit creates an account and a random display name ("Gray Heron 41"), stored as a long-lived cookie. You're playing on the first tap.
- **Keep your account:** Settings, "Link a device" (built: `web/link.py`). One device shows a 6-character code and a QR code, good for 10 minutes and one use. The other types it at `/join`, or scans it, then picks which account both play from then on. So a phone can join the Kindle's account, and a Kindle that lost its cookie gets its account back from the phone, with nothing typed on the Kindle either way. Each device keeps its own token cookie (only its hash is stored). Accounts are never merged, and no chips move. Wrong codes are limited to 10 per network in 10 minutes.
- **Recovery:** email magic link on a phone or computer, then pair again. **Not built: rob has to choose an email service first.** Until then, an account whose every device is lost can't be recovered. What the choice involves (prices checked 2026-12-23):
  - *Service:* [Resend](https://resend.com/pricing.md) is free to 3,000 emails a month and 100 a day, then $20 a month. [Postmark](https://postmarkapp.com/pricing.txt) is free to 100 a month, then $15. [Amazon SES](https://aws.amazon.com/ses/pricing/) is $0.10 per 1,000, with more setup. Resend fits the $0 budget; its daily cap is what could bite on launch day.
  - *Domain first:* magic links need a sending domain with DNS records, so the domain (section 10) has to be bought before this.
  - *Privacy:* it's the first personal data the site would hold, so it needs a short privacy policy that names the service, and a way to delete an address.
  - *Secrets:* an API key, kept in `$EINKPOKER_DATA` or the environment, never in the repo.
- **Display names:** chosen from word lists (no free text to moderate). 18+ self-attestation on the about/rules page.
- **Abuse limits:** guest creation rate-limited per IP. One account per email.

## 7. Screens (each fits 618x716)
Home (the main menu, after Mario Tennis's: your bankroll and challenges beaten, then a picture tile per way to play with how far you've got or "Resume"; the sit-and-go is the main button; tiles are listed in `home.TILES`, art in `_art.html`) · Pick format · Pick stake · **Table** · Hand result · Last hand / My hands · Profile (level, titles, trophies, net won) · Table stats · Link device · Settings (auto-fold %, text size, night mode) · About / FAQ / rules (the chips notice).

The table screen: seats as compact text rows (name, stack, last action, labelled bots), the board and your cards as letters (`Ah Kd`, rob's choice), pot, and a two-row button block at the right edge with the default action bottom-right. Each choice is made on a screen of its own, with no menus layered over the table.

## 8. Fairness and integrity
- The server holds all state. While a hand runs a page has only your own hole cards, except one card that a mode's rule turns up (Peek, Face up); when it's over, everyone's.
- Shuffle: Fisher-Yates driven by `secrets`. Before each hand the server publishes `sha256(deck || salt)` and reveals the deck and salt in the hand history.
- Chip conservation is a tested invariant: every chip in a stack, pot or rake comes from a bonus, a refill or the starting grant, and every movement is a row in a ledger table.
- There's no rake.

## 9. Tech
- **Python 3.12**, **Starlette + Jinja2**, server-rendered HTML with a few lines of ES5 for polling and pre-actions; served by **uvicorn**. Reasons: the earlier engine ideas are in Python, it runs on both the Pi and a VPS, and a real framework handles public-internet concerns (CSRF, cookies) better than stdlib `http.server`.
- **SQLite in WAL mode** for everything, with a ledger table for chips, plus a nightly off-box backup.
- **Engine as a pure library** (`poker/`): cards, evaluator, a hand state machine, side pots, bots. It has no web or database imports, so it's easy to test and to work on in parallel.
- **Tests:** pytest for the engine (property-based with Hypothesis: conservation, side pots, legal actions), HTTP tests, and Playwright browser tests at 618x716 with the Kindle stand-in font for fit and tap layout. Plus `tools/kshot`/`ktap` device checks on the test Kindle, run from the Pi.
- **Device analytics:** a beacon like the portal's (load size, tap x/y, overflow), with no personal data.

## 10. Hosting and budget ($250)
| Item | Cost | Notes |
|---|---|---|
| Domain (.com at Cloudflare Registrar) | ~$11/yr | Einkpoker (e.g. einkpoker.com), if available. |
| VPS (Hetzner CX22 ~€4/mo or DigitalOcean $6/mo) | ~$36 for 6 months | Keeps strangers off the home network and the Pi that runs it. The Pi stays the dev box and runs the device tests. |
| Transactional email (Resend or Postmark free tier) | $0 | Magic links and nudges. |
| AI for bot table-talk lines, generated once offline | ~$10 | No live LLM calls on the hot path. |
| Reddit ads, after organic launch, only if it's working | <= $50 | Google needs social-casino certification; skip it. |
| **Reserve** | ~$143 | |

Until launch everything runs on the Pi (dev, friends over a private network). The VPS comes in milestone M4.

## 11. Naming
**Einkpoker** (rob's pick). "Kindle" stays out of the name, domain and handles (Amazon trademark). Caution: "E Ink" is a registered trademark of E Ink Holdings; "Einkpoker" as one word is descriptive of e-ink screens and likely fine for a free hobby site, but don't style it "E Ink Poker" or use their logo. Check the domain and handles before buying.

## 12. Milestones
- **M0 Setup layer (coordinator, ~1 session):** CLAUDE.md, deny rules, `scripts/check.sh`, the verify skill, Stop hook, CI, branch protection, REVIEW.md, acceptance test skeletons.
- **M1 Playable solo (threads):** engine + bots + table UI + guest accounts + bankroll. Friends can play a 6-max SNG on a Kindle.
- **M2 Career:** economy (bonus, refill, net won), stakes, levels, titles, trophies, hand history and the deck-hash check, settings, auto-fold.
- **M3 Accounts + hand of the day:** device linking, email magic link, puzzle page, share image/QR.
- **Modes** (2026-12-23): Adventure, Cup, Tower, Mix it up, built ahead of M3.
- **M4 Launch:** VPS, domain, FAQ and chips notice, soft launch to friends for 2 weeks, then r/kindle and Show HN posts per `marketing.md`.

## 13. Done means (acceptance tests, written before code)
- Engine: correct hand ranking (including the wheel and kickers), side pots with 3+ all-ins, odd-chip rules, heads-up blinds, and chip conservation over 10k random hands.
- Shove-any-two loses chips against the bot field over 2,000 simulated SNGs.
- Every screen fits 618x716 (and 636x740) in the stand-in font; no horizontal scroll; the primary button's right edge is within 40 px of the screen edge.
- A whole SNG can be played over HTTP with no typing, and a stale form does nothing.
- A guest becomes a linked account by pairing code without typing on the Kindle.
- Device check: the table screen on the test Kindle matches the headless screenshot's layout (no overflow).

## 14. Out of scope
Multiplayer, leaderboards, real money, chip sales, prizes, ads in the app, free-text chat, native apps, 9-max tables, fast-fold.

## 15. Open questions
None blocking. Revisit chip sinks and the bot difficulty curve after friends have played M2.
