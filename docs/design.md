# Design: play-money hold'em for e-ink browsers

Status: **approved direction** (rob, 2026-12-20). Name: **Einkpoker**. Decisions: solo vs bots first, **human multiplayer cut for now** (no-limit when it returns), launch on a cheap VPS, story campaign after launch.
Sources: `docs/research/play-money-poker.md` (how social poker apps work), `kindle-lessons.md` (rob's portal), `test-kindle.md` (real device), `marketing.md` ($250 plan).

## 1. What we're building, in one paragraph
A free poker site that feels like a calm, honest version of Zynga Poker and is built first for the Kindle's browser. You open it and you're already playing: no sign-up, no typing. You climb a ladder of sit-and-gos and cash stakes against clearly labelled bots, and earn titles and trophies. Slow tables against real people may come later. A daily "hand of the day" puzzle gives people a reason to come back and something to share. Chips are free, can't be bought, sold, gifted or cashed out, and there are no ads. It works in any browser, but every screen is designed for a 618x716 e-ink page turned by a right thumb.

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
| Leagues and leaderboards | **Adapt** | A weekly leaderboard per stake tier by net won, for humans only. A trophy, no chips. |
| Cash tables, 6-max and 9-max | **Adapt** | Solo cash tables vs bots: heads-up, 3-max, 6-max. No 9-max (it doesn't fit the screen). |
| Sit-and-go | **Keep, as the core** | 2-, 3- and 6-seat SNGs vs bots with a fixed blind schedule (blinds go up every N hands, not by clock), and trophies. A 6-max SNG fits one sitting. |
| Multi-table tournaments | **Later** | A weekly slow MTT across correspondence tables, once there are players. |
| Spin & Go multiplier | **Adapt** | A 3-max SNG whose prize multiplier is revealed as text before the deal. The prize is trophy tiers, not chips beyond the buy-in. |
| Fast-fold, multi-tabling | **Drop** | Polling can't reseat players instantly. |
| Action timer, time bank | **Adapt** | No timer against bots. Correspondence tables use an action clock in hours (section 5). |
| Pre-actions (Check/Fold, Call Any) | **Keep, important** | Plus rob's **auto-fold** for the worst X% of hands, opt-in. Folding is offered every turn, even when checking is free. |
| Bet slider | **Drop** | Use preset buttons: Min, 1/2 pot, Pot, All-in. |
| Hand history | **Keep** | "Last hand" and "My hands" as text pages, ideal on e-ink. This answers the "rigged" complaint directly. |
| Free-text chat, gifts, emotes | **Drop / adapt** | Bot table talk comes from a canned line bank. Humans get a few canned phrases ("nice hand", "gl"). No gifts, because gifting is the main way chips get dumped to another account. |
| Friends and private tables | **Later** | Invite link plus QR code to a private correspondence table. |
| Showing "players online" | **Drop** | Never show a number that isn't true. |
| Certified RNG badge | **Adapt** | Shuffle with a cryptographic random source and publish a hash of the deck before each hand, revealed afterwards in the hand history, so anyone can check the deck wasn't changed. |
| Hints (pot odds, equity) | **Drop** | rob called them useless or overpowered. Any helpers must change a rule or cost something (e.g. "see one mucked card" costs XP), which suits the story chapters. |

## 4. Modes at launch
1. **Ladder (solo, the core).** Pick a format and a stake from the bankroll-gated list, play against bots, done in 10-30 minutes. The bots are rebuilt from the portal's style ideas (nit, station, LAG, shark, and a boss that adapts), and they must call shoves wide enough that shoving any two cards loses money over time. A simulation test enforces that.
2. **Hand of the day.** One staged spot a day (e.g. "Turn, 2/3 pot bet into you, you hold Qh Jh"). You pick an action; you see the result and how others chose. It's shareable as an image or QR code, and it's the main marketing hook.
3. **Correspondence tables (humans + labelled bots): cut for now** (rob, 2026-12-20). When they come back they're **no-limit** (rob's choice). Accounts, the ledger and the table engine stay multi-seat so adding them later doesn't need a rewrite.
4. **Story (later).** A short campaign in the spirit of the portal's "Last Ferry", with rule-bending helpers. Optional; it's what rob liked most.

## 5. Correspondence tables (async multiplayer): LATER, kept here as the plan
- **Action clock:** 12 hours per action by default (options 1 h, 4 h, 24 h). On timeout: check if free, otherwise fold. After 2 timeouts in a row, the player is sat out and owes no blinds while away.
- **Pre-actions** let a player answer before their turn ("call up to X", "check/fold"), so most streets move without waiting.
- **Quiet hours:** optional per table (overnight freeze), as on board-game sites.
- **Bot backfill:** an empty seat after 10 minutes gets a labelled bot ("Bot · Mabel"). A human joining replaces it at the next hand. Bots never see hidden cards; this is stated in the FAQ.
- **"Your move" signal:** the home page lists the tables waiting on you. Optional email nudges ("3 tables waiting"), at most one a day, for accounts with an email.
- **Live updates:** polling every 6 s while a table page is open, as on the portal. Chromium 80 on the device has WebSocket/EventSource, so push updates are a later experiment; they're not needed for slow tables.

## 6. Accounts and login (no typing)
- **Guest first.** The first visit creates an account and a random display name ("Gray Heron 41"), stored as a long-lived cookie. You're playing on the first tap.
- **Keep your account:** Settings, "Link a device" (built: `web/link.py`). One device shows a 6-character code and a QR code, good for 10 minutes and one use. The other types it at `/join`, or scans it, then picks which account both play from then on. So a phone can join the Kindle's account, and a Kindle that lost its cookie gets its account back from the phone, with nothing typed on the Kindle either way. Each device keeps its own token cookie (only its hash is stored). Accounts are never merged, and no chips move. Wrong codes are limited to 10 per network in 10 minutes.
- **Recovery:** email magic link on a phone or computer, then pair again. **Not built: rob has to choose an email service first.** Until then, an account whose every device is lost can't be recovered. What the choice involves (prices checked 2026-12-23):
  - *Service:* [Resend](https://resend.com/pricing.md) is free to 3,000 emails a month and 100 a day, then $20 a month. [Postmark](https://postmarkapp.com/pricing.txt) is free to 100 a month, then $15. [Amazon SES](https://aws.amazon.com/ses/pricing/) is $0.10 per 1,000, with more setup. Resend fits the $0 budget; its daily cap is what could bite on launch day.
  - *Domain first:* magic links need a sending domain with DNS records, so the domain (section 10) has to be bought before this.
  - *Privacy:* it's the first personal data the site would hold, so it needs a short privacy policy that names the service, and a way to delete an address.
  - *Secrets:* an API key, kept in `$EINKPOKER_DATA` or the environment, never in the repo.
- **Display names:** chosen from word lists (no free text to moderate). 18+ self-attestation on the about/rules page.
- **Abuse limits:** guest creation rate-limited per IP. Leaderboards require a linked account. One account per email.

## 7. Screens (each fits 618x716)
Home (your bankroll, "Play" as the main button, tables waiting on you, hand of the day) · Pick format · Pick stake · **Table** · Hand result · Last hand / My hands · Profile (level, titles, trophies, net won) · Leaderboard · Link device · Settings (auto-fold %, text size, night mode) · About / FAQ / rules (the chips notice).

The table screen: seats as compact text rows (name, stack, last action, labelled bots), the board and your cards as letters (`Ah Kd`, rob's choice), pot, and a two-row button block at the right edge with the default action bottom-right. Each choice is made on a screen of its own, with no menus layered over the table.

## 8. Fairness and integrity
- The server holds all state and sends each client only that client's hole cards.
- Shuffle: Fisher-Yates driven by `secrets`. Before each hand the server publishes `sha256(deck || salt)` and reveals the deck and salt in the hand history.
- Chip conservation is a tested invariant: every chip in a stack, pot or rake comes from a bonus, a refill or the starting grant, and every movement is a row in a ledger table.
- There's no rake at solo tables. A small rake at human tables acts as a sink; decide after watching how bankrolls grow.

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
- **M3 Accounts + hand of the day:** device linking, email magic link, puzzle page, share image/QR, leaderboard.
- (Later, not scheduled: correspondence tables, no-limit; story campaign after launch.)
- **M4 Launch:** VPS, domain, FAQ and chips notice, soft launch to friends for 2 weeks, then r/kindle and Show HN posts per `marketing.md`.

## 13. Done means (acceptance tests, written before code)
- Engine: correct hand ranking (including the wheel and kickers), side pots with 3+ all-ins, odd-chip rules, heads-up blinds, and chip conservation over 10k random hands.
- Shove-any-two loses chips against the bot field over 2,000 simulated SNGs.
- Every screen fits 618x716 (and 636x740) in the stand-in font; no horizontal scroll; the primary button's right edge is within 40 px of the screen edge.
- A whole SNG can be played over HTTP with no typing, and a stale form does nothing.
- A guest becomes a linked account by pairing code without typing on the Kindle.
- Device check: the table screen on the test Kindle matches the headless screenshot's layout (no overflow).

## 14. Out of scope
Real money, chip sales, prizes, ads in the app, free-text chat, native apps, 9-max tables, fast-fold.

## 15. Open questions
None blocking. Revisit rake/sinks and the bot difficulty curve after friends have played M2.
