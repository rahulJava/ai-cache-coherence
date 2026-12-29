#!/usr/bin/env bash
# Quick smoke checks only; this is not a full benchmark reproduction.
# Works via `bash scripts/smoke.sh` without the executable bit.
set -eu
cd "$(dirname "$0")/.."
python3 -m simulator.scenarios
python3 scripts/run_fixture.py
bash java/test.sh
