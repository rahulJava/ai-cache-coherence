import json
import unittest
from pathlib import Path

from simulator.scenarios import run_scenarios
from simulator.trace import generate_trace, trace_hash

ROOT = Path(__file__).resolve().parents[1]


class SimulatorTests(unittest.TestCase):
    def test_deterministic_scenarios(self):
        records = run_scenarios()
        self.assertEqual(len(records), 19)
        self.assertTrue(all(r["pass"] for r in records))

    def test_trace_generation_is_deterministic(self):
        cfg = json.loads((ROOT / "configs/main.json").read_text())
        first = generate_trace(11, cfg)
        second = generate_trace(11, cfg)
        self.assertEqual(trace_hash(first), trace_hash(second))

    def test_claim_map_exists(self):
        data = json.loads((ROOT / "results/claim_to_output_map.json").read_text())
        self.assertTrue(data)


if __name__ == "__main__":
    unittest.main()
