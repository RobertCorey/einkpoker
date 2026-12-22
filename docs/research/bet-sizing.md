# Preset bet buttons: NLHE bet-sizing research and spec

Written 2026-12-20. Audience: whoever changes `raise_options()` in `src/einkpoker/web/game.py`.

The player is rob, who used to win at online 2c/4c 6-max cash and thinks in standard sizes. The table has one row of at most 4 raise buttons, plus Fold and Check/Call. All in goes furthest from the thumb (left). The presets are always drawn in size order, biggest to smallest (section 4.2). Before this spec every spot showed `All in | Pot | 1/2 pot | Min`. That's fine for a flop but wrong preflop, where nobody opens to "1/2 pot".

Our game is a sit-and-go, not a cash game. It starts at 1500 chips with 10/20 blinds (75bb), and the blinds go up every 10 hands. Stacks fall below 40bb quickly, so the short-stack rules below matter as much as the 100bb ones.

How much to trust each source: **[S]** means a solver output or a solver site's own article that I read. **[A]** means a coaching article or convention that I read. **[M]** means the claim is from memory and I didn't verify it online in this pass. I flag those claims instead of inventing a citation.

---

## 1. Preflop

### 1.1 Opening (first in, no limpers)

| Position | 100bb online standard | Notes |
|---|---|---|
| UTG/LJ, HJ, CO | 2.5bb (some solver sets use 2-2.3bb) | GTO Wizard's "General" cash set opens UTG/HJ 2x, CO 2.3x, BTN 2.5x, SB 3x. Its "2.5x" set has everyone open to 2.5bb **[S]** (GTO Wizard product posts, refs 1-2). Common 6-max charts assume 2.5bb everywhere except SB 3bb **[A]** (ref 3). |
| BTN | 2.5bb | Upswing: "99% of professionals use a 2.5x open size on the button" **[A]** (ref 4). |
| SB (vs BB only) | 3bb (solver also mixes in limps) | SB is out of position for the whole hand, so it opens bigger. GTO Wizard's SB open is 3x in the General set, and 3.5x in some 9-max and high-rake sets **[S]** (refs 1-2). In a 100bb SB-first-in spot, GTO Wizard prefers 3.5bb over 2bb **[S]** (ref 5). |
| Live games | 3bb or more | Live fields still open 3x. Online play has settled on 2-2.5x **[A]** (ref 6). |

**Stack depth:** opens shrink as stacks shrink. Card Player's tournament guides use 2.5bb deep and 2.2-2.5bb around 40bb **[A]** (ref 7). Push/fold charts assume 2bb (min-raise) opens below about 20bb **[A]** (ref 8). Below about 10-12bb, the standard first-in play is jam or fold **[M]**, which is common MTT knowledge.

**Heads-up:** the SB is the button and acts first preflop. GTO Wizard's HU solutions offer SB opens of 2x, 2.25x, 2.5x, 2.75x and 3x, and their "GTO" option changes the size with stack depth **[S]** (ref 9). In practice: 2.5bb at 100bb, and min-raise (2bb) at 40bb and below **[M]**, which matches HU SNG convention.

### 1.2 Iso-raising limpers

Limping isn't part of equilibrium play, so these sizes are heuristics, not solver output **[A]** (ref 10). Sources agree on **+1bb per limper** on top of a base:

- Online baseline: standard open + 1bb per limper **[A]** (ref 10).
- Micro-stakes course: 3bb + 1bb per limper, + 1bb more out of position **[A]** (ref 10).
- Live $1/$2: 4bb + 1 per limper in position, 5bb + 1 out of position **[A]** (ref 10).

Our choice is the online convention: **IP 3bb + 1bb per limper; OOP (SB/BB) 4bb + 1bb per limper.** A completed small blind counts as a limper.

### 1.3 3-bets

