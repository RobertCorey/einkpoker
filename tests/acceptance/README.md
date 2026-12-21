# Acceptance tests: what "done" means

Written by the coordinator before the code, from `docs/design.md`. **Sessions building features must not edit this
folder** (a deny rule enforces it locally; CI and review check it in the cloud). If a test here is wrong, stop and
say so in your report instead of changing it.

Tests skip until the module they target exists (`pytest.importorskip`), so a milestone's tests switch on as soon as
its code lands, and from then on they must pass.

| File | Milestone | Turns on when |
|---|---|---|
| test_engine.py | M1 | `einkpoker.poker.engine` exists |
| test_bots_sim.py (slow, CI) | M1 | `einkpoker.poker.sim` exists |
| test_kindle_flow.py | M1 | `einkpoker.web.game` exists (home-page fit runs always) |
| test_cash.py | M1.5 | `einkpoker.web.cash` exists |
