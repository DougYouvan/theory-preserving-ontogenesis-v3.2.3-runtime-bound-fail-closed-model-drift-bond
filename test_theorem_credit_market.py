from __future__ import annotations

import math
import unittest

import causal_curriculum as cc
import theorem_credit_market as tcm


class TheoremCreditMarketTests(unittest.TestCase):
    def test_evidence_bid_requires_positive_excess_lift(self) -> None:
        self.assertEqual(tcm.evidence_bid(100, 1.0), 0.0)
        self.assertGreater(tcm.evidence_bid(7, 9.0), 0.0)
        self.assertLessEqual(tcm.evidence_bid(10**6, 10**6), 0.22)

    def test_pooled_credit_is_hard_capped_and_proportional(self) -> None:
        operation = 1
        base_rows = {operation: {"p": True, "q": True}}
        rules = (
            {
                "policy_id": "transfer_a",
                "premises": ["p"],
                "objective_bonuses": {"semilattice": 0.08},
                "market_pool": "market_unit",
                "market_cap": 0.10,
            },
            {
                "policy_id": "transfer_b",
                "premises": ["q"],
                "objective_bonuses": {"semilattice": 0.04},
                "market_pool": "market_unit",
                "market_cap": 0.10,
            },
        )
        credit = cc.memory_credit(
            operation, ("semilattice",), (), base_rows, rules
        )
        self.assertAlmostEqual(float(credit["transfer_bonus"]), 0.10)
        allocations = credit["transfer_market_allocations"]
        self.assertAlmostEqual(
            sum(float(row["allocated_credit"]) for row in allocations), 0.10
        )
        shares = {row["policy_id"]: float(row["allocated_credit"]) for row in allocations}
        self.assertAlmostEqual(shares["transfer_a"] / shares["transfer_b"], 2.0)

    def test_unmatched_market_rule_receives_no_credit(self) -> None:
        operation = 1
        base_rows = {operation: {"p": False}}
        rules = ({
            "policy_id": "transfer_a",
            "premises": ["p"],
            "objective_bonuses": {"semilattice": 0.08},
            "market_pool": "market_unit",
            "market_cap": 0.10,
        },)
        credit = cc.memory_credit(operation, ("semilattice",), (), base_rows, rules)
        self.assertEqual(credit["transfer_bonus"], 0.0)
        self.assertEqual(credit["matched_rule_ids"], [])

    def test_settlement_rejects_protected_yield_debt(self) -> None:
        candidates = [
            {"candidate_id": "a", "premises": ["p"], "objective": "semilattice"},
            {"candidate_id": "b", "premises": ["q"], "objective": "semilattice"},
        ]
        base = {
            "mean_roc_auc": 0.8, "event_count": 100,
            "unique_useful_result_types": 10, "unique_verified_result_types": 12,
            "group_events": 2, "quasigroup_events": 3, "semilattice_events": 4,
        }
        rows = {
            "none": dict(base),
            "candidate_a": {**base, "mean_roc_auc": 0.81, "event_count": 90},
            "candidate_b": {**base, "quasigroup_events": 2},
            "market_both": {**base, "mean_roc_auc": 0.805, "event_count": 90, "quasigroup_events": 2},
        }
        shapley = tcm.shapley_two(
            rows["none"], rows["candidate_a"], rows["candidate_b"], rows["market_both"]
        )
        settlement = tcm.settle_market(candidates, rows, shapley)
        self.assertEqual(settlement["accepted_candidate_ids"], ["a"])
        self.assertEqual(settlement["rejected_candidate_ids"], ["b"])
        self.assertEqual(settlement["settled_portfolio"], "candidate_a")

    def test_direct_floor_cap_is_strict(self) -> None:
        floor = 0.1 * math.log(2.0)
        self.assertLess(tcm.MARKET_SAFETY_FACTOR * floor, floor)


if __name__ == "__main__":
    unittest.main()