- Upswing: "Raising to around 3 times the open-raise is good when using a merged 3-betting strategy in position… When out of position, use a size around 3.5-to-4 times the open-raise." The guide assumes 100bb and says polar ranges size a bit larger **[A]** (ref 11).
- Upswing on squeezes: about 4x the open against an open and one caller, and about 5x against two callers. Out of position, add one more bet **[A]** (ref 11).
- The Upswing podcast's "golden rules": 3x IP, 4x OOP **[A]** (ref 12). Short stacks use smaller 3-bets (2.2-2.5x) **[A]** (ref 7).
- Blind vs blind: the BB is in position against the SB, so the BB 3-bets about 3x. The SB 3-betting the BTN is out of position, so about 4x.
- A short-stack heuristic: if the 3-bet would be more than a third of your stack, shove instead **[A]** (ref 8).

### 1.4 4-bets and 5-bets

- GTO Wizard at 100bb: IP 4-bets are "roughly double the 3-bet", from 19bb (LJ v SB) to 28bb (CO v BB). At 200bb they are "more like triple" **[S]** (ref 13). One 100bb example shows IP 4-betting to 20bb and OOP to 21bb over an 8bb 3-bet, which is about 2.5x **[S]** (ref 14).
- GTO Wizard's SB vs BB note: a small 4-bet (about 20bb) leaves a cheap 5-bet jam behind. The solver therefore also jams as a 4-bet fairly often **[S]** (ref 14).
- Coaching consensus: 2.2-2.5x the 3-bet in position, and 2.5-3x out of position **[A]** (ref 15).
- A 5-bet at 100bb is all in **[M]**. This is universal convention: a 4-bet pot of about 45bb leaves an SPR well under 1.
- Stack depth: once a 4-bet of about 2.2x would put a third or more of the stack in, the 4-bet is a jam. That happens at about 50-60bb effective **[M]**, and follows from the SPR maths below.

### 1.5 When to just jam (SPR)

SPR is stack-to-pot ratio: the effective stack behind divided by the pot. With SPR of 3 or less, top pair or better and good draws are normally committed **[A]** (ref 8). For a raise to R, called heads-up, the SPR is about (S − R) / 2R. It drops below 1 once R > S/3. That gives the "one third of your stack" rule for preflop re-raises, and it is why 4-bets turn into jams at about 50-60bb.

---

## 2. Postflop

### 2.1 Sizes the solvers actually use

GTO Wizard's cash solution trees give the standard menu **[S]** (ref 16):

| Spot | Sizes (% pot) |
|---|---|
| Single-raised pot (SRP), IP c-bet flop | 27 / 73 / 127 |
| SRP, OOP donk flop | 27 / 73 |
| SRP, turn barrel | about 25-30 / 70-80 / 140-170 |
| SRP, turn probe or delayed c-bet | 27 / 73 / 127 |
| 3-bet pot, flop c-bet | 20 / 56 / 122 |
| 4-bet pot, flop | 13 / 38 / 67 / all in |
| River | small / medium / large / all in |

**Flop c-bets by board** **[S]** (refs 17, 18):

- BTN vs BB, across all flops: bets about 53%. The 33% size is used 31%, 66% is used 14% and 130% is used 8%. **One third pot is the single most-used flop size.**
- Dry or paired boards (Q-Q-6): 33% pot about 75% of the time. "Paired flops are bet significantly more often… only for small sizing."
- Wet boards with nut advantage (K♥J♥7♦): checks 53%. The bets are mostly 125% (27%) and 75% (13%).
- Very wet boards (Q♦J♦T♦) and monotone boards: the sizing drops back to small.
- The drivers are nut advantage and fold equity. Bet big when the villain has few nutted hands and many middling hands with equity. Bet small when your range has many medium hands to protect.

**Turn and river:** the medium size (about 66-75%) is the workhorse. Overbets of about 125-200% appear on cards that favour the aggressor's nuts. For example, after A♥K♥9♦ the K♠ turn has the complex strategy betting 40% with 32% of hands and 200% with 15% **[S]** (ref 19). After a check-through or a flop overbet, geometric sizing often comes out at 110-130% **[S]** (ref 20). Weaker value hands prefer smaller sizes, and top-of-range hands prefer overbets **[S]** (ref 20).

