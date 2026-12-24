# Einkpoker

Free single-player, play-money Texas hold'em against bots (no multiplayer, now or later: rob, 2026-12-22), built first for the Kindle's web browser. rob (the owner) plays it on a Kindle with his right thumb. Plan and decisions: `docs/design.md`. Engine contract: `docs/engine-api.md`.

**Done means** `scripts/check.sh` passes and you've followed `.claude/skills/verify/SKILL.md`. Engine or bot work also needs `scripts/check.sh --slow`.

- Don't edit `tests/acceptance/`, `scripts/check.sh`, `.claude/`, `.github/` or `REVIEW.md`: they define what passes. If an acceptance test looks wrong, stop and say why in your report.
- Work on a branch and open a PR; never push to main. Ask rob before anything that leaves the repo (deploys, domains, emails, posting anywhere).
- The Kindle browser is Chromium 80 with JIT off, at 618x716 CSS px (rob's other Kindle: 636x740). It has no touch events, and `<select>` and `<details>` are unreliable there. Every screen must fit without scrolling and work without typing; every action is a form POST then a redirect, with no animation. Keep JS tiny and ES5-ish. Details: `docs/research/kindle-lessons.md`, `docs/research/test-kindle.md`.
- UI conventions the acceptance tests rely on: one `.pri` element per page (the default action, bottom-right); table pages carry `data-hand` and `data-seq`; the end of a sit-and-go carries `data-sng-over`; only pages with `<body data-typing-ok>` may have text inputs.
- While a hand runs, a page shows only `public_view`; once it's over it shows everyone's cards (`tableview.table_view`). The one exception is a single card a mode's rule turns up (`tableview.tipped_cards`). Bots only ever read `public_view`. In the Short Deck's games (`web/deck.py`) the same goes for dice and hands, except that what an opponent says may give them away: a tell is part of the game.
- The modes (`web/match.py`, content in `web/modes.py`) are free and never read or write the ledger. If you change a match's numbers, keep a loss costing something: free retries make shoving every hand the best play.
- Cards are written as letters (`Ah Kd`), never suit symbols. Bet sizes are buttons. Fold is offered on every turn. This is rob's preference.
- Chips can never be bought, sold, gifted, transferred or redeemed, and the site always says plainly that the other players are bots. That keeps the site clear of US gambling law (docs/research/play-money-poker.md), so don't add features that bend it.
- `src/einkpoker/poker/` stays pure (no web, db, time or global random). `check.sh` greps for this.
- App data (SQLite, secrets) lives in `$EINKPOKER_DATA`, never in the repo.
- Don't copy code from rob's private `~/kindle` portal; the lessons from it are already in `docs/research/kindle-lessons.md`.
