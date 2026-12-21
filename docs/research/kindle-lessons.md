# Kindle browser lessons (from rob's private ~/kindle portal, 2026-12-17..19)

Distilled from a working portal that rob uses daily on his Kindle. Facts marked "device" were measured on the real Kindle (analytics beacon); the rest are conventions rob asked for. No code is shared with that repo; rebuild what's needed.

## Device facts
- Viewport 636 x 740 CSS px, dpr 2 (2208 of 2229 logged loads). screen is 636x848; ~108 px is browser chrome.
- For a moment after waking, the window reports 800x600. Use 100vh, never fixed pixel heights; measure only once innerWidth <= screen.width.
- UA claims `AppleWebKit/531.2+ ... Kindle/3.0+`, but the engine is modern: flex, grid, CSS columns, calc, vw, localStorage, fetch, Promise, ES6 arrows, pushState, position:fixed all work (probe 2026-12-18). Old portal scripts are ES3 "to be safe".
- **No touch events.** Taps arrive as click/mouse events only.
- **`<select>` does not open** (taps do nothing). Use radio "chips" (styled labels).
- `<details>` showed expanded once on the device. Don't rely on it: put hidden options on their own page or behind a link.
- **Font:** the Kindle serif is much wider than Chromium's Liberation Serif (alphabet at 22px: 322 px vs 263). Headless renders ran up to 15% short. Test in the stand-in font **URW Bookman** (`body{font-family:"URW Bookman",serif !important}`; monospace letter-spacing .06em): with it Chromium is 2-35 px *taller* than the Kindle, never shorter, so it's a safe upper bound.
- **Fit budget:** content height <= 740 - 20 = 720 px; scrollWidth <= 636.
- Base style that works: Georgia/"Bookerly", serif 22px, line-height 1.4, black on white, no images, 3px black button borders, radius 0, `-webkit-appearance:none`. Text size via CSS `zoom` on body.
- Night mode is a second stylesheet (swap #000/#fff etc.), chosen per device by cookie. rob usually runs night mode.
- E-ink: set `-webkit-tap-highlight-color: transparent` (the flash repaints the whole screen); `cursor:pointer` plus an empty `body.onclick` so taps register; body `min-height:100vh` so taps below short content count.
- **One tap, one repaint.** Every action is a plain form POST followed by a redirect (PRG). Server runs bots until it's the human's turn. Include a hand/action sequence number in each form so a stale page does nothing.
- **Polling works:** XHR GET every 6 s, back off to 20 s after 3 errors, cache-buster, swap a `#live` div's innerHTML only when it changed, hard reload after 45 s without a good poll, `<noscript><meta refresh=6>` fallback.

## Taps and layout (rob's habits)
- He holds the Kindle in one hand and plays with his **right thumb**. Game buttons are right-aligned. The most used one (Check/Call, Next hand, Continue) goes **last in the bottom row, always in the same place**. All-in goes in the upper row, furthest from the thumb.
- In reading views he turns pages with tap zones: left 30% = back, the rest = forward. His forward taps cluster at x 580-600, y 90-230; back taps at x 40-140, y 100-140; none above y 73. Keep links out of those spots.
- No scrolling: every page fits one screen or turns pages. No typing, no pasted URLs. No dropdowns. Options get their own screen with a way back. A button leaves him where he pressed it.

## Poker-specific feedback (rob is a real 2c/4c 6-max player)
- Cards as letters (As Kd), not suit symbols.
- Wants an auto-folder ("remove the boring folding parts"); fold available on every turn, even when check is free.
- Preset bet-size buttons, never typed amounts.
- Arithmetic helpers (pot odds, win %, hand charts) are "not useful for someone like me"; a weak/strong hint was "overpowered". Helpers should change rules or cost something.
- Must manage a bankroll, otherwise shoving every hand is the fastest way through. His first run of the old story mode: beat in 35 min by shoving any two. Free retries made it trivial.
- Wants "more of an experience vs a neverending 6 max simulator": progression, formats (heads-up, small tourneys), things outside pure NLHE.
- Build, then tune from his real usage analytics.

## Engine ideas worth rebuilding (concepts only)
- Integer chips; cards as ints 0-51 (rank = c>>2, suit = c&3).
- Evaluator returning a comparable tuple (category, tiebreak ranks...); best 5 of 7 including the wheel.
- Preflop strength: Chen formula turned into a percentile table over all 1326 combos. Equity: Monte Carlo (~150 iters) with optional range restriction by percentile.
- Bots as parameter dicts per style (nit, station, LAG, shark...): opening ranges by position, push/fold when short, equity-vs-pot-odds decisions, a boss style that adapts to the human's fold-to-bet rate. Bots must call shovers wide enough that shove-any-two loses.
- Invariant tested over many random hands: sum(stacks) + rake == chips in. Side pots and uncalled-bet return have dedicated tests.
- Persisted state gets migrated (setdefault) when the schema changes: an old saved hand crashed a new version once.

## Test harness worth rebuilding
- A stdlib Chromium DevTools-pipe driver (`--headless=new --remote-debugging-pipe`, fds 3/4, NUL-terminated JSON), one browser per test run (~0.3 s a page vs ~15 s a Chromium start on the Pi). In cloud/CI, Playwright is fine instead.
- Emulate 636x740, the Kindle UA, inject the stand-in font with `Page.addScriptToEvaluateOnNewDocument`.
- Wait for the load event whose loaderId matches the navigation (a stale load event once made 11 pages measure 62 px short).
- Per page: height <= 720, scrollWidth <= 636, no JS exceptions, save screenshots. Tap tests dispatch mouse press and release at coordinates and assert where you land.
- Play many seeded hands and measure every screen; assert the primary button's right edge > W-40.
- Device truth comes from a beacon (`new Image().src` pings): load (w, h, document height, dpr), every tap (x, y, element), plus a once-a-day feature/font probe. Store the HTML of each view so device-overflowed pages can be re-rendered.

## Auth without typing
- The private portal's login (a code typed once, then a long-lived cookie) doesn't carry over to a public app.
- The natural no-typing route: **device pairing**. The Kindle shows a short code (10 min validity); the user approves it from a phone or laptop where they're signed in; the Kindle gets a random 256-bit token cookie (1 year, only a hash stored). Cap pending codes and rate-limit the pairing page. A "magic link opened on the phone that binds the Kindle's code" is the same idea.
- CSRF: hidden token in every POST form plus an Origin check (handle Origin "null"). Don't rely on SameSite in the Kindle browser.
- Unknown: how long the stock browser keeps cookies across firmware updates. Design for re-pairing being cheap.