**Raising a bet:** GTO Wizard check-raises are mostly a "50%" and a "100%" pot raise. On 4-3-2 the check-raise to 50% is used 18% and the raise to 100% about 3% **[S]** (ref 21). The coaching convention is about 3x the bet, a bit more against small bets and a bit less against big ones **[M]**. A pot-sized raise is 3 × the bet plus whatever else is in the pot **[A]** (Jonathan Little, ref 22).

**Donks and probes:** the OOP donk uses the small and medium sizes (27/73 in SRPs, 29/76 on the turn) **[S]** (ref 16). The same "first to bet" buttons cover them.

### 2.2 How much a small fixed menu loses

This is the key finding for the app:

- **GTO Wizard, "Do Multiple Sizes Matter?"** **[S]** (ref 19): UTG vs BB, 100bb. On the flop, one auto-chosen size versus a 40/67/127% mix loses ≤0.01bb on most flops and 0.02bb at worst. On the turn, one size is within 0.03bb on every card. On the river, one size plus all in is within 0.05bb of a five-size mix. Their verdicts: "splitting between 40% and 66% pot isn't generally worth the hassle", and "Multiple sizes matter most on the river."
- **GTO Wizard Dynamic Sizing benchmarks** **[S]** (ref 23): the best single river size loses an average of 0.05% of the pot against the full 8-size tree. The algorithm finds a near-optimal size (<0.25% loss) 95% of the time. They warn that 8 sizes down to 1 always loses *something* in theory.
- **Phil Galfond:** cutting to one size costs some EV in theory, but that loss "is rarely going to exist in practice" against humans **[A]** (ref 24).
- **James "SplitSuit" Sweeney** takes the other side: one size everywhere is readable. "Two or three sizes at each major inflection point" is fine **[A]** (ref 25).

**Conclusion:** a decent player loses next to nothing with **one small, one medium and one big size per street, plus All in**. The overbet earns its slot on the turn and river. On the flop, "Pot" is a close enough stand-in for 125%.

---

## 3. Rounding and labels

**Rounding:**
- Preflop, round to 0.5bb. Regulars type 2.5bb, 3bb, 7.5bb, 9bb, 22bb. In the app's blind schedule (10/20, 15/30, 25/50, 50/100…) the SB is always half the BB, so a 0.5bb step is always a whole number of chips.
- Postflop, round to 0.5bb when the amount is under 10bb and to whole bb from 10bb up. Players think "bet 6 into 9", not "bet 6.27".
- Re-clamp after rounding (see 4.3).

**Labels:** the e-ink buttons are about 84 px wide. Each button gets a short size line and a smaller amount line:

| Meaning | Size line | Amount line |
|---|---|---|
| Open or iso, in big blinds | `2.5bb`, `3bb`, `4bb` | `to 50` |
| Re-raise as a multiple of the raise faced | `3x`, `4x`, `2.2x` | `to 150` |
| Bet as % of pot | `33%`, `75%`, `150%` | `bet 30` |
| Pot-sized bet or raise | `Pot` | `to 90` |
| Min legal raise (only when it shows up, see 4.3) | `Min` | `to 40` |
| All in | `All in` | `240` |

Use plain ASCII ("x", "%"). No fractions like ½, since e-ink fonts render them badly at this size.

---

## 4. Button spec (opinionated)

### 4.1 Definitions (all chip amounts are street totals, as the engine expects)

