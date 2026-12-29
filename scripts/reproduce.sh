#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")/.."
if [ "${1:-}" = "--quick" ]; then
  sh scripts/smoke.sh
  python3 -m unittest discover -s tests -p 'test_*.py' -v
  exit 0
fi
python3 scripts/reproduce.py
bash java/test.sh
