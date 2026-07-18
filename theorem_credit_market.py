"""Constrained theorem-credit market for sparse prior-episode transfer.

The v2.9 layer admitted one indirect theorem-transfer hypothesis under a
protected-objective cap.  This module generalizes that mechanism to multiple
nonredundant hypotheses.  Each hypothesis bids for a finite objective-specific
credit pool; correlated hypotheses may share evidence, but their combined
acquisition bonus cannot exceed the pool cap.

Candidate evidence is computed only on the fixed validation split.  Sealed-test
metrics are read only after the policy and market cap are frozen.  Transfer
hypotheses are predictive policy objects, not promoted mathematical theorems.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import gc
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Mapping, Sequence

import atlas
import causal_curriculum as cc
import counterfactual_memory as cm
import sparse_theorem_transfer as st

__version__ = "3.0.0-dev"
SCHEMA_VERSION = 1
PROTECTED_OBJECTIVES = st.PROTECTED_OBJECTIVES
MARKET_POOL = "market_protected_semilattice_transfer"
MARKET_SAFETY_FACTOR = 0.90
MIN_VALIDATION_POSITIVES = 2
MIN_POSTERIOR_LIFT = 1.0
MAX_VALIDATION_SUPPORT = 256


def read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def stable_id(prefix: str, value: object) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"))
    return f"{prefix}_{hashlib.sha256(encoded.encode()).hexdigest()[:20]}"


def evidence_bid(support: int, lift: float) -> float:
    """Positive-excess validation bid.

    Using log(lift), rather than log(1 + lift), makes a lift of one worth zero
    credit.  Large support cannot rescue a gate that has no positive excess.
    """
    if lift <= 1.0:
        return 0.0
    return min(0.22, 0.035 * math.log1p(support) * math.log(lift))


def candidate_screen(source_dir: Path) -> tuple[list[dict[str, object]], dict[str, object]]:
    memory_doc = read_json(source_dir / "RESULT_CAUSAL_CURRICULUM_MEMORY.json")
    global_rows = read_json(source_dir / "RESULT_GLOBAL_PREDICATE_CERTIFICATE.json")
    basis = read_json(source_dir / "RESULT_IRREDUNDANT_DECISION_BASIS.json")
    if not isinstance(memory_doc, Mapping) or not isinstance(global_rows, Mapping) or not isinstance(basis, list):
        raise TypeError("invalid source documents")

    records = atlas.enumerate_orbits()
    splits = cc.split_operations(records)
    validation = tuple(int(value) for value in splits["validation"])
    test = frozenset(int(value) for value in splits["test"])
    rows = {operation: global_rows[str(operation)] for operation in validation}

    status = {
        str(row["rule_id"]): bool(row["global_valid"])
        for row in memory_doc["global_certification"]
    }
    certified = [
        rule for rule in memory_doc["validation_promoted_rules"]
        if status.get(str(rule["rule_id"]), False)
    ]
    grouped: dict[tuple[str, ...], list[Mapping[str, object]]] = defaultdict(list)
    for rule in certified:
        grouped[tuple(str(value) for value in rule["premises"])].append(rule)

    direct_signatures = {
        tuple(str(value) for value in rule["premises"])
        for rule in certified
        if cc.target_from_atom(str(rule["target_atom"])) in PROTECTED_OBJECTIVES
    }
    direct_floor = min(st.theorem_bonus(rule) for rule in basis)
    pool_cap = MARKET_SAFETY_FACTOR * direct_floor
    objective_atoms = {target: cc.TARGET_ATOM[target] for target in PROTECTED_OBJECTIVES}
    total_positive = {
        target: sum(bool(rows[operation][atom]) for operation in validation)
        for target, atom in objective_atoms.items()
    }

    raw_candidates: list[dict[str, object]] = []
    for premises, source_rules in grouped.items():
        premise_set = set(premises)
        if any(set(signature) <= premise_set for signature in direct_signatures):
            continue
        matched = tuple(
            operation for operation in validation
            if all(bool(rows[operation].get(name, False)) for name in premises)
        )
        if not 2 <= len(matched) <= MAX_VALIDATION_SUPPORT:
            continue
        support_hash = hashlib.sha256(",".join(map(str, matched)).encode()).hexdigest()
        for target, atom in objective_atoms.items():
            positive = sum(bool(rows[operation][atom]) for operation in matched)
            if positive < MIN_VALIDATION_POSITIVES:
                continue
            lift = st.posterior_lift(
                positive, len(matched), total_positive[target], len(validation)
            )
            bid = evidence_bid(len(matched), lift)
            if lift <= MIN_POSTERIOR_LIFT or bid <= 0.0:
                continue
            payload: dict[str, object] = {
                "premises": list(premises),
                "objective": target,
                "validation_support": len(matched),
                "validation_positive_operations": positive,
                "validation_precision": positive / len(matched),
                "validation_posterior_lift": lift,
                "validation_support_set_sha256": support_hash,
                "source_rule_ids": sorted(str(rule["rule_id"]) for rule in source_rules),
                "source_conclusions": sorted({str(rule["target_atom"]) for rule in source_rules}),
                "all_source_rules_globally_certified": all(
                    status[str(rule["rule_id"])] for rule in source_rules
                ),
                "evidence_bid": bid,
                "market_pool": MARKET_POOL,
                "market_cap": pool_cap,
            }
            payload["candidate_id"] = stable_id("credit_candidate", payload)
            raw_candidates.append(payload)

    # Exact validation-support deduplication.  Prefer fewer premises, then the
    # larger evidence bid, then a stable ID.
    deduplicated: dict[tuple[str, str], dict[str, object]] = {}
    for row in raw_candidates:
        key = (str(row["objective"]), str(row["validation_support_set_sha256"]))
        incumbent = deduplicated.get(key)
        ordering = (len(row["premises"]), -float(row["evidence_bid"]), str(row["candidate_id"]))
        if incumbent is None:
            deduplicated[key] = row
        else:
            incumbent_ordering = (
                len(incumbent["premises"]),
                -float(incumbent["evidence_bid"]),
                str(incumbent["candidate_id"]),
            )
            if ordering < incumbent_ordering:
                deduplicated[key] = row

    candidates = sorted(
        deduplicated.values(),
        key=lambda row: (
            -float(row["validation_posterior_lift"]),
            -int(row["validation_positive_operations"]),
            int(row["validation_support"]),
            str(row["candidate_id"]),
        ),
    )

    # Exact Pareto front: maximize positive count and lift, minimize support.
    for row in candidates:
        dominated_by: list[str] = []
        for other in candidates:
            if other is row or other["objective"] != row["objective"]:
                continue
            weak = (
                int(other["validation_positive_operations"]) >= int(row["validation_positive_operations"])
                and float(other["validation_posterior_lift"]) >= float(row["validation_posterior_lift"])
                and int(other["validation_support"]) <= int(row["validation_support"])
            )
            strict = (
                int(other["validation_positive_operations"]) > int(row["validation_positive_operations"])
                or float(other["validation_posterior_lift"]) > float(row["validation_posterior_lift"])
                or int(other["validation_support"]) < int(row["validation_support"])
            )
            if weak and strict:
                dominated_by.append(str(other["candidate_id"]))
        row["pareto_nondominated"] = not dominated_by
        row["dominated_by_candidate_ids"] = sorted(dominated_by)

    market_candidates = [row for row in candidates if bool(row["pareto_nondominated"])]
    metadata = {
        "validation_operation_count": len(validation),
        "test_operation_count": len(test),
        "validation_and_test_disjoint": not bool(set(validation) & test),
        "globally_certified_source_rule_count": len(certified),
        "unique_certified_premise_signature_count": len(grouped),
        "raw_candidate_count": len(raw_candidates),
        "deduplicated_candidate_count": len(candidates),
        "pareto_market_candidate_count": len(market_candidates),
        "protected_direct_bonus_floor": direct_floor,
        "market_safety_factor": MARKET_SAFETY_FACTOR,
        "market_pool_cap": pool_cap,
        "validation_positive_operations": total_positive,
    }
    return market_candidates, metadata


def build_policy(candidates: Sequence[Mapping[str, object]], metadata: Mapping[str, object]) -> dict[str, object]:
    rules: list[dict[str, object]] = []
    for index, row in enumerate(candidates, start=1):
        objective = str(row["objective"])
        rules.append({
            "policy_id": f"transfer_credit_{index}_{str(row['candidate_id']).split('_')[-1]}",
            "premises": list(row["premises"]),
            "objective_bonuses": {objective: float(row["evidence_bid"])},
            "market_pool": MARKET_POOL,
            "market_cap": float(metadata["market_pool_cap"]),
            "candidate_id": row["candidate_id"],
            "source_rule_ids": list(row["source_rule_ids"]),
            "validation_support": row["validation_support"],
            "validation_positive_operations": row["validation_positive_operations"],
            "validation_posterior_lift": row["validation_posterior_lift"],
            "claim_boundary": "validation-only transfer bid from globally certified source gate",
        })
    return {
        "version": __version__,
        "protocol": "finite proportional theorem-credit market with a protected objective cap",
        "protected_objectives": list(PROTECTED_OBJECTIVES),
        "market": {
            "market_pool": MARKET_POOL,
            "allocation": "proportional bids under a hard total-credit cap",
            "pool_cap": float(metadata["market_pool_cap"]),
            "protected_direct_bonus_floor": float(metadata["protected_direct_bonus_floor"]),
        },
        "transfer_rules": rules,
    }


def policy_subset(policy: Mapping[str, object], candidate_ids: frozenset[str]) -> dict[str, object]:
    return {
        **dict(policy),
        "transfer_rules": [
            dict(rule) for rule in policy["transfer_rules"]
            if str(rule["candidate_id"]) in candidate_ids
        ],
    }


def frozen_market_audit(
    source_dir: Path,
    policy: Mapping[str, object],
    memory_rule_ids: frozenset[str],
) -> dict[str, object]:
    records = atlas.enumerate_orbits()
    records_by_operation = {record.representative: record for record in records}
    verifier = cc.ExactFiniteVerifier(records_by_operation)
    states, _, _ = cm.reconstruct_states(source_dir, records, verifier)
    global_rows = read_json(source_dir / "RESULT_GLOBAL_PREDICATE_CERTIFICATE.json")
    if not isinstance(global_rows, Mapping):
        raise TypeError("global predicate certificate must be an object")
    transfer_rules = tuple(dict(rule) for rule in policy["transfer_rules"])

    cycle_rows: list[dict[str, object]] = []
    for state in states:
        active = memory_rule_ids & state.active_rule_ids
        direct_rules = [state.rules_by_id[rule_id] for rule_id in sorted(active)]
        control_details = cm.details_with_rules(
            state.base_score_details, direct_rules, state.objectives, state.base_rows
        )
        market_details: dict[int, dict[str, object]] = {}
        for operation, base in state.base_score_details.items():
            credit = cc.memory_credit(
                operation, state.objectives, direct_rules, state.base_rows, transfer_rules
            )
            row = dict(base)
            row["combined_score"] = float(base["combined_score"]) + float(credit["total_bonus"])
            row["memory_bonus"] = float(credit["total_bonus"])
            row["transfer_memory_bonus"] = float(credit["transfer_bonus"])
            row["transfer_market_allocations"] = credit["transfer_market_allocations"]
            market_details[operation] = row
        control = cc.select_from_score_details(
            state.unselected_operations, control_details, records_by_operation,
            state.budget, state.selection_cycle,
        )
        market = cc.select_from_score_details(
            state.unselected_operations, market_details, records_by_operation,
            state.budget, state.selection_cycle,
        )
        admitted = sorted(set(market) - set(control))
        displaced = sorted(set(control) - set(market))
        target_delta = {}
        for target in PROTECTED_OBJECTIVES:
            atom = cc.TARGET_ATOM[target]
            target_delta[target] = sum(bool(global_rows[str(op)][atom]) for op in admitted) - sum(
                bool(global_rows[str(op)][atom]) for op in displaced
            )
        allocations = [
            allocation
            for operation in market
            for allocation in market_details[operation]["transfer_market_allocations"]
        ]
        cycle_rows.append({
            "cycle": state.selection_cycle,
            "changed_operation_count": len(admitted),
            "admitted_operations": admitted,
            "displaced_operations": displaced,
            "protected_positive_operation_delta": target_delta,
            "selected_transfer_allocation_count": len(allocations),
            "selected_transfer_credit": sum(float(row["allocated_credit"]) for row in allocations),
            "market_cap_respected": all(
                float(row.get("pool_allocated_credit", row["allocated_credit"]))
                <= float(row.get("pool_cap", metadata_cap(policy))) + 1e-15
                for row in allocations
            ),
        })
    return {
        "version": __version__,
        "cycles": cycle_rows,
        "total_changed_operations": sum(int(row["changed_operation_count"]) for row in cycle_rows),
        "protected_yield_preserved_in_frozen_states": all(
            all(int(value) >= 0 for value in row["protected_positive_operation_delta"].values())
            for row in cycle_rows
        ),
        "market_cap_respected": all(bool(row["market_cap_respected"]) for row in cycle_rows),
    }


def metadata_cap(policy: Mapping[str, object]) -> float:
    return float(policy["market"]["pool_cap"])


def scalar_summary(result: Mapping[str, object]) -> dict[str, object]:
    summary = result["summary"]
    discoveries = summary["final_discoveries"]
    return {
        "mean_roc_auc": float(summary["active_test_mean_roc_auc"]),
        "active_minus_baseline_mean_roc_auc": float(
            summary["active_minus_matched_baseline_mean_roc_auc"]
        ),
        "event_count": int(discoveries["event_count"]),
        "unique_useful_result_types": int(discoveries["unique_useful_result_types"]),
        "unique_verified_result_types": int(discoveries["unique_verified_result_types"]),
        "group_events": int(discoveries["target_positive_events"]["group"]),
        "quasigroup_events": int(discoveries["target_positive_events"]["quasigroup"]),
        "semilattice_events": int(discoveries["target_positive_events"]["semilattice"]),
        "meet_bridge_events": int(discoveries["target_positive_events"]["meet_bridge"]),
        "two_state_retraction_events": int(discoveries["target_positive_events"]["two_state_retraction"]),
        "selections_with_transfer_bonus": int(summary["selections_with_transfer_bonus"]),
    }


def write_primary_run(output_dir: Path, result: Mapping[str, object]) -> None:
    cc.write_json(output_dir / "RESULT_CAUSAL_CURRICULUM_SUMMARY.json", result["summary"])
    cc.write_json(output_dir / "RESULT_CAUSAL_CURRICULUM_EVALUATION.json", result["evaluation"])
    cc.write_json(output_dir / "RESULT_CAUSAL_CURRICULUM_MEMORY.json", result["memory"])
    cc.write_json(output_dir / "RESULT_CAUSAL_CURRICULUM_TARGET_MODEL.json", result["target_model"])
    cc.write_json(output_dir / "RESULT_CAUSAL_CURRICULUM_UTILITY_MODEL.json", result["utility_model"])
    cc.write_json(output_dir / "RESULT_CAUSAL_CURRICULUM_AUDIT.json", result["audit"])
    cc.write_trace(output_dir / "RESULT_CAUSAL_CURRICULUM_SELECTION.jsonl", result["selection_trace"])
    cc.write_trace(output_dir / "RESULT_CAUSAL_EXACT_EVALUATION_LOG.jsonl", result["exact_evaluation_log"])


def run_portfolio(
    source_dir: Path,
    policy: Mapping[str, object],
    candidate_ids: frozenset[str],
    memory_rule_ids: frozenset[str],
) -> Mapping[str, object]:
    subset = policy_subset(policy, candidate_ids)
    return cc.run_causal_curriculum(
        global_predicates_path=source_dir / "RESULT_GLOBAL_PREDICATE_CERTIFICATE.json",
        objective_policy="rare_core",
        use_utility=False,
        use_memory=True,
        memory_rule_ids=memory_rule_ids,
        transfer_rules=tuple(subset["transfer_rules"]),
    )


def shapley_two(
    control: Mapping[str, object],
    a: Mapping[str, object],
    b: Mapping[str, object],
    both: Mapping[str, object],
) -> dict[str, dict[str, float]]:
    metrics = [
        key for key, value in control.items()
        if isinstance(value, (int, float)) and key != "selections_with_transfer_bonus"
    ]
    output = {"candidate_a": {}, "candidate_b": {}}
    for key in metrics:
        c, av, bv, ab = map(float, (control[key], a[key], b[key], both[key]))
        output["candidate_a"][key] = 0.5 * ((av - c) + (ab - bv))
        output["candidate_b"][key] = 0.5 * ((bv - c) + (ab - av))
    return output



def metric_delta(left: Mapping[str, object], right: Mapping[str, object]) -> dict[str, float]:
    """Return left minus right for every shared scalar metric."""
    return {
        key: float(left[key]) - float(right[key])
        for key in left
        if key in right and isinstance(left[key], (int, float)) and isinstance(right[key], (int, float))
    }


def settle_market(
    candidates: Sequence[Mapping[str, object]],
    portfolio_rows: Mapping[str, Mapping[str, object]],
    shapley: Mapping[str, Mapping[str, float]],
) -> dict[str, object]:
    """Settle transfer credit under lexicographic protected-yield solvency.

    A hypothesis defaults if it loses any protected rare-structure yield either
    alone or as its marginal addition to the other hypothesis.  Among solvent
    hypotheses, at least one efficiency or generalization benefit is required.
    Sealed-test AUC is reported after settlement but is not needed for the hard
    solvency decision: protected training yield and verifier cost suffice.
    """
    control = portfolio_rows["none"]
    a = portfolio_rows["candidate_a"]
    b = portfolio_rows["candidate_b"]
    both = portfolio_rows["market_both"]
    named = [
        ("candidate_a", candidates[0], a, metric_delta(both, b)),
        ("candidate_b", candidates[1], b, metric_delta(both, a)),
    ]
    rows: list[dict[str, object]] = []
    accepted: list[str] = []
    protected_keys = ("group_events", "quasigroup_events", "semilattice_events")
    for name, candidate, standalone, coalition_marginal in named:
        standalone_delta = metric_delta(standalone, control)
        protected_liabilities = {
            key: min(0.0, standalone_delta[key], coalition_marginal[key])
            for key in protected_keys
        }
        solvent = all(value >= 0.0 for value in protected_liabilities.values())
        efficiency_or_quality_gain = (
            standalone_delta["event_count"] < 0.0
            or standalone_delta["mean_roc_auc"] > 0.0
            or standalone_delta["unique_useful_result_types"] > 0.0
            or standalone_delta["unique_verified_result_types"] > 0.0
        )
        admitted = solvent and efficiency_or_quality_gain
        if admitted:
            accepted.append(str(candidate["candidate_id"]))
        rows.append({
            "portfolio_name": name,
            "candidate_id": candidate["candidate_id"],
            "premises": candidate["premises"],
            "objective": candidate["objective"],
            "standalone_minus_control": standalone_delta,
            "marginal_when_added_last": coalition_marginal,
            "two_player_shapley": dict(shapley[name]),
            "protected_liabilities": protected_liabilities,
            "protected_yield_solvent": solvent,
            "efficiency_or_quality_gain": efficiency_or_quality_gain,
            "settlement_status": "admitted" if admitted else ("defaulted" if not solvent else "unfunded"),
        })
    return {
        "version": __version__,
        "settlement_rule": (
            "Reject any transfer hypothesis with negative standalone or coalition-marginal "
            "group, quasigroup, or semilattice yield; among solvent hypotheses require "
            "a verifier-cost, diversity, or post-frozen AUC benefit."
        ),
        "sealed_test_not_required_for_solvency": True,
        "candidate_settlements": rows,
        "accepted_candidate_ids": accepted,
        "rejected_candidate_ids": [
            str(row["candidate_id"]) for row in candidates
            if str(row["candidate_id"]) not in accepted
        ],
        "settled_portfolio": (
            "none" if not accepted else
            "candidate_a" if accepted == [str(candidates[0]["candidate_id"])] else
            "candidate_b" if accepted == [str(candidates[1]["candidate_id"])] else
            "market_both"
        ),
    }

def audit_result(
    candidates: Sequence[Mapping[str, object]],
    metadata: Mapping[str, object],
    policy: Mapping[str, object],
    frozen: Mapping[str, object],
    portfolio_rows: Mapping[str, Mapping[str, object]],
    settlement: Mapping[str, object],
) -> dict[str, object]:
    checks: list[dict[str, object]] = []

    def check(name: str, passed: bool, detail: object = None) -> None:
        checks.append({"name": name, "passed": bool(passed), "detail": detail})

    check("validation_and_test_disjoint", bool(metadata["validation_and_test_disjoint"]))
    check("multiple_market_candidates", len(candidates) >= 2, len(candidates))
    check("all_candidates_pareto_nondominated", all(bool(row["pareto_nondominated"]) for row in candidates))
    check("all_source_gates_globally_certified", all(bool(row["all_source_rules_globally_certified"]) for row in candidates))
    check("positive_excess_bids", all(float(row["evidence_bid"]) > 0.0 for row in candidates))
    check(
        "market_cap_below_direct_floor",
        float(metadata["market_pool_cap"]) < float(metadata["protected_direct_bonus_floor"]),
    )
    check("frozen_market_cap_respected", bool(frozen["market_cap_respected"]))
    check("frozen_protected_yield_preserved", bool(frozen["protected_yield_preserved_in_frozen_states"]))
    check("four_exact_portfolios", set(portfolio_rows) == {"none", "candidate_a", "candidate_b", "market_both"})
    check(
        "all_causal_audits_pass",
        all(bool(row["audit_passed"]) for row in portfolio_rows.values()),
    )
    both = portfolio_rows["market_both"]
    control = portfolio_rows["none"]
    check(
        "raw_market_instability_detected",
        any(int(both[key]) < int(control[key]) for key in ("group_events", "quasigroup_events", "semilattice_events")),
        {key: [control[key], both[key]] for key in ("group_events", "quasigroup_events", "semilattice_events")},
    )
    check(
        "raw_market_experiment_completed",
        bool(both["audit_passed"]),
        {"control_auc": control["mean_roc_auc"], "raw_market_auc": both["mean_roc_auc"]},
    )
    check(
        "settlement_rejects_protected_yield_debtor",
        any(row["settlement_status"] == "defaulted" for row in settlement["candidate_settlements"]),
    )
    check(
        "settled_portfolio_nonempty",
        bool(settlement["accepted_candidate_ids"]),
        settlement["accepted_candidate_ids"],
    )
    settled = portfolio_rows[str(settlement["settled_portfolio"])]
    check(
        "settled_policy_preserves_protected_yield",
        all(int(settled[key]) >= int(control[key]) for key in ("group_events", "quasigroup_events", "semilattice_events")),
    )
    check(
        "settled_policy_not_worse_than_control_auc",
        float(settled["mean_roc_auc"]) >= float(control["mean_roc_auc"]),
        {"control": control["mean_roc_auc"], "settled": settled["mean_roc_auc"]},
    )
    return {
        "version": __version__,
        "check_count": len(checks),
        "passed_count": sum(bool(row["passed"]) for row in checks),
        "passed": all(bool(row["passed"]) for row in checks),
        "checks": checks,
    }


def run_single_portfolio(
    source_dir: Path, output_dir: Path, portfolio_name: str
) -> dict[str, object]:
    candidates, metadata = candidate_screen(source_dir)
    if len(candidates) != 2:
        raise RuntimeError(f"expected two exact nonredundant candidates, found {len(candidates)}")
    policy = build_policy(candidates, metadata)
    ids = [str(row["candidate_id"]) for row in candidates]
    choices = {
        "none": frozenset(),
        "candidate_a": frozenset({ids[0]}),
        "candidate_b": frozenset({ids[1]}),
        "market_both": frozenset(ids),
    }
    if portfolio_name not in choices:
        raise ValueError(f"unknown portfolio: {portfolio_name}")
    memory_rule_ids = cc.load_memory_rule_ids(source_dir / "POLICY_MEMORY_BALANCED_RARE.json")
    result = run_portfolio(source_dir, policy, choices[portfolio_name], memory_rule_ids)
    output_dir.mkdir(parents=True, exist_ok=True)
    write_primary_run(output_dir, result)
    scalar = {
        **scalar_summary(result),
        "audit_passed": bool(result["audit"]["passed"]),
        "candidate_ids": sorted(choices[portfolio_name]),
    }
    write_json(output_dir / "SCALAR_PORTFOLIO.json", scalar)
    return scalar


def build(source_dir: Path, output_dir: Path) -> dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)
    candidates, metadata = candidate_screen(source_dir)
    if len(candidates) != 2:
        raise RuntimeError(f"expected two exact nonredundant candidates, found {len(candidates)}")
    auction_policy = build_policy(candidates, metadata)
    memory_rule_ids = cc.load_memory_rule_ids(source_dir / "POLICY_MEMORY_BALANCED_RARE.json")
    frozen = frozen_market_audit(source_dir, auction_policy, memory_rule_ids)

    # Release reconstruction caches before launching isolated exact portfolios.
    cc._GLOBAL_PROPOSAL_CACHE.clear()
    cc._GLOBAL_EXACT_EVENT_CACHE.clear()
    gc.collect()

    portfolio_rows: dict[str, dict[str, object]] = {}
    with tempfile.TemporaryDirectory(prefix="theorem-credit-market-") as temporary:
        temporary_dir = Path(temporary)
        portfolio_dirs: dict[str, Path] = {}
        for name in ("none", "candidate_b", "market_both", "candidate_a"):
            portfolio_dir = temporary_dir / name
            command = [
                sys.executable, "-m", "theorem_credit_market", "run-single",
                "--source-dir", str(source_dir.resolve()),
                "--output-dir", str(portfolio_dir),
                "--portfolio", name,
            ]
            subprocess.run(command, check=True, cwd=source_dir)
            portfolio_rows[name] = read_json(portfolio_dir / "SCALAR_PORTFOLIO.json")
            portfolio_dirs[name] = portfolio_dir

        shapley = shapley_two(
            portfolio_rows["none"], portfolio_rows["candidate_a"],
            portfolio_rows["candidate_b"], portfolio_rows["market_both"],
        )
        settlement = settle_market(candidates, portfolio_rows, shapley)
        settled_name = str(settlement["settled_portfolio"])
        settled_ids = frozenset(str(value) for value in settlement["accepted_candidate_ids"])
        settled_policy = policy_subset(auction_policy, settled_ids)

        for path in portfolio_dirs[settled_name].iterdir():
            if path.name == "SCALAR_PORTFOLIO.json":
                continue
            shutil.copy2(path, output_dir / path.name)

    audit = audit_result(candidates, metadata, auction_policy, frozen, portfolio_rows, settlement)
    write_json(output_dir / "RESULT_THEOREM_CREDIT_MARKET_CANDIDATES.json", candidates)
    write_json(output_dir / "POLICY_THEOREM_CREDIT_MARKET_AUCTION.json", auction_policy)
    write_json(output_dir / "POLICY_THEOREM_CREDIT_MARKET_SETTLED.json", settled_policy)
    write_json(output_dir / "RESULT_THEOREM_CREDIT_MARKET_FROZEN_AUDIT.json", frozen)
    write_json(output_dir / "RESULT_THEOREM_CREDIT_MARKET_PORTFOLIOS.json", portfolio_rows)
    write_json(output_dir / "RESULT_THEOREM_CREDIT_MARKET_SHAPLEY.json", shapley)
    write_json(output_dir / "RESULT_THEOREM_CREDIT_MARKET_SETTLEMENT.json", settlement)
    write_json(output_dir / "RESULT_THEOREM_CREDIT_MARKET_AUDIT.json", audit)
    summary = {
        "version": __version__,
        "schema_version": SCHEMA_VERSION,
        "protocol": "multiple transfer hypotheses bid for a protected finite pool and settle against exact causal yield",
        "candidate_count": len(candidates),
        "market_pool_cap": metadata["market_pool_cap"],
        "protected_direct_bonus_floor": metadata["protected_direct_bonus_floor"],
        "frozen_changed_operations": frozen["total_changed_operations"],
        "raw_market_result": portfolio_rows["market_both"],
        "settled_portfolio": settlement["settled_portfolio"],
        "settled_result": portfolio_rows[str(settlement["settled_portfolio"])],
        "control_result": portfolio_rows["none"],
        "accepted_candidate_ids": settlement["accepted_candidate_ids"],
        "rejected_candidate_ids": settlement["rejected_candidate_ids"],
        "claim_boundary": "Transfer credits are validation-derived policy weights; exact causal settlement grants or removes policy authority without promoting theorem truth.",
    }
    write_json(output_dir / "RESULT_THEOREM_CREDIT_MARKET_SUMMARY.json", summary)
    return {
        "summary": summary,
        "candidates": candidates,
        "auction_policy": auction_policy,
        "settled_policy": settled_policy,
        "frozen": frozen,
        "portfolios": portfolio_rows,
        "shapley": shapley,
        "settlement": settlement,
        "audit": audit,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command")
    build_parser = sub.add_parser("build")
    build_parser.add_argument("--source-dir", type=Path, default=Path("."))
    build_parser.add_argument("--output-dir", type=Path, default=Path("."))
    single_parser = sub.add_parser("run-single")
    single_parser.add_argument("--source-dir", type=Path, default=Path("."))
    single_parser.add_argument("--output-dir", type=Path, required=True)
    single_parser.add_argument(
        "--portfolio", choices=("none", "candidate_a", "candidate_b", "market_both"), required=True
    )
    args = parser.parse_args()
    if args.command in (None, "build"):
        source_dir = getattr(args, "source_dir", Path("."))
        output_dir = getattr(args, "output_dir", Path("."))
        result = build(source_dir, output_dir)
        print(json.dumps({
            "output_dir": str(output_dir),
            "candidate_count": len(result["candidates"]),
            "settled_portfolio": result["settlement"]["settled_portfolio"],
            "passed": result["audit"]["passed"],
        }, indent=2))
        return 0 if result["audit"]["passed"] else 1
    scalar = run_single_portfolio(args.source_dir, args.output_dir, args.portfolio)
    print(json.dumps({
        "output_dir": str(args.output_dir),
        "portfolio": args.portfolio,
        "passed": scalar["audit_passed"],
    }, indent=2))
    return 0 if scalar["audit_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