- `bb`: big blind. `lo, hi` = `legal.min_raise_to`, `legal.max_raise_to`. `hi` is the hero's own all in: the engine sets `hi = bet[s] + stacks[s]` and `lo = min(cur + min_inc, hi)`.
- `cur`: highest bet on this street. `h`: hero's chips already in this street. `owe` = `cur − h`.
- `P` = `pot_total + owe`, the pot after the hero calls. A pot-sized raise is `cur + P`, which is what `raise_options()` already computes.
- `B` = pot at the start of the street. When first to bet postflop, `B = pot_total`.
- `eff`: the effective all-in total. It is `min(hi, max over live opponents of (bet[o] + stacks[o]))`. **Everything that says "stack" below uses `eff`**, because chips above it just come back uncalled.
- `effbb` = `eff / bb`.
- `open`: the raise-to amount the hero faces preflop. `callers`: players who called that raise. `limpers`: players who just called the BB (a completed SB counts).
- **IP/OOP preflop:** the hero is OOP if they will act first after the flop against the player who raised. In 6-max that means the SB, and the BB against anyone except an SB raiser. BB vs SB is IP. Heads-up, the BB is OOP.
- `r05(x)` rounds to the nearest 0.5bb. `rpost(x)` is `r05` under 10bb and whole bb from 10bb up.

### 4.2 Table: situation → buttons, left to right

Slot 1 (left, far from the thumb) is always All in. The "default" column is each situation's likeliest size: it has priority when presets are dropped or de-duplicated (4.3).

**Layout rule (rob, 2026-12-21: "bets should always be in order"):** the slots below say *which* sizes a situation offers and in what priority, not where they sit. On screen the row is always in size order, the same on every street: All in leftmost, then the presets from biggest to smallest, so the smallest is nearest the thumb. For example the river row is `All in | 150% | 75% | 33%`, and facing an open in position it is `All in | 4x | Pot | 3x`.

| Situation | Condition | Slot 1 | Slot 2 | Slot 3 | Slot 4 (default) |
|---|---|---|---|---|---|
| **Unopened, UTG/HJ/CO/BTN** | effbb ≥ 40 | All in | `3bb` = 3·bb | `2bb` = 2·bb | `2.5bb` = 2.5·bb |
| **Unopened, SB vs BB** | effbb ≥ 40 | All in | `4bb` | `2.5bb` | `3bb` |
| **Unopened, any seat** | 20 ≤ effbb < 40 | All in | `3bb` (SB) / `2.5bb` (others) | (none) | `2.5bb` (SB) / `2bb` (others) |
| **Unopened, any seat** | 10 ≤ effbb < 20 | All in | (none) | (none) | `2bb` |
| **Unopened, any seat** | effbb < 10 | All in only | | | |
| **Unopened, heads-up (SB/button)** | effbb ≥ 40 | All in | `3bb` | `2bb` | `2.5bb` |
| **Unopened, heads-up** | effbb < 40 | use the 6-max short rows above | | | |
| **Facing limpers** | effbb ≥ 20 | All in | `Pot` = cur + P | `+1bb` = iso + 1bb | `iso` = r05((IP 3 : OOP 4)·bb + limpers·bb) |
| **Facing limpers** | effbb < 20 | All in | (none) | (none) | `iso` |
| **Facing an open (3-bet), IP** | effbb > 25 | All in | `Pot` | `4x` = r05(4·open + callers·open) | `3x` = r05(3·open + callers·open) |
| **Facing an open (3-bet), OOP** | effbb > 25 | All in | `Pot` | `3x` = r05(3·open + callers·open) | `4x` = r05(4·open + callers·open) |
| **Facing an open** | effbb ≤ 25 | All in only | | | |
| **Facing a 3-bet (4-bet)** | effbb > 50 | All in | (none) | `2.5x` (IP) / `2.2x` (OOP) = r05(m·cur) | `2.2x` (IP) / `2.5x` (OOP) |
| **Facing a 3-bet** | effbb ≤ 50 | All in only | | | |
| **Facing a 4-bet or more preflop** | any | All in only | | | |
| **Flop, first to bet** (c-bet, donk) | | All in | `Pot` = B | `75%` = 0.75·B | `33%` = B/3 |
| **Turn, first to bet** (barrel, probe) | | All in | `150%` = 1.5·B | `33%` | `75%` |
| **River, first to bet** | | All in | `150%` | `33%` | `75%` |
| **Facing a bet postflop** | | All in | `Pot` = cur + P | `2.5x` = rpost(2.5·cur) | `3x` = rpost(3·cur) |
| **Facing a raise postflop** | | All in | (none) | `Pot` | `2.2x` = rpost(2.2·cur) |

