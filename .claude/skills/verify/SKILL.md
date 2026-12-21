---
name: verify
description: How to prove a change to Einkpoker works, from a fresh clone, without a screen, with test data only. Use before saying any change is done.
---

1. `scripts/check.sh` must end with `ALL CHECKS PASSED`. For engine, bot or full-game changes also run `scripts/check.sh --slow` (simulations; a few minutes).
2. Exercise the part you changed and show the output:
   - Engine: a short script that plays the hand you changed (e.g. a side pot) and prints `h.log` and the final stacks.
   - Web: start the app with a scratch data dir and walk the screens you touched with Playwright at 618x716 using `tests/kindle.py` (`Kindle("pw5")`, `.goto`, `.fit()`, `.shot(name)`). Look at the screenshots in `test-output/`, and say what you saw.
     ```
     EINKPOKER_DATA=$(mktemp -d) .venv/bin/uvicorn einkpoker.web.app:app --port 8765 &
     ```
3. Try one thing that should fail (an illegal action, a stale form, a page that would overflow with a long name) and show it fails the right way.
4. In your report: which checks ran, their last lines, what you exercised, and anything you couldn't check.

Only on rob's Pi (not in the cloud): `tools/kshot` / `tools/ktap` drive a real jailbroken Kindle; see `docs/research/test-kindle.md`. The coordinator runs those.
