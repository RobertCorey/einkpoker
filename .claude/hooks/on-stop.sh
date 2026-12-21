#!/usr/bin/env bash
# Stop hook: a session may not finish with failing checks. Exit 2 sends the failure back to Claude.
# Runs only when this checkout has work that isn't on origin/main (uncommitted changes or new commits).
# Gives up after 3 failed tries per session so a stuck session can still report; CI re-checks every PR anyway.
cd "${CLAUDE_PROJECT_DIR:-$(dirname "$0")/../..}" || exit 0
if git diff --quiet HEAD -- 2>/dev/null && [ -z "$(git status --porcelain 2>/dev/null)" ] \
   && [ "$(git rev-list --count origin/main..HEAD 2>/dev/null || echo 1)" = "0" ]; then
  echo "no changes; skipping checks"; exit 0
fi
tries=/tmp/einkpoker-check.tries.$(echo "$PWD" | sha256sum | cut -c1-8)
n=$(( $(cat "$tries" 2>/dev/null || echo 0) + 1 ))
out=$(mktemp)
if bash scripts/check.sh >"$out" 2>&1; then
  rm -f "$tries"; echo "checks passed"; exit 0
fi
echo "$n" > "$tries"
if [ "$n" -ge 3 ]; then
  rm -f "$tries"
  echo "Checks still failing after 3 tries; stopping anyway. Say so in your report." >&2
  tail -c 4000 "$out" >&2; exit 0
fi
{ echo "Checks failed (try $n of 3). Fix them before finishing:"; tail -n 80 "$out" | tail -c 8000; } >&2
exit 2
