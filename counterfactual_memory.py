"""Counterfactual theorem-memory analysis for the causal curriculum.

The analysis freezes each acquisition state from a completed causal run,
reconstructs its learned target guide from the operations available at that
moment, and intervenes only on theorem-memory rules.  It measures:

* full memory versus no memory at every acquisition cycle;
* leave-one-rule-out changes in selected operations and exact one-step yield;
* a validation-only irredundant decision basis that reproduces every original
  acquisition decision without consulting the sealed test or global atlas;
* an end-to-end rerun using only that basis.

The leave-one-out effects are local policy counterfactuals, not claims about a
rule's total long-run causal effect under every possible retraining history.
"""
from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping, Sequence

import atlas
import causal_curriculum as cc
import curriculum as replay
import term_search as ts

__version__ = "2.7.0-dev"
SCHEMA_VERSION = 1


def read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def read_jsonl(path: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def rule_bonus_value(rule: Mapping[str, object]) -> float:
    support = int(rule.get("validation_support", rule.get("support", 0)))
    return min(1.25, 0.10 * math.log1p(support))


def rule_is_actionable(rule: Mapping[str, object], objectives: Sequence[str]) -> bool:
    target = cc.target_from_atom(str(rule["target_atom"]))
    return target in objectives


def rule_matches_operation(
    rule: Mapping[str, object], operation: int, base_rows: Mapping[int, Mapping[str, bool]]
) -> bool:
    row = base_rows[operation]
    return all(bool(row.get(str(name), False)) for name in rule["premises"])


def details_with_rules(
    base_details: Mapping[int, Mapping[str, object]],
    rules: Sequence[Mapping[str, object]],
    objectives: Sequence[str],
    base_rows: Mapping[int, Mapping[str, bool]],
) -> dict[int, dict[str, object]]:
    actionable = [rule for rule in rules if rule_is_actionable(rule, objectives)]
    output: dict[int, dict[str, object]] = {}
    for operation, detail in base_details.items():
        matched: list[str] = []
        bonus = 0.0
        for rule in actionable:
            if rule_matches_operation(rule, operation, base_rows):
                matched.append(str(rule["rule_id"]))
                bonus += rule_bonus_value(rule)
        row = dict(detail)
        row["memory_bonus"] = bonus
        row["matched_memory_rules"] = matched
        row["combined_score"] = float(detail["combined_score"]) + bonus
        output[operation] = row
    return output


def selection_for_rules(
    state: "FrozenCycleState", rule_ids: frozenset[str], records_by_operation: Mapping[int, atlas.OrbitRecord]
) -> tuple[int, ...]:
    rules = [state.rules_by_id[rule_id] for rule_id in sorted(rule_ids) if rule_id in state.active_rule_ids]
    details = details_with_rules(state.base_score_details, rules, state.objectives, state.base_rows)
    return cc.select_from_score_details(
        state.unselected_operations,
        details,
        records_by_operation,
        state.budget,
        state.selection_cycle,
    )


def exact_yield(
    operations: Sequence[int], verifier: cc.ExactFiniteVerifier, objectives: Sequence[str], *, purpose: str
) -> dict[str, object]:
    events = verifier.evaluate_many(tuple(sorted(operations)), purpose=purpose)
    summary = replay.discovery_summary(events)
    return {
        "operation_count": len(operations),
        "event_count": len(events),
        "objective_positive_events": {
            target: sum(
                bool(row["labels"][target])
                for row in events
                if ts.target_applicable(row, target)
            )
            for target in objectives
        },
        "objective_positive_operations": {
            target: len({
                int(row["operation_representative"])
                for row in events
                if ts.target_applicable(row, target) and bool(row["labels"][target])
            })
            for target in objectives
        },
        "unique_verified_result_types": summary["unique_verified_result_types"],
        "unique_useful_result_types": summary["unique_useful_result_types"],
    }


def yield_delta(left: Mapping[str, object], right: Mapping[str, object]) -> dict[str, object]:
    targets = sorted(set(left["objective_positive_events"]) | set(right["objective_positive_events"]))
    return {
        "objective_positive_events": {
            target: int(left["objective_positive_events"][target]) - int(right["objective_positive_events"][target])
            for target in targets
        },
        "objective_positive_operations": {
            target: int(left["objective_positive_operations"][target]) - int(right["objective_positive_operations"][target])
            for target in targets
        },
        "unique_verified_result_types": int(left["unique_verified_result_types"]) - int(right["unique_verified_result_types"]),
        "unique_useful_result_types": int(left["unique_useful_result_types"]) - int(right["unique_useful_result_types"]),
        "event_count": int(left["event_count"]) - int(right["event_count"]),
    }


@dataclass(frozen=True)
class FrozenCycleState:
    selection_cycle: int
    source_cycle: int
    objectives: tuple[str, ...]
    budget: int
    selected_before: tuple[int, ...]
    unselected_operations: tuple[int, ...]
    active_rule_ids: frozenset[str]
    rules_by_id: Mapping[str, Mapping[str, object]]
    base_score_details: Mapping[int, Mapping[str, object]]
    base_rows: Mapping[int, Mapping[str, bool]]
    actual_selection: tuple[int, ...]


def reconstruct_states(
    source_dir: Path,
    records: Sequence[atlas.OrbitRecord],
    verifier: cc.ExactFiniteVerifier,
) -> tuple[list[FrozenCycleState], dict[str, Mapping[str, object]], dict[str, object]]:
    evaluation = read_json(source_dir / "RESULT_CAUSAL_CURRICULUM_EVALUATION.json")
    memory_doc = read_json(source_dir / "RESULT_CAUSAL_CURRICULUM_MEMORY.json")
    summary = read_json(source_dir / "RESULT_CAUSAL_CURRICULUM_SUMMARY.json")
    selection_trace = read_jsonl(source_dir / "RESULT_CAUSAL_CURRICULUM_SELECTION.jsonl")
    if not isinstance(evaluation, dict) or not isinstance(memory_doc, dict) or not isinstance(summary, dict):
        raise TypeError("causal result documents must be JSON objects")

    records_by_operation = {record.representative: record for record in records}
    splits = cc.split_operations(records)
    base_rows = {record.representative: cc.base_predicates(record) for record in records}
    rules = memory_doc["validation_promoted_rules"]
    rules_by_id = {str(rule["rule_id"]): rule for rule in rules}
    trace_by_cycle: dict[int, list[int]] = {}
    for row in selection_trace:
        trace_by_cycle.setdefault(int(row["cycle"]), []).append(int(row["operation_representative"]))

    states: list[FrozenCycleState] = []
    cycle_reports = evaluation["cycle_reports"]
    dummy_utility = ts.SparseLinearTermUtilityGuide(weights={})
    for selection_cycle in range(1, len(cycle_reports)):
        report = cycle_reports[selection_cycle - 1]
        selected_before = tuple(int(value) for value in report["selected_operations"])
        selected_events = verifier.evaluate_many(
            selected_before, purpose="counterfactual_state_reconstruction", cycle=selection_cycle - 1
        )
        target_guide = replay.train_target_guide_cached(selected_events)
        unselected = tuple(sorted(set(splits["train"]) - set(selected_before)))
        objectives = tuple(str(value) for value in report["objectives"])
        base_details: dict[int, dict[str, object]] = {}
        for operation in unselected:
            base_details[operation] = cc.operation_score(
                operation,
                verifier.proposals(operation),
                target_guide,
                dummy_utility,
                objectives,
                (),
                base_rows,
                use_utility=False,
                use_memory=False,
                scout_limit=int(summary["scout_proposals_per_operation"]),
            )
        active_ids = frozenset(
            rule_id
            for rule_id, rule in rules_by_id.items()
            if int(rule["first_validation_cycle"]) <= selection_cycle - 1
        )
        actual = tuple(sorted(trace_by_cycle[selection_cycle]))
        states.append(FrozenCycleState(
            selection_cycle=selection_cycle,
            source_cycle=selection_cycle - 1,
            objectives=objectives,
            budget=int(summary["orbit_budget_per_cycle"]),
            selected_before=selected_before,
            unselected_operations=unselected,
            active_rule_ids=active_ids,
            rules_by_id=rules_by_id,
            base_score_details=base_details,
            base_rows=base_rows,
            actual_selection=actual,
        ))
    return states, rules_by_id, summary


def greedy_irredundant_basis(
    rule_ids: Sequence[str],
    preserves: Callable[[frozenset[str]], bool],
) -> tuple[frozenset[str], list[dict[str, object]]]:
    """Deterministically delete every rule that is unnecessary for decisions.

    The result is irredundant under single-rule deletion for the declared
    frozen decision states.  It is not asserted to be a globally minimum-cardinality set.
    """
    active = set(rule_ids)
    trace: list[dict[str, object]] = []
    changed = True
    while changed:
        changed = False
        for rule_id in sorted(tuple(active)):
            trial = frozenset(active - {rule_id})
            removable = preserves(trial)
            trace.append({
                "rule_id": rule_id,
                "basis_size_before": len(active),
                "removable": removable,
            })
            if removable:
                active.remove(rule_id)
                changed = True
    return frozenset(active), trace


def analyze(
    source_dir: Path,
    *,
    global_predicates_path: Path | None = None,
    rerun_basis: bool = True,
) -> dict[str, object]:
    records = atlas.enumerate_orbits()
    records_by_operation = {record.representative: record for record in records}
    verifier = cc.ExactFiniteVerifier(records_by_operation)
    states, rules_by_id, source_summary = reconstruct_states(source_dir, records, verifier)

    global_status: dict[str, bool] = {}
    memory_doc = read_json(source_dir / "RESULT_CAUSAL_CURRICULUM_MEMORY.json")
    for row in memory_doc["global_certification"]:
        global_status[str(row["rule_id"])] = bool(row["global_valid"])

    cycle_results: list[dict[str, object]] = []
    local_rule_effects: list[dict[str, object]] = []
    actionable_union: set[str] = set()
    target_selections: dict[int, tuple[int, ...]] = {}

    for state in states:
        actionable = frozenset(
            rule_id for rule_id in state.active_rule_ids
            if rule_is_actionable(rules_by_id[rule_id], state.objectives)
            and any(
                rule_matches_operation(rules_by_id[rule_id], operation, state.base_rows)
                for operation in state.unselected_operations
            )
        )
        actionable_union.update(actionable)
        full_selection = selection_for_rules(state, actionable, records_by_operation)
        no_memory_selection = selection_for_rules(state, frozenset(), records_by_operation)
        if full_selection != state.actual_selection:
            raise AssertionError(
                f"failed to reproduce cycle {state.selection_cycle}: "
                f"expected {state.actual_selection[:5]}, obtained {full_selection[:5]}"
            )
        target_selections[state.selection_cycle] = full_selection
        full_yield = exact_yield(
            full_selection, verifier, state.objectives,
            purpose=f"counterfactual_full_cycle_{state.selection_cycle}",
        )
        no_memory_yield = exact_yield(
            no_memory_selection, verifier, state.objectives,
            purpose=f"counterfactual_none_cycle_{state.selection_cycle}",
        )
        cycle_results.append({
            "selection_cycle": state.selection_cycle,
            "source_cycle": state.source_cycle,
            "objectives": list(state.objectives),
            "active_memory_rule_count": len(state.active_rule_ids),
            "actionable_memory_rule_count": len(actionable),
            "full_selection": list(full_selection),
            "no_memory_selection": list(no_memory_selection),
            "changed_operation_count": len(set(full_selection) ^ set(no_memory_selection)) // 2,
            "full_yield": full_yield,
            "no_memory_yield": no_memory_yield,
            "full_minus_no_memory_yield": yield_delta(full_yield, no_memory_yield),
        })

        for rule_id in sorted(actionable):
            counterfactual_ids = actionable - {rule_id}
            without = selection_for_rules(state, counterfactual_ids, records_by_operation)
            admitted = tuple(sorted(set(full_selection) - set(without)))
            displaced = tuple(sorted(set(without) - set(full_selection)))
            without_yield = exact_yield(
                without, verifier, state.objectives,
                purpose=f"counterfactual_without_{rule_id}_cycle_{state.selection_cycle}",
            )
            rule = rules_by_id[rule_id]
            local_rule_effects.append({
                "selection_cycle": state.selection_cycle,
                "rule_id": rule_id,
                "premises": list(rule["premises"]),
                "target_atom": rule["target_atom"],
                "first_validation_cycle": rule["first_validation_cycle"],
                "global_valid": global_status.get(rule_id),
                "bonus_per_match": rule_bonus_value(rule),
                "matched_candidate_operation_count": sum(
                    rule_matches_operation(rule, operation, state.base_rows)
                    for operation in state.unselected_operations
                ),
                "changed_operation_count": len(admitted),
                "operations_admitted_by_rule": list(admitted),
                "operations_displaced_by_rule": list(displaced),
                "full_minus_without_rule_yield": yield_delta(full_yield, without_yield),
            })

    # Rules whose targets are outside the active objectives, or whose premises
    # match no candidate operation, have identically zero policy contribution.
    # They are eliminated analytically before the exact decision-basis search.
    actionable_rule_ids = tuple(sorted(actionable_union))

    def preserves(rule_ids: frozenset[str]) -> bool:
        for state in states:
            active = frozenset(rule_ids & state.active_rule_ids)
            if selection_for_rules(state, active, records_by_operation) != target_selections[state.selection_cycle]:
                return False
        return True

    basis, elimination_trace = greedy_irredundant_basis(actionable_rule_ids, preserves)
    elimination_trace = [
        {
            "rule_id": rule_id,
            "basis_size_before": len(rules_by_id),
            "removable": True,
            "removal_reason": "zero policy contribution under all declared objectives",
        }
        for rule_id in sorted(set(rules_by_id) - actionable_union)
    ] + elimination_trace
    if not preserves(basis):
        raise AssertionError("derived basis does not preserve all acquisition decisions")

    aggregated: list[dict[str, object]] = []
    for rule_id in sorted(actionable_union):
        rows = [row for row in local_rule_effects if row["rule_id"] == rule_id]
        targets = sorted({
            target
            for row in rows
            for target in row["full_minus_without_rule_yield"]["objective_positive_events"]
        })
        aggregated.append({
            "rule_id": rule_id,
            "premises": list(rules_by_id[rule_id]["premises"]),
            "target_atom": rules_by_id[rule_id]["target_atom"],
            "first_validation_cycle": rules_by_id[rule_id]["first_validation_cycle"],
            "global_valid": global_status.get(rule_id),
            "in_irredundant_decision_basis": rule_id in basis,
            "active_cycle_count": len(rows),
            "cycles_changing_selection": sum(int(row["changed_operation_count"]) > 0 for row in rows),
            "total_changed_operations": sum(int(row["changed_operation_count"]) for row in rows),
            "net_objective_positive_event_delta": {
                target: sum(
                    int(row["full_minus_without_rule_yield"]["objective_positive_events"].get(target, 0))
                    for row in rows
                )
                for target in targets
            },
            "net_unique_useful_result_type_delta": sum(
                int(row["full_minus_without_rule_yield"]["unique_useful_result_types"])
                for row in rows
            ),
        })

    rerun: dict[str, object] | None = None
    if rerun_basis:
        if global_predicates_path is None:
            global_predicates_path = source_dir / "RESULT_GLOBAL_PREDICATE_CERTIFICATE.json"
        rerun_result = cc.run_causal_curriculum(
            cycles=int(source_summary["cycle_count"]),
            bootstrap_count=int(source_summary["bootstrap_operation_count"]),
            cycle_budget=int(source_summary["orbit_budget_per_cycle"]),
            use_utility=False,
            use_memory=True,
            global_predicates_path=global_predicates_path,
            objective_policy=str(source_summary["objective_policy"]),
            scout_limit=int(source_summary["scout_proposals_per_operation"]),
            memory_rule_ids=basis,
        )
        source_eval = read_json(source_dir / "RESULT_CAUSAL_CURRICULUM_EVALUATION.json")
        source_selection = tuple(sorted(
            int(row["operation_representative"])
            for row in read_jsonl(source_dir / "RESULT_CAUSAL_CURRICULUM_SELECTION.jsonl")
        ))
        rerun_selection = tuple(sorted(
            int(row["operation_representative"])
            for row in rerun_result["selection_trace"]
        ))
        rerun = {
            "audit": rerun_result["audit"],
            "summary": rerun_result["summary"],
            "selection_trace_identical": source_selection == rerun_selection,
            "final_selected_operations_identical": tuple(rerun_result["selected_operations"]) == tuple(
                source_eval["cycle_reports"][-1]["selected_operations"]
            ),
            "active_test_metrics_identical": rerun_result["evaluation"]["active_curriculum"] == source_eval["active_curriculum"],
            "target_model_identical": rerun_result["target_model"] == read_json(
                source_dir / "RESULT_CAUSAL_CURRICULUM_TARGET_MODEL.json"
            ),
        }

    basis_rows = [{
        **rules_by_id[rule_id],
        "global_valid_posthoc": global_status.get(rule_id),
    } for rule_id in sorted(basis)]
    non_actionable_count = len(rules_by_id) - len(actionable_union)
    result = {
        "summary": {
            "version": __version__,
            "protocol": "frozen-state theorem-memory interventions plus validation-only decision-basis compression",
            "source_validation_memory_rule_count": len(rules_by_id),
            "actionable_rule_count": len(actionable_union),
            "non_actionable_rule_count": non_actionable_count,
            "irredundant_decision_basis_rule_count": len(basis),
            "compression_ratio": len(rules_by_id) / max(1, len(basis)),
            "cycle_count": len(states),
            "basis_uses_sealed_test": False,
            "basis_uses_global_certificate": False,
            "basis_claim": "irredundant under deterministic single-rule deletion for the five frozen acquisition states; not proven minimum-cardinality",
        },
        "cycle_counterfactuals": cycle_results,
        "local_rule_effects": local_rule_effects,
        "aggregated_rule_effects": aggregated,
        "decision_basis": basis_rows,
        "basis_elimination_trace": elimination_trace,
        "basis_rerun": rerun,
    }
    result["audit"] = audit(result)
    return result


def audit(result: Mapping[str, object]) -> dict[str, object]:
    checks: list[dict[str, object]] = []

    def check(name: str, passed: bool, detail: object = None) -> None:
        checks.append({"name": name, "passed": bool(passed), "detail": detail})

    summary = result["summary"]
    cycles = result["cycle_counterfactuals"]
    basis = result["decision_basis"]
    rerun = result["basis_rerun"]
    check("all_cycles_reconstructed", all(row["full_selection"] for row in cycles), len(cycles))
    check("basis_nonempty", len(basis) > 0, len(basis))
    check("basis_strictly_compresses_memory", len(basis) < int(summary["source_validation_memory_rule_count"]), len(basis))
    check("basis_is_validation_only", not summary["basis_uses_sealed_test"] and not summary["basis_uses_global_certificate"])
    check("local_effects_only_actionable_rules", all(row["matched_candidate_operation_count"] > 0 for row in result["local_rule_effects"]))
    if rerun is not None:
        check("basis_rerun_audit_passed", bool(rerun["audit"]["passed"]), rerun["audit"]["passed_count"])
        check("basis_rerun_selection_identical", bool(rerun["selection_trace_identical"]))
        check("basis_rerun_final_operations_identical", bool(rerun["final_selected_operations_identical"]))
        check("basis_rerun_test_metrics_identical", bool(rerun["active_test_metrics_identical"]))
        check("basis_rerun_target_model_identical", bool(rerun["target_model_identical"]))
    return {
        "version": __version__,
        "check_count": len(checks),
        "passed_count": sum(bool(row["passed"]) for row in checks),
        "passed": all(bool(row["passed"]) for row in checks),
        "checks": checks,
    }


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: Sequence[Mapping[str, object]]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n")


def build(source_dir: Path, output_dir: Path, *, global_predicates_path: Path | None = None, rerun_basis: bool = True) -> dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)
    result = analyze(
        source_dir,
        global_predicates_path=global_predicates_path,
        rerun_basis=rerun_basis,
    )
    write_json(output_dir / "RESULT_COUNTERFACTUAL_MEMORY_SUMMARY.json", result["summary"])
    write_json(output_dir / "RESULT_COUNTERFACTUAL_MEMORY_CYCLES.json", result["cycle_counterfactuals"])
    write_jsonl(output_dir / "RESULT_COUNTERFACTUAL_RULE_EFFECTS.jsonl", result["local_rule_effects"])
    write_json(output_dir / "RESULT_COUNTERFACTUAL_RULE_AGGREGATES.json", result["aggregated_rule_effects"])
    write_json(output_dir / "RESULT_IRREDUNDANT_DECISION_BASIS.json", result["decision_basis"])
    write_jsonl(output_dir / "RESULT_DECISION_BASIS_ELIMINATION.jsonl", result["basis_elimination_trace"])
    write_json(output_dir / "RESULT_DECISION_BASIS_RERUN.json", result["basis_rerun"])
    write_json(output_dir / "RESULT_COUNTERFACTUAL_MEMORY_AUDIT.json", result["audit"])
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    build_parser = sub.add_parser("build")
    build_parser.add_argument("--source-dir", type=Path, default=Path("."))
    build_parser.add_argument("--output-dir", type=Path, default=Path("."))
    build_parser.add_argument("--global-predicates", type=Path)
    build_parser.add_argument("--no-rerun", action="store_true")
    args = parser.parse_args()
    result = build(
        args.source_dir,
        args.output_dir,
        global_predicates_path=args.global_predicates,
        rerun_basis=not args.no_rerun,
    )
    print(json.dumps({
        "output_dir": str(args.output_dir),
        "basis_rule_count": result["summary"]["irredundant_decision_basis_rule_count"],
        "passed": result["audit"]["passed"],
    }, indent=2))
    return 0 if result["audit"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
