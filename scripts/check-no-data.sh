#!/usr/bin/env bash
# Pre-commit data guard (CLAUDE.md hard rule 1).
# Blocks staged hackathon data or anything derived from it. The first pattern is the data repo's
# own check (README "Keep the data out of your project repo"); the rest cover our derived output.
# Install: scripts/install-hooks.sh
set -euo pipefail

pattern='\.(zst|jsonl|parquet|sqlite|duckdb|joblib|pkl|npy|npz)$'
pattern+='|stl-hackathon-2026-grid-starter'
pattern+='|(^|/)var/'
pattern+='|(^|/)(series|characters|games|players|rosters|teams|tournaments)\.csv$'
pattern+='|(^|/)\.env$'

staged=$(git diff --cached --name-only --diff-filter=ACMR)
blocked=$(printf '%s\n' "$staged" | grep -Ei "$pattern" || true)

if [[ -n "$blocked" ]]; then
  echo "check-no-data: commit blocked. These staged files look like hackathon data or derived output:" >&2
  printf '  %s\n' $blocked >&2
  echo "Unstage them (git restore --staged <file>). Derived output belongs in var/ (git-ignored)." >&2
  exit 1
fi
