#!/bin/sh
# Verification signal: the app's PR gate (lint and build) on the checked-out worktree.
# Run from the item's worktree with the PR number or URL as its only argument (unused here).
# Prints one line `app-check: PASS|FAIL` last; always exits 0 so the step weighs the reading.
cd app 2>/dev/null || { echo "app-check: FAIL (no app/ directory here; run from the item's worktree)"; exit 0; }
if npm ci --no-audit --no-fund >/tmp/app-check.log 2>&1 && npm run lint >>/tmp/app-check.log 2>&1 \
   && npm run build >>/tmp/app-check.log 2>&1; then
  echo "app-check: PASS"
else
  tail -n 40 /tmp/app-check.log
  echo "app-check: FAIL"
fi
exit 0
