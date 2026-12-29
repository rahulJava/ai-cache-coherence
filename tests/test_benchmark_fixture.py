import unittest

from simulator.fixture import check_fixture, load_fixture


class BenchmarkFixtureTests(unittest.TestCase):
    def test_fixture_config_is_fixed_and_small(self):
        fixture = load_fixture()
        self.assertEqual(fixture["workload"]["seeds"], [11, 23, 37])
        self.assertEqual(fixture["workload"]["requests_per_seed"], 2500)
        self.assertEqual(fixture["replay"], {"coverage_pct": 92,
                                             "delay_multiplier": 3.0,
                                             "availability_pct": 92.0})
        self.assertEqual(len(fixture["strategies"]), 4)

    def test_fixture_digests_and_reference_metrics(self):
        summary = check_fixture()
        self.assertEqual(len(summary["trace_sha256"]), 3)
        for metrics in summary["pooled_by_strategy"].values():
            self.assertEqual(metrics["action_committed_with_stale_state"], 0)
            self.assertEqual(metrics["action_unauthorized_committed"], 0)
            self.assertEqual(metrics["flag_unauthorized"], 0)


if __name__ == "__main__":
    unittest.main()
