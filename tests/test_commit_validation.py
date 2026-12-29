import unittest

from simulator.engine import STRATEGIES, evaluate_commit, replay
from simulator.scenarios import BASE_CFG, _trace


def evaluate(**over):
    kwargs = dict(
        primary=0, topic_deps=(0, 1), role="operator",
        entitlement_mask=0b1, src_version=[2, 1],
        src_deleted=bytearray([0, 0]), src_group=[0, 0],
        current_tool_ver=3, validation_available=True)
    kwargs.update(over)
    proposed = kwargs.pop("proposed_deps", {0: 2, 1: 1})
    tool_ver = kwargs.pop("proposed_tool_ver", 3)
    return evaluate_commit(proposed, tool_ver, **kwargs)


class EvaluateCommitTests(unittest.TestCase):
    def test_clean_proposal_commits(self):
        outcome, final = evaluate()
        self.assertEqual(outcome, "committed_clean")
        self.assertEqual(final, ((0, 2), (1, 1)))

    def test_stale_proposal_rejected_and_corrected(self):
        outcome, final = evaluate(proposed_deps={0: 1, 1: 1})
        self.assertEqual(outcome, "recomputed_corrected")
        self.assertEqual(final, ((0, 2), (1, 1)))

    def test_tool_policy_mismatch_corrected(self):
        outcome, _final = evaluate(proposed_tool_ver=2)
        self.assertEqual(outcome, "recomputed_corrected")

    def test_deleted_primary_uncorrectable(self):
        outcome, final = evaluate(
            proposed_deps={0: 1, 1: 1}, src_deleted=bytearray([1, 0]))
        self.assertEqual(outcome, "rejected_uncorrectable")
        self.assertEqual(final, ())

    def test_final_authorization_prevents_commit(self):
        # Entitlement revoked after proposal assembly: the mandatory final
        # authorization check prevents the commit; it is not corrected
        # into a commit.
        outcome, final = evaluate(entitlement_mask=0)
        self.assertEqual(outcome, "prevented_by_authorization")
        self.assertEqual(final, ())
        outcome, _final = evaluate(role="editor")
        self.assertEqual(outcome, "prevented_by_authorization")
        # Unentitled secondary source actually used by the proposal.
        outcome, _final = evaluate(src_group=[0, 1])
        self.assertEqual(outcome, "prevented_by_authorization")

    def test_unavailable_validation_refuses_before_any_decision(self):
        outcome, final = evaluate(validation_available=False,
                                  entitlement_mask=0,
                                  proposed_deps={0: 1})
        self.assertEqual(outcome, "refused_validation_unavailable")
        self.assertEqual(final, ())


class CommitStageEngineTests(unittest.TestCase):
    def test_accounting_identities_all_strategies(self):
        trace = _trace(
            [["request", 0, 0, 0, "action"],
             ["change", 1, "source_update", 0, 100],
             ["request", 2, 0, 0, "action"],
             ["request", 3, 0, 0, "action"]],
            users=[[0, "operator", [0]]])
        for strategy in STRATEGIES:
            result = replay(trace, strategy, dict(BASE_CFG))
            proposed = result["action_proposed"]
            refused = result["action_commit_refused_validation_unavailable"]
            checked = proposed - refused
            self.assertEqual(result["action_commit_validation_checks"],
                             proposed, strategy)
            self.assertEqual(
                checked,
                result["action_commit_clean_passed"]
                + result["action_rejected_at_commit"]
                + result["action_prevented_by_authorization"], strategy)
            self.assertEqual(
                result["action_rejected_at_commit"],
                result["action_recomputed_corrected"]
                + result["action_commit_rejected_uncorrectable"], strategy)
            self.assertEqual(
                result["action_committed"],
                result["action_commit_clean_passed"]
                + result["action_recomputed_corrected"], strategy)
            self.assertEqual(result["action_committed_with_stale_state"], 0)
            self.assertEqual(result["action_unauthorized_committed"], 0)
            self.assertEqual(result["flag_unauthorized"], 0)
            # Deprecated aliases are the pre-commit proposal counts.
            self.assertEqual(result["action_executed"], proposed)
            self.assertEqual(result["action_executed_with_stale_state"],
                             result["action_proposed_with_stale_state"])


if __name__ == "__main__":
    unittest.main()
