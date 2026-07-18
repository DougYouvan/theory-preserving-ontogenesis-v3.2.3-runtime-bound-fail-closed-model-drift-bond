"""Online theorem-credit ledger with shadow settlement.

Transfer hypotheses do not control the live training episode while provisional.
At each cycle they are tested in exact shadow portfolios against the current
learned state.  The verifier evaluates only operations whose acquisition would
change.  Candidate assets, liabilities, decay, and status are updated online.
Solvent vested candidates are exported for the next causal episode.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Mapping, Sequence

import atlas
import causal_curriculum as cc
import curriculum as replay
import term_search as ts
import theorem_credit_market as tcm

__version__ = "3.1.0-dev"
SCHEMA_VERSION = 1
DECAY = 0.85
EXPIRY_STREAK = 3
PROTECTED = ("group", "quasigroup", "semilattice")


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def subset_rules(policy: Mapping[str, object], ids: frozenset[str]) -> tuple[dict[str, object], ...]:
    return tuple(dict(row) for row in policy["transfer_rules"] if str(row["candidate_id"]) in ids)


def adjusted_score_details(
    base_details: Mapping[int, Mapping[str, object]],
    operations: Sequence[int],
    objectives: Sequence[str],
    memory_rules: Sequence[Mapping[str, object]],
    base_rows: Mapping[int, Mapping[str, bool]],
    transfer_rules: Sequence[Mapping[str, object]],
) -> dict[int, dict[str, object]]:
    output: dict[int, dict[str, object]] = {}
    for operation in operations:
        row = dict(base_details[operation])
        credit = cc.memory_credit(operation, objectives, memory_rules, base_rows, transfer_rules)
        old_transfer = float(row.get("transfer_memory_bonus", 0.0))
        row["combined_score"] = float(row["combined_score"]) - old_transfer + float(credit["transfer_bonus"])
        row["memory_bonus"] = float(credit["total_bonus"])
        row["direct_memory_bonus"] = float(credit["direct_bonus"])
        row["transfer_memory_bonus"] = float(credit["transfer_bonus"])
        row["matched_memory_rules"] = list(credit["matched_rule_ids"])
        row["matched_transfer_rules"] = [x for x in credit["matched_rule_ids"] if x.startswith("transfer_")]
        row["transfer_market_allocations"] = list(credit["transfer_market_allocations"])
        output[operation] = row
    return output


def summary_for_operations(
    operations: Sequence[int],
    events_by_operation: Mapping[int, Sequence[Mapping[str, object]]],
) -> dict[str, float]:
    events = tuple(row for op in sorted(operations) for row in events_by_operation[op])
    summary = replay.discovery_summary(events)
    return {
        "event_count": float(summary["event_count"]),
        "unique_useful_result_types": float(summary["unique_useful_result_types"]),
        "unique_verified_result_types": float(summary["unique_verified_result_types"]),
        **{f"{target}_events": float(summary["target_positive_events"][target]) for target in ts.TARGETS},
    }


def delta(left: Mapping[str, float], right: Mapping[str, float]) -> dict[str, float]:
    return {key: float(left[key]) - float(right[key]) for key in left}


def average(left: Mapping[str, float], right: Mapping[str, float]) -> dict[str, float]:
    return {key: 0.5 * (float(left[key]) + float(right[key])) for key in left}


def initial_ledger(candidates: Sequence[Mapping[str, object]]) -> dict[str, dict[str, object]]:
    return {
        str(row["candidate_id"]): {
            "candidate_id": str(row["candidate_id"]),
            "premises": list(row["premises"]),
            "objective": str(row["objective"]),
            "status": "probation",
            "balance": 0.0,
            "vested_fraction": 0.0,
            "activity_cycles": 0,
            "inactive_streak": 0,
            "cumulative_shapley": {},
            "protected_liability": {target: 0.0 for target in PROTECTED},
            "history": [],
        }
        for row in candidates
    }


def update_entry(
    entry: dict[str, object],
    *,
    cycle: int,
    standalone: Mapping[str, float],
    added_last: Mapping[str, float],
    shapley: Mapping[str, float],
    changed_operations: int,
    vesting_threshold: float,
) -> None:
    cumulative = dict(entry.get("cumulative_shapley", {}))
    for key, value in shapley.items():
        cumulative[key] = float(cumulative.get(key, 0.0)) + float(value)
    entry["cumulative_shapley"] = cumulative

    liabilities = dict(entry["protected_liability"])
    hard_default = False
    for target in PROTECTED:
        key = f"{target}_events"
        liability = min(0.0, float(standalone[key]), float(added_last[key]))
        if liability < 0.0:
            liabilities[target] = float(liabilities[target]) + liability
            hard_default = True
    entry["protected_liability"] = liabilities

    if changed_operations:
        entry["activity_cycles"] = int(entry["activity_cycles"]) + 1
        entry["inactive_streak"] = 0
    else:
        entry["inactive_streak"] = int(entry["inactive_streak"]) + 1

    protected_gain = sum(max(0.0, float(shapley[f"{target}_events"])) for target in PROTECTED)
    verifier_saving = max(0.0, -float(shapley["event_count"]))
    diversity_gain = max(0.0, float(shapley["unique_useful_result_types"]))
    # Secondary discoveries are reported but cannot capitalize authority for a
    # protected-objective transfer.  Only protected yield or verifier savings
    # can vest policy credit.
    earned = protected_gain + 0.01 * verifier_saving
    secondary_dividend = 0.02 * diversity_gain
    balance = DECAY * float(entry["balance"]) + earned

    if hard_default:
        entry["status"] = "defaulted"
        balance = min(balance, -1.0)
        vested = 0.0
    elif int(entry["inactive_streak"]) >= EXPIRY_STREAK and balance <= 0.0:
        entry["status"] = "dormant"
        vested = 0.0
    else:
        vested = min(1.0, max(0.0, balance / vesting_threshold))
        entry["status"] = "vested" if vested >= 1.0 else "probation"
    entry["balance"] = balance
    entry["vested_fraction"] = vested
    entry["history"].append({
        "cycle": cycle,
        "changed_operation_count": changed_operations,
        "standalone_delta": dict(standalone),
        "added_last_delta": dict(added_last),
        "shapley_delta": dict(shapley),
        "earned_credit": earned,
        "secondary_dividend": secondary_dividend,
        "post_decay_balance": balance,
        "status": entry["status"],
        "vested_fraction": vested,
    })


def build_funded_policy(
    auction_policy: Mapping[str, object], ledger: Mapping[str, Mapping[str, object]]
) -> dict[str, object]:
    funded = []
    for row in auction_policy["transfer_rules"]:
        entry = ledger[str(row["candidate_id"])]
        if entry["status"] != "vested":
            continue
        fraction = float(entry["vested_fraction"])
        out = dict(row)
        out["objective_bonuses"] = {
            key: float(value) * fraction for key, value in row["objective_bonuses"].items()
        }
        out["online_ledger_balance"] = float(entry["balance"])
        out["online_vested_fraction"] = fraction
        funded.append(out)
    return {
        **{key: value for key, value in auction_policy.items() if key != "transfer_rules"},
        "version": __version__,
        "protocol": "online shadow-settled theorem credit funded for the next episode",
        "transfer_rules": funded,
    }


def run_online_ledger(source_dir: Path) -> dict[str, object]:
    candidates, metadata = tcm.candidate_screen(source_dir)
    auction_policy = tcm.build_policy(candidates, metadata)
    if len(candidates) != 2:
        raise RuntimeError(f"expected two market candidates, found {len(candidates)}")
    ids = tuple(str(row["candidate_id"]) for row in candidates)
    portfolios = {
        "none": frozenset(),
        "a": frozenset({ids[0]}),
        "b": frozenset({ids[1]}),
        "both": frozenset(ids),
    }

    records = atlas.enumerate_orbits()
    records_by_operation = {record.representative: record for record in records}
    splits = cc.split_operations(records)
    verifier = cc.ExactFiniteVerifier(records_by_operation)
    base_rows = {record.representative: cc.base_predicates(record) for record in records}
    validation_events = verifier.evaluate_many(splits["validation"], purpose="validation")
    validation_by_operation = replay.group_events(validation_events)
    validation_predicates = cc.predicates_for_operations(splits["validation"], records_by_operation, validation_by_operation)
    bootstrap = replay.bootstrap_operations(splits["train"], records_by_operation, cc.BOOTSTRAP_ORBITS)
    selected = set(bootstrap)
    training_events: dict[int, tuple[dict[str, object], ...]] = {}
    shadow_events: dict[int, tuple[dict[str, object], ...]] = {}
    memory: dict[str, dict[str, object]] = {}
    memory_ids = cc.load_memory_rule_ids(source_dir / "POLICY_MEMORY_BALANCED_RARE.json")
    ledger = initial_ledger(candidates)
    vesting_threshold = float(metadata["protected_direct_bonus_floor"])
    cycle_ledger: list[dict[str, object]] = []
    selection_trace: list[dict[str, object]] = []
    objective_streaks: Counter[str] = Counter()
    previous_objectives: tuple[str, ...] = ()
    previous_positive_counts = {target: 0 for target in ts.TARGETS}
    final_target = None

    for cycle in range(cc.DEFAULT_CYCLES + 1):
        for operation in sorted(selected):
            if operation not in training_events:
                training_events[operation] = verifier.evaluate(operation, purpose="training_acquisition", cycle=cycle)
        selected_events = tuple(row for op in sorted(selected) for row in training_events[op])
        target_guide = replay.train_target_guide_cached(selected_events)
        utility_guide, _ = replay.train_utility_guide_cached(selected_events, target_guide, seed=260 + cycle, epochs=5, learning_rate=0.16)
        validation_metrics = replay.evaluate_guide(validation_events, target_guide)
        selected_predicates = cc.predicates_for_operations(sorted(selected), records_by_operation, training_events)
        mined = replay.mine_rules(sorted(selected), selected_predicates)
        validated = cc.validate_rules_named(mined, splits["validation"], validation_predicates, prefix="validation")
        for rule in validated:
            if rule["validation_valid"] and str(rule["rule_id"]) not in memory:
                stored = dict(rule); stored["first_discovery_cycle"] = cycle; stored["first_validation_cycle"] = cycle
                memory[str(rule["rule_id"])] = stored
        positive_counts = cc._positive_operation_counts(selected_events)
        recent_gain = {target: positive_counts[target] - previous_positive_counts[target] for target in ts.TARGETS}
        need = cc.objective_need(selected_events, validation_metrics, list(memory.values()), objective_streaks, recent_gain)
        objectives = cc.choose_objectives(need, policy="rare_core")
        new_streaks: Counter[str] = Counter()
        for target in ts.TARGETS:
            new_streaks[target] = objective_streaks[target] + 1 if target in objectives and target in previous_objectives else (1 if target in objectives else 0)
        objective_streaks = new_streaks
        final_target = target_guide
        previous_objectives = objectives
        previous_positive_counts = positive_counts
        if cycle == cc.DEFAULT_CYCLES:
            break

        unselected = sorted(set(splits["train"]) - selected)
        active_memory = [rule for rule in memory.values() if str(rule["rule_id"]) in memory_ids]
        base_details: dict[int, dict[str, object]] = {}
        for operation in unselected:
            base_details[operation] = cc.operation_score(
                operation, verifier.proposals(operation), target_guide, utility_guide,
                objectives, active_memory, base_rows, transfer_rules=(), use_utility=False,
                use_memory=True, scout_limit=8,
            )
        portfolio_choices: dict[str, tuple[int, ...]] = {}
        portfolio_details: dict[str, dict[int, dict[str, object]]] = {}
        for name, candidate_ids in portfolios.items():
            rules = subset_rules(auction_policy, candidate_ids)
            details = adjusted_score_details(base_details, unselected, objectives, active_memory, base_rows, rules)
            choice = cc.select_from_score_details(unselected, details, records_by_operation, cc.ORBIT_BUDGET_PER_CYCLE, cycle + 1)
            portfolio_choices[name] = choice
            portfolio_details[name] = details

        unique_shadow = set().union(*map(set, portfolio_choices.values()))
        for operation in sorted(unique_shadow):
            if operation not in shadow_events and operation not in training_events:
                shadow_events[operation] = verifier.evaluate(operation, purpose="online_credit_shadow", cycle=cycle + 1)
        event_map: dict[int, Sequence[Mapping[str, object]]] = {**training_events, **shadow_events}
        cumulative_summaries = {
            name: summary_for_operations(tuple(sorted(selected | set(choice))), event_map)
            for name, choice in portfolio_choices.items()
        }
        standalone_a = delta(cumulative_summaries["a"], cumulative_summaries["none"])
        standalone_b = delta(cumulative_summaries["b"], cumulative_summaries["none"])
        added_last_a = delta(cumulative_summaries["both"], cumulative_summaries["b"])
        added_last_b = delta(cumulative_summaries["both"], cumulative_summaries["a"])
        shapley_a = average(standalone_a, added_last_a)
        shapley_b = average(standalone_b, added_last_b)
        update_entry(ledger[ids[0]], cycle=cycle + 1, standalone=standalone_a, added_last=added_last_a, shapley=shapley_a,
                     changed_operations=len(set(portfolio_choices["a"]) ^ set(portfolio_choices["none"])), vesting_threshold=vesting_threshold)
        update_entry(ledger[ids[1]], cycle=cycle + 1, standalone=standalone_b, added_last=added_last_b, shapley=shapley_b,
                     changed_operations=len(set(portfolio_choices["b"]) ^ set(portfolio_choices["none"])), vesting_threshold=vesting_threshold)
        cycle_ledger.append({
            "cycle": cycle + 1,
            "objectives": list(objectives),
            "portfolio_changed_operation_counts": {
                name: len(set(choice) ^ set(portfolio_choices["none"])) for name, choice in portfolio_choices.items()
            },
            "portfolio_admitted_operations": {
                name: sorted(set(choice) - set(portfolio_choices["none"])) for name, choice in portfolio_choices.items()
            },
            "portfolio_displaced_operations": {
                name: sorted(set(portfolio_choices["none"]) - set(choice)) for name, choice in portfolio_choices.items()
            },
            "candidate_a": {"standalone": standalone_a, "added_last": added_last_a, "shapley": shapley_a},
            "candidate_b": {"standalone": standalone_b, "added_last": added_last_b, "shapley": shapley_b},
            "post_cycle_status": {cid: {"status": ledger[cid]["status"], "balance": ledger[cid]["balance"], "vested_fraction": ledger[cid]["vested_fraction"]} for cid in ids},
        })

        control_choice = portfolio_choices["none"]
        for operation in control_choice:
            detail = portfolio_details["none"][operation]
            selection_trace.append({"cycle": cycle + 1, "operation_representative": operation, "objectives": list(objectives), **detail})
        selected.update(control_choice)

    assert final_target is not None
    test_events = verifier.evaluate_many(splits["test"], purpose="sealed_test_final")
    active_test = replay.evaluate_guide(test_events, final_target)
    no_transfer_summary = summary_for_operations(tuple(sorted(selected)), training_events)
    funded_policy = build_funded_policy(auction_policy, ledger)
    exact_settlement = json.loads((source_dir / "RESULT_THEOREM_CREDIT_MARKET_SETTLEMENT.json").read_text(encoding="utf-8"))
    audit = audit_online(ledger, funded_policy, cycle_ledger, selected, training_events, shadow_events, frozenset(str(x) for x in exact_settlement["accepted_candidate_ids"]))
    counterfactual_only = set(shadow_events) - selected
    counterfactual_event_overhead = sum(len(shadow_events[operation]) for operation in counterfactual_only)
    return {
        "version": __version__, "schema_version": SCHEMA_VERSION,
        "protocol": "one live no-transfer curriculum with exact per-cycle shadow portfolios and next-episode vesting",
        "candidates": candidates, "metadata": {**metadata, "online_vesting_threshold": vesting_threshold}, "ledger": ledger,
        "cycle_ledger": cycle_ledger, "funded_policy": funded_policy,
        "live_no_transfer_result": {**no_transfer_summary, "mean_roc_auc": float(active_test["mean_roc_auc"])},
        "selected_operations": sorted(selected),
        "shadow_evaluated_operation_count": len(shadow_events),
        "counterfactual_only_operation_count": len(counterfactual_only),
        "counterfactual_only_operations": sorted(counterfactual_only),
        "counterfactual_event_overhead": counterfactual_event_overhead,
        "selection_trace": selection_trace, "audit": audit,
    }


def audit_online(
    ledger: Mapping[str, Mapping[str, object]], funded_policy: Mapping[str, object],
    cycles: Sequence[Mapping[str, object]], selected: set[int],
    training_events: Mapping[int, object], shadow_events: Mapping[int, object],
    exact_accepted_ids: frozenset[str],
) -> dict[str, object]:
    checks = []
    def check(name: str, passed: bool, detail: object = None) -> None:
        checks.append({"name": name, "passed": bool(passed), "detail": detail})
    statuses = [str(row["status"]) for row in ledger.values()]
    check("five_online_settlement_cycles", len(cycles) == 5, len(cycles))
    check("shadow_evaluations_exist", bool(shadow_events), len(shadow_events))
    counterfactual_only = set(shadow_events) - selected
    check("counterfactual_only_not_in_live_training", not bool(counterfactual_only & set(training_events)), sorted(counterfactual_only & set(training_events)))
    check("one_candidate_vests", statuses.count("vested") == 1, statuses)
    check("one_candidate_withheld", statuses.count("vested") == 1 and len(statuses) == 2, statuses)
    funded_ids = frozenset(str(r["candidate_id"]) for r in funded_policy["transfer_rules"])
    check("funded_policy_contains_only_vested", len(funded_ids) == 1, sorted(funded_ids))
    check("retrospective_funding_matches_prior_exact_settlement", funded_ids == exact_accepted_ids, {"online": sorted(funded_ids), "exact": sorted(exact_accepted_ids)})
    check("vested_has_no_protected_liability", all(all(float(v) >= 0 for v in row["protected_liability"].values()) for row in ledger.values() if row["status"] == "vested"))
    check("withheld_credit_below_direct_authority", all(float(row["vested_fraction"]) < 1.0 for row in ledger.values() if row["status"] != "vested"), statuses)
    check("balances_finite", all(math.isfinite(float(row["balance"])) for row in ledger.values()))
    check("sealed_test_not_used_for_ledger", all("roc_auc" not in json.dumps(row) for row in cycles))
    return {"version": __version__, "check_count": len(checks), "passed_count": sum(r["passed"] for r in checks), "passed": all(r["passed"] for r in checks), "checks": checks}


def confirm_funded(source_dir: Path, output_dir: Path) -> dict[str, object]:
    policy_path = output_dir / "POLICY_ONLINE_THEOREM_CREDIT_FUNDED.json"
    if not policy_path.exists():
        raise FileNotFoundError("run the online ledger build before confirmation")
    command = [
        sys.executable, str((source_dir / "causal_curriculum.py").resolve()), "build",
        "--output-dir", str(output_dir.resolve()),
        "--global-predicates", str((source_dir / "RESULT_GLOBAL_PREDICATE_CERTIFICATE.json").resolve()),
        "--objective-policy", "rare_core", "--no-utility",
        "--memory-basis", str((source_dir / "POLICY_MEMORY_BALANCED_RARE.json").resolve()),
        "--transfer-policy", str(policy_path.resolve()),
    ]
    subprocess.run(command, check=True, cwd=source_dir)
    summary = json.loads((output_dir / "RESULT_CAUSAL_CURRICULUM_SUMMARY.json").read_text(encoding="utf-8"))
    discoveries = summary["final_discoveries"]
    scalar = {
        "mean_roc_auc": float(summary["active_test_mean_roc_auc"]),
        "active_minus_baseline_mean_roc_auc": float(summary["active_minus_matched_baseline_mean_roc_auc"]),
        "event_count": int(discoveries["event_count"]),
        "unique_useful_result_types": int(discoveries["unique_useful_result_types"]),
        "unique_verified_result_types": int(discoveries["unique_verified_result_types"]),
        "group_events": int(discoveries["target_positive_events"]["group"]),
        "quasigroup_events": int(discoveries["target_positive_events"]["quasigroup"]),
        "semilattice_events": int(discoveries["target_positive_events"]["semilattice"]),
        "meet_bridge_events": int(discoveries["target_positive_events"]["meet_bridge"]),
        "two_state_retraction_events": int(discoveries["target_positive_events"]["two_state_retraction"]),
        "audit_passed": bool(json.loads((output_dir / "RESULT_CAUSAL_CURRICULUM_AUDIT.json").read_text(encoding="utf-8"))["passed"]),
    }
    write_json(output_dir / "RESULT_ONLINE_FUNDED_CONFIRMATION.json", scalar)
    expected = json.loads((source_dir / "RESULT_THEOREM_CREDIT_MARKET_SUMMARY.json").read_text())["settled_result"]
    keys = ("mean_roc_auc", "event_count", "unique_useful_result_types", "unique_verified_result_types", "group_events", "quasigroup_events", "semilattice_events")
    comparison = {key: {"online": scalar[key], "v3_exact_settlement": expected[key], "equal": scalar[key] == expected[key]} for key in keys}
    comparison["all_equal"] = all(comparison[key]["equal"] for key in keys)
    write_json(output_dir / "RESULT_ONLINE_VS_EXHAUSTIVE_SETTLEMENT.json", comparison)
    return {"scalar": scalar, "comparison": comparison}


def build(source_dir: Path, output_dir: Path, confirm: bool = False) -> dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)
    result = run_online_ledger(source_dir)
    write_json(output_dir / "RESULT_ONLINE_THEOREM_CREDIT_LEDGER.json", result["ledger"])
    write_json(output_dir / "RESULT_ONLINE_THEOREM_CREDIT_CYCLES.json", result["cycle_ledger"])
    write_json(output_dir / "POLICY_ONLINE_THEOREM_CREDIT_FUNDED.json", result["funded_policy"])
    funded_ids = [str(row["candidate_id"]) for row in result["funded_policy"]["transfer_rules"]]
    withheld_ids = sorted(set(result["ledger"]) - set(funded_ids))
    summary = {
        "version": __version__,
        "schema_version": SCHEMA_VERSION,
        "protocol": result["protocol"],
        "candidate_count": len(result["candidates"]),
        "online_vesting_threshold": result["metadata"]["online_vesting_threshold"],
        "funded_candidate_ids": funded_ids,
        "withheld_candidate_ids": withheld_ids,
        "candidate_balances": {candidate_id: float(row["balance"]) for candidate_id, row in result["ledger"].items()},
        "candidate_statuses": {candidate_id: str(row["status"]) for candidate_id, row in result["ledger"].items()},
        "live_no_transfer_result": result["live_no_transfer_result"],
        "shadow_evaluated_operation_count": result["shadow_evaluated_operation_count"],
        "counterfactual_only_operation_count": result["counterfactual_only_operation_count"],
        "counterfactual_event_overhead": result["counterfactual_event_overhead"],
        "audit_passed": bool(result["audit"]["passed"]),
        "claim_boundary": "Online shadow evidence funds next-episode policy credit; prior exhaustive settlement is used only for retrospective validation of this development checkpoint.",
    }
    write_json(output_dir / "RESULT_ONLINE_THEOREM_CREDIT_SUMMARY.json", summary)
    write_json(output_dir / "RESULT_ONLINE_THEOREM_CREDIT_AUDIT.json", result["audit"])
    if confirm:
        confirmation = confirm_funded(source_dir, output_dir)
        result["confirmation"] = confirmation["scalar"]
        result["comparison"] = confirmation["comparison"]
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    build_parser = sub.add_parser("build")
    build_parser.add_argument("--source-dir", type=Path, default=Path("."))
    build_parser.add_argument("--output-dir", type=Path, default=Path("."))
    confirm_parser = sub.add_parser("confirm")
    confirm_parser.add_argument("--source-dir", type=Path, default=Path("."))
    confirm_parser.add_argument("--output-dir", type=Path, default=Path("."))
    args = parser.parse_args()
    if args.command == "build":
        result = build(args.source_dir, args.output_dir, confirm=False)
        passed = bool(result["audit"]["passed"])
        print(json.dumps({"output_dir": str(args.output_dir), "passed": passed, "funded_candidate_count": len(result["funded_policy"]["transfer_rules"])}, indent=2))
        return 0 if passed else 1
    result = confirm_funded(args.source_dir, args.output_dir)
    passed = bool(result["scalar"]["audit_passed"]) and bool(result["comparison"]["all_equal"])
    print(json.dumps({"output_dir": str(args.output_dir), "passed": passed, "matches_exhaustive_settlement": result["comparison"]["all_equal"]}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