Notes on the table:
- In the "Facing an open" rows, `open` is the raise-to amount. A squeeze adds one `open` per caller, which is Upswing's 4x/5x rule IP; OOP gets one extra open on top.
- Facing a min-raise open, `3x` = 6bb, matching what regs do.
- In 4-bets, the multiplier `m` applies to `cur`, the 3-bet total.
- "Facing a bet postflop" also covers check-raises. Measure `cur` as the bet faced. When a limped or tiny pot pushes `33%` below `lo`, it becomes `Min` (see 4.3).

Why these defaults:
- Preflop: the 2.5bb open, SB 3bb, 3x IP / 4x OOP 3-bets, 2.2-2.5x 4-bets and "+1 per limper" are what rob will expect.
- Flop: 33% is the most-used solver size. 75% and Pot cover the wet and polar boards.
- Turn and river: 75% is the workhorse, and 150% is the nut-advantage overbet. 33% stays for thin value, blockers and probes.
- Facing bets: 3x is the reflex, and Pot is the big option for small bets.

**Extra sizes (rob, 2026-12-22: "more bet size options").** The table above is now the *short* row: All in and the three likeliest presets, used at the two larger text sizes, where a More button shows the rest. Otherwise up to seven presets show, in two rows of four, still in size order with the smallest at the bottom right. The extras, in priority order after the slots above:

| Situation | Extras |
|---|---|
| Unopened, effbb >= 40 | 4bb (SB: 2bb), 3.5bb, 5bb |
| Unopened, 20-40 / 10-20 | 3bb (SB: 2bb), 4bb / 2.5bb, 3bb |
| Facing limpers | iso + 2bb, iso - 1bb, iso + 4bb; below 20bb iso + 1bb |
| Facing an open | 5x, 2.5x, 3.5x; at 25bb or less 2.5x and 3x |
| Facing a 3-bet / 4-bet | 3x, Pot (at 50bb or less just 2.2x) / 2.2x |
| Flop, first to bet | 50%, 150%, 25%, 200% |
| Turn and river, first to bet | 50%, Pot, 200%, 25% |
| Facing a bet / a raise | 4x, 2x, 5x / 3x, 2.5x |

The rules in 4.3 still apply, so short stacks still see few buttons. Preflop near-duplicates are now also dropped within 8%.

### 4.3 Clamping, dropping and de-duplicating

Process presets in priority order: slot 4, then 3, then 2.

1. **Compute, round, clamp low:** `to = round(formula)`. If `to < lo`, set `to = lo` and relabel it `Min`. This is the *only* way a Min button appears. It happens when the default is illegal, for example 33% of a 1.5bb limped pot, or a raise facing a short all-in. There's no permanent Min button: a min-raise is rarely right in 6-max cash, except the 2bb short-stack open, which is already a named button.
2. **Drop at or near all in:** drop the preset if `to ≥ eff`, since it is All in anyway.
   - **Commit rule (postflop and preflop re-raises):** also drop it if a call would leave less than half a pot behind. With `called_pot = pot_total + (to − h) + (to − cur)` and `behind = eff − to`, drop when `behind < 0.5 · called_pot`. A bet like that is a jam in disguise, and SPR theory says to jam instead.
