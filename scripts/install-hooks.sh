#!/usr/bin/env bash
# Installs scripts/check-no-data.sh as the git pre-commit hook.
set -euo pipefail
root=$(git rev-parse --show-toplevel)
ln -sf ../../scripts/check-no-data.sh "$root/.git/hooks/pre-commit"
echo "pre-commit hook -> scripts/check-no-data.sh"
