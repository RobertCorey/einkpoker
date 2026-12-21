# Review rules

**Important: in this repo, failure means a player loses chips they shouldn't, sees a card they shouldn't, or gets a Kindle screen that runs off the page or needs typing.** Review for those first.

- Every claim about behaviour needs a file and line as evidence.
- Engine: check chip conservation, side pots, odd chips, min-raise and short all-in rules, and that bots only read public information plus their own hole cards. The last thing that broke in the earlier Kindle game was an old saved hand crashing a new version: check that persisted state is migrated.
- Web: every form POST carries the hand and action number and a stale one does nothing; no `<select>`, no text input outside account pages, one `.pri` per page at the right edge; pages fit 618x716.
- Secrets: nothing from `.env` or the data dir in code, logs or tests.
- Integrity: no purchases, prizes, chip transfers, fake player counts or unlabelled bots (see docs/design.md, "Honest chips").
- If a bug repeats a pattern, ask for the pattern-wide fix, not one instance.
- Skip lockfiles, generated files and anything `scripts/check.sh` already enforces.
- Style and naming are a Nit. Report five of those at most.
