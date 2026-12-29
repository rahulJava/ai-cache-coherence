#!/usr/bin/env bash
# Full reproduction: python3 scripts/reproduce.py (benchmark + figures),
# then the Java regression tests. `--quick` runs smoke checks only and is
# explicitly not a full reproduction. Works via bash without exec bits.
set -eu
cd "$(dirname "$0")/.."
if [ "${1:-}" = "--quick" ]; then
  echo "quick smoke checks only (not a full reproduction)"
  bash scripts/smoke.sh
  python3 -m unittest discover -s tests -p 'test_*.py' -v
  exit 0
fi
python3 scripts/reproduce.py
bash java/test.sh