3. **De-duplicate:** if two surviving presets land on the same chip amount, or within 0.5bb preflop or 10% of each other postflop, keep the one in the slot nearer the thumb.
4. **Compact and sort:** empty slots are left out, not shown greyed, and the surviving presets are drawn biggest first, smallest nearest the thumb (the layout rule in 4.2). **All in is always present and always leftmost** whenever `lo` is not None. When it's the only raise, the row is just `All in` next to Fold and Call.
5. **When `lo == hi`** (the stack is too small for a full raise; the engine returns `lo = min(cur + min_inc, hi)`), show only All in.
6. **When `legal.min_raise_to is None`** (a short all-in didn't reopen the action, or nobody is left to raise), show no raise row. The engine already handles this.
7. **Engine contract:** every button posts `to`, which must satisfy `lo ≤ to ≤ hi`, or `to == hi`. Steps 1-2 guarantee it. Never post an amount above `eff` other than `hi` itself: it's legal, but the button would read wrong.

### 4.4 Short stacks: when All in is the main raise

- Unopened pot at effbb < 10: All in is the only raise. At 10-20bb, `All in | 2bb`.
- Facing an open at effbb ≤ 25: 3-bet means jam.
- Facing a 3-bet at effbb ≤ 50: 4-bet means jam. Facing a 4-bet: always jam.
- Postflop, the commit rule removes sizes that would leave less than half a pot behind. In 3-bet and 4-bet pots (SPR ≤ about 2), the row naturally shrinks to `All in | 33%` or just All in. That matches GTO Wizard's 4-bet-pot trees, which are small sizes plus all in.
- All in keeps its place on the far left even when it is the main option. Moving the all-in button under the thumb only in short-stack spots would invite misclicks on a slow e-ink screen. When it is the only raise, its position doesn't matter.

### 4.5 Open questions for rob

- **Turn and river order:** settled. rob asked for fixed size order (2026-12-21), so the river row is `All in | 150% | 75% | 33%`: the 75% default is one slot from the thumb, and muscle memory is the same on every street.
- **Live-style sizes:** if the bots ever play like a live table with many limps, iso sizes may need +1bb.

---

## References

1. GTO Wizard, "New Cash Game & MTT solutions…" (sizing sets): https://blog.gtowizard.com/new-cash-game-mtt-solutions-aggregated-reports-and-new-solutions-for-hh-analyzer/
2. GTO Wizard, "Simplified Solutions and a New Interface!": https://blog.gtowizard.com/simplified-solutions-and-a-new-interface/ and "Live Cash Solutions…": https://blog.gtowizard.com/live-cash-solutions-and-4000-new-scenarios-for-cash-mtt-formats/
3. Online 6-max GTO charts (Scribd; origin unverified): https://www.scribd.com/document/539254539/Online-6max-Gto-Charts
4. Upswing Poker Level-Up podcast: https://buzzsprout.com/2098393/13923312
5. PokerNews / GTO Wizard, "How Should You Respond to a 2x Open Blind-On-Blind?": https://www.pokernews.com/strategy/how-should-you-respond-to-a-2x-open-blind-on-blind-52371.htm
6. PokerNews, "How to Adjust Against 3x Opens in Live Poker Tournaments": https://www.pokernews.com/strategy/how-to-adjust-against-3x-opens-in-live-poker-tournaments-51314.htm
7. Card Player, "Preflop Tournament Basics" parts 1-2: https://www.cardplayer.com/cardplayer-poker-magazines/66430-stephen-chidwick-33-5/articles/23924-preflop-tournament-basics-part-1-deep-stack-play , https://cardplayer.com/cardplayer-poker-magazines/66432-poker-bot-expert-steve-blay-33-7/articles/23953-preflop-tournament-basics-part-2-mid-stack-play
8. Short-stack and SPR guides: https://thepokerbank.com/strategy/general/short-stack , https://poker.academy/blog/post/how-to-survive-with-a-short-stack-20bb-or-less , https://www.pokerstrategy.com/glossary/shortstack/
9. GTO Wizard, "Introducing GTO Wizard AI Heads Up Preflop Solver": https://blog.gtowizard.com/introducing-gto-wizard-ai-heads-up-preflop-solver/
10. Iso-raise sizing: https://www.deucescracked.com/blog/poker-isolation-raise-strategy-2026 , https://www.udemy.com/course/poker-isolation-raising-limpers-in-no-limit-holdem-games/ , https://www.pokerskill.com/poker-glossary/iso-raise/ , https://www.pokernews.com/strategy/how-to-play-against-limpers-in-live-poker-tournaments-50800.htm
11. Upswing, "What is a 3-Bet? Why (And How) You Need to 3-Bet More Often": https://upswingpoker.com/3-bet-strategy-aggressive-preflop/
12. Upswing Level-Up, "How to 3-Bet Like a Pro": https://metacast.app/podcast/upswing-poker-level-up/MQzGqvro/how-to-3-bet-like-a-pro/1xW13PRb
13. GTO Wizard, "IP 4-Betting in Deep-Stacked Cash Games": https://blog.gtowizard.com/ip-4-betting-in-deep-stacked-cash-games/
14. GTO Wizard, "OOP 4-Betting in Deep-Stacked Cash Games": https://blog.gtowizard.com/oop-4-betting-in-deep-stacked-cash-games/
15. DeucesCracked, 4-bet strategy guide: https://www.deucescracked.com/blog/poker-4-bet-strategy-guide-2026 ; BlackRain79, "4bet sizing": https://www.blackrain79.com/2020/06/4bet-sizing.html
16. GTO Wizard, "All you need to know about our solutions": https://blog.gtowizard.com/all-you-need-to-know-about-our-solutions/
17. GTO Wizard, "Flop Heuristics: IP C-Betting in Cash Games": https://blog.gtowizard.com/flop-heuristics-ip-c-betting-in-cash-games/
18. GTO Wizard, "The Mechanics of C-Bet Sizing": https://blog.gtowizard.com/the-mechanics-of-c-bet-sizing/
19. GTO Wizard, "Do Multiple Sizes Matter?": https://blog.gtowizard.com/do-multiple-sizes-matter/
20. GTO Wizard, "How to Exploit Human Mistakes After a Flop Overbet": https://blog.gtowizard.com/how_to_exploit_human_mistakes_after_a_flop_overbet/ ; "Are You Leaving Value on the River?": https://blog.gtowizard.com/are_you_leaving_value_on_the_river/
21. GTO Wizard, "Check-Raising a Single Pair": https://blog.gtowizard.com/check-raising-a-single-pair/ ; "C-Betting As the OOP Preflop Raiser": https://blog.gtowizard.com/c-betting-as-the-oop-preflop-raiser/
22. Jonathan Little (PokerCoaching founder), "Choosing the Correct Bet Size", Card Player: https://cardplayer.com/poker-news/24575-poker-strategy-with-jonathan-little-choosing-the-correct-bet-size
23. GTO Wizard, "Dynamic Sizing Benchmarks": https://blog.gtowizard.com/dynamic-sizing-benchmarks/ ; "Introducing Dynamic Sizing 2.0": https://blog.gtowizard.com/introducing_dynamic_sizing_2/
24. Phil Galfond, "Simplify Your Strategy": https://www.philgalfond.com/articles/simplify-your-strategy/
25. James Sweeney, "Why One Bet Size Doesn't Fit All", Card Player: https://cardplayer.com/cardplayer-poker-magazines/66500-bestbet-jacksonville-35-22/articles/24656-james-splitsuit-sweeney-on-gto-poker-why-one-bet-size-doesn-t-fit-all

**Not found or not verified in this pass:**
- I found no Run It Once article on bet sizing.
- I didn't read Modern Poker Theory (Acevedo). Its 100bb 6-max baseline is commonly described as 2.5bb opens with SB 3bb, but that is **[M]**, not checked against the book (an extract exists: https://cdn.shopify.com/s/files/1/0505/2124/3838/files/modernpokertheoryextract.pdf).
- I found no PokerCoaching sizing cheat sheet. Only Little's Card Player columns.
