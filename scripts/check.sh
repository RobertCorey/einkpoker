#!/usr/bin/env bash
# Every check a change must pass. Works from a fresh clone on Ubuntu/Debian and on the Pi.
#   scripts/check.sh          fast checks (< 2 min): lint, unit + acceptance tests, Kindle-fit browser tests
#   scripts/check.sh --slow   also the long simulations and the whole-SNG play-through (CI runs this)
# Needs: python3 (>= 3.11) with venv, Chromium (system, /opt/pw-browsers, or `playwright install chromium`),
# and the URW Bookman font (apt-get install fonts-urw-base35). Exits non-zero on any failure.
set -uo pipefail
cd "$(dirname "$0")/.."
SLOW=0; [[ "${1:-}" == "--slow" ]] && SLOW=1
fails=()
log=$(mktemp)

if [[ ! -x .venv/bin/python ]]; then python3 -m venv .venv || { echo "FAIL: cannot create .venv"; exit 1; }; fi
stamp=.venv/.deps-$(sha256sum pyproject.toml | cut -c1-16)
if [[ ! -f $stamp ]]; then
  .venv/bin/pip install -q --upgrade pip >"$log" 2>&1
  if .venv/bin/pip install -q -e '.[dev]' >>"$log" 2>&1; then rm -f .venv/.deps-*; touch "$stamp"
  else cat "$log"; echo "FAIL: dependency install"; exit 1; fi
fi

.venv/bin/ruff check -q src tests >"$log" 2>&1 || { cat "$log"; fails+=("lint (ruff)"); }

export REQUIRE_BROWSER=1  # browser tests fail, not skip, when Chromium or the stand-in font is missing
marker=(-m "not slow"); [[ $SLOW == 1 ]] && marker=(-m "slow or not slow")
if ! .venv/bin/python -m pytest "${marker[@]}" -p no:cacheprovider -q >"$log" 2>&1; then
  tail -n 60 "$log"; fails+=("pytest")
else
  grep -E '^[0-9]+ (passed|failed)|passed|skipped' "$log" | tail -n 1
fi

# The engine must stay pure: no web, db, time or global random imports inside src/einkpoker/poker/.
if grep -rnE '^\s*(import|from)\s+(starlette|jinja2|sqlite3|uvicorn|time|datetime)\b|random\.(random|randint|choice|shuffle)\(' src/einkpoker/poker/ ; then
  fails+=("engine purity (see lines above)")
fi

if (( ${#fails[@]} )); then
  echo "CHECKS FAILED:"; printf ' - %s\n' "${fails[@]}"; exit 1
fi
echo "ALL CHECKS PASSED"
