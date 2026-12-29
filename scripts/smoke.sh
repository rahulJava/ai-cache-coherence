#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")/.."
python3 -c "from simulator.scenarios import run_scenarios; r=run_scenarios(); print(f'deterministic scenarios: {len(r)} passed')"
bash java/test.sh
