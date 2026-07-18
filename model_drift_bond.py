"""Model-drift bonds, authority tranches, and delayed-credit clawbacks.

The online ledger grants a candidate gross policy capital.  This module does
not spend that entire balance.  It numerically brackets the transition to
the fully funded causal path and deploys a release-declared tranche above that bracket, reserves the
remainder as a drift bond, measures exact target-model displacement after the
funded episode, and claws back authority when delayed protected-yield debt is
observed.

The activation decision never uses sealed-test AUC.  AUC is reported only as a
retrospective evaluation metric after the causal policies are frozen.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Mapping, Sequence

import term_search as ts

__version__ = "3.2.3"
SCHEMA_VERSION = 5
PROTECTED = ("group", "quasigroup", "semilattice")
ACTIVATION_FRACTION = 0.30
SEARCH_TOLERANCE = 1.2e-6


def read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def runtime_metadata() -> dict[str, object]:
    """Return the deterministic runtime contract used by cached evidence.

    Machine-specific paths and host names are intentionally excluded.  Fields
    that can alter interpreter ordering, floating-point behavior, byte
    serialization, or compiled execution are bound explicitly.
    """
    return {
        "python_version": platform.python_version(),
        "python_version_info": {
            "major": sys.version_info.major,
            "minor": sys.version_info.minor,
            "micro": sys.version_info.micro,
            "releaselevel": sys.version_info.releaselevel,
            "serial": sys.version_info.serial,
        },
        "python_implementation": platform.python_implementation(),
        "python_compiler": platform.python_compiler(),
        "platform_system": platform.system(),
        "platform_release": platform.release(),
        "platform_machine": platform.machine(),
        "byteorder": sys.byteorder,
        "float_info": {
            "radix": sys.float_info.radix,
            "mant_dig": sys.float_info.mant_dig,
            "epsilon": sys.float_info.epsilon,
            "min_exp": sys.float_info.min_exp,
            "max_exp": sys.float_info.max_exp,
            "rounds": sys.float_info.rounds,
        },
        "python_hash_seed": os.environ.get("PYTHONHASHSEED", "not-set"),
    }


def canonical_json_sha256(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def require_causal_runtime() -> None:
    """Reject executions whose actual hash seed contradicts run provenance."""
    expected = str(CAUSAL_RUN_PARAMETERS["python_hash_seed"])
    actual = os.environ.get("PYTHONHASHSEED", "not-set")
    if actual != expected:
        raise RuntimeError(
            f"causal execution requires PYTHONHASHSEED={expected}; observed {actual}"
        )


CAUSAL_INPUT_FILES = (
    "RESULT_GLOBAL_PREDICATE_CERTIFICATE.json",
    "RESULT_IRREDUNDANT_DECISION_BASIS.json",
    "RESULT_TERM_SEARCH_TRACES.jsonl",
    "POLICY_ONLINE_THEOREM_CREDIT_FUNDED.json",
    "POLICY_THEOREM_CREDIT_MARKET_AUCTION.json",
    "RESULT_ONLINE_THEOREM_CREDIT_LEDGER.json",
    "RESULT_ONLINE_THEOREM_CREDIT_SUMMARY.json",
    "atlas.py",
    "causal_curriculum.py",
    "curriculum.py",
    "learned_guide.py",
    "model_drift_bond.py",
    "reproduce.py",
    "term_search.py",
    "theory_memory.py",
    "pyproject.toml",
    "requirements.txt",
)

CAUSAL_RUN_PARAMETERS = {
    "cycles": 5,
    "bootstrap_count": 128,
    "cycle_budget": 128,
    "objective_policy": "rare_core",
    "scout_limit": 8,
    "use_utility": False,
    "use_memory": True,
    "python_hash_seed": 0,
}


def causal_input_hashes(source_dir: Path) -> dict[str, str]:
    missing = [name for name in CAUSAL_INPUT_FILES if not (source_dir / name).is_file()]
    if missing:
        raise FileNotFoundError(
            "missing provenance-bound causal inputs: " + ", ".join(missing)
        )
    return {name: sha256_file(source_dir / name) for name in CAUSAL_INPUT_FILES}


def episode_identity(
    source_dir: Path, transfer_policy: Mapping[str, object] | None
) -> dict[str, object]:
    return {
        "version": __version__,
        "schema_version": SCHEMA_VERSION,
        "runtime_contract": runtime_metadata(),
        "causal_input_sha256": causal_input_hashes(source_dir),
        "causal_run_parameters": dict(CAUSAL_RUN_PARAMETERS),
        "effective_transfer_policy_sha256": canonical_json_sha256(transfer_policy),
    }


def operation_sequence(run_dir: Path) -> tuple[tuple[int, int], ...]:
    rows = [json.loads(line) for line in (run_dir / "RESULT_CAUSAL_CURRICULUM_SELECTION.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    return tuple((int(row["cycle"]), int(row["operation_representative"])) for row in rows)


def sequence_sha256(sequence: Sequence[tuple[int, int]]) -> str:
    payload = json.dumps(list(sequence), separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def cycle_displacement(control: Sequence[tuple[int, int]], candidate: Sequence[tuple[int, int]]) -> dict[str, object]:
    control_by_cycle = {cycle: set() for cycle in range(1, 6)}
    candidate_by_cycle = {cycle: set() for cycle in range(1, 6)}
    for cycle, operation in control:
        control_by_cycle.setdefault(cycle, set()).add(operation)
    for cycle, operation in candidate:
        candidate_by_cycle.setdefault(cycle, set()).add(operation)
    cycles = []
    total = 0
    admitted_all: set[int] = set()
    displaced_all: set[int] = set()
    for cycle in sorted(set(control_by_cycle) | set(candidate_by_cycle)):
        admitted = sorted(candidate_by_cycle.get(cycle, set()) - control_by_cycle.get(cycle, set()))
        displaced = sorted(control_by_cycle.get(cycle, set()) - candidate_by_cycle.get(cycle, set()))
        symmetric = len(admitted) + len(displaced)
        total += symmetric
        admitted_all.update(admitted)
        displaced_all.update(displaced)
        cycles.append({
            "cycle": cycle,
            "admitted_operations": admitted,
            "displaced_operations": displaced,
            "symmetric_difference_count": symmetric,
        })
    return {
        "cycle_rows": cycles,
        "operation_cycle_symmetric_difference_count": total,
        "unique_admitted_operation_count": len(admitted_all),
        "unique_displaced_operation_count": len(displaced_all),
        "unique_operation_symmetric_difference_count": len(admitted_all | displaced_all),
    }


def scalar_result(run_dir: Path) -> dict[str, float | int | bool]:
    summary = read_json(run_dir / "RESULT_CAUSAL_CURRICULUM_SUMMARY.json")
    if not isinstance(summary, Mapping):
        raise TypeError("invalid causal summary")
    discoveries = summary["final_discoveries"]
    audit = read_json(run_dir / "RESULT_CAUSAL_CURRICULUM_AUDIT.json")
    return {
        "mean_roc_auc": float(summary["active_test_mean_roc_auc"]),
        "active_minus_baseline_mean_roc_auc": float(summary["active_minus_matched_baseline_mean_roc_auc"]),
        "event_count": int(discoveries["event_count"]),
        "unique_useful_result_types": int(discoveries["unique_useful_result_types"]),
        "unique_verified_result_types": int(discoveries["unique_verified_result_types"]),
        **{f"{target}_events": int(discoveries["target_positive_events"][target]) for target in ts.TARGETS},
        "audit_passed": bool(audit["passed"]),
    }


def result_delta(candidate: Mapping[str, float | int | bool], control: Mapping[str, float | int | bool]) -> dict[str, float]:
    keys = [key for key, value in control.items() if key != "audit_passed" and isinstance(value, (int, float))]
    return {key: float(candidate[key]) - float(control[key]) for key in keys}


def protected_debt(delta: Mapping[str, float]) -> dict[str, object]:
    counts = {target: max(0.0, -float(delta[f"{target}_events"])) for target in PROTECTED}
    return {
        "counts": counts,
        "total_lost_protected_events": sum(counts.values()),
        "has_debt": any(value > 0.0 for value in counts.values()),
    }


def public_target_parameters(model: ts.TargetLogOddsGuide, target: str) -> tuple[float, dict[str, float]]:
    """Reconstruct log-odds parameters from public model fields.

    This intentionally avoids the guide's private ``_weights`` method so the
    bond audit depends only on the serialized, documented model state.
    """
    counts = model.target_counts[target]
    prior = math.log((counts["positive"] + model.alpha) / (counts["negative"] + model.alpha))
    vocabulary_size = len(model.vocabulary)
    positive_denominator = model.token_totals_positive[target] + model.alpha * vocabulary_size
    negative_denominator = model.token_totals_negative[target] + model.alpha * vocabulary_size
    denominator_shift = math.log(negative_denominator / positive_denominator)
    positive = model.token_counts_positive[target]
    negative = model.token_counts_negative[target]
    weights = {
        token: math.log((positive.get(token, 0) + model.alpha) / (negative.get(token, 0) + model.alpha))
        + denominator_shift
        for token in sorted(set(positive) | set(negative))
    }
    return prior, weights


def target_model_drift(control_path: Path, candidate_path: Path) -> dict[str, object]:
    control_doc = read_json(control_path)
    candidate_doc = read_json(candidate_path)
    if not isinstance(control_doc, Mapping) or not isinstance(candidate_doc, Mapping):
        raise TypeError("invalid target model")
    control = ts.TargetLogOddsGuide.from_dict(control_doc)
    candidate = ts.TargetLogOddsGuide.from_dict(candidate_doc)
    rows: dict[str, dict[str, object]] = {}
    for target in ts.TARGETS:
        control_prior, control_weights = public_target_parameters(control, target)
        candidate_prior, candidate_weights = public_target_parameters(candidate, target)
        vocabulary = sorted(set(control_weights) | set(candidate_weights))
        differences = [candidate_weights.get(token, 0.0) - control_weights.get(token, 0.0) for token in vocabulary]
        control_norm = math.sqrt(math.fsum(value * value for value in control_weights.values()))
        difference_norm = math.sqrt(math.fsum(value * value for value in differences))
        parameter_control_norm = math.sqrt(control_prior * control_prior + control_norm * control_norm)
        prior_delta = candidate_prior - control_prior
        parameter_difference_norm = math.sqrt(prior_delta * prior_delta + difference_norm * difference_norm)
        rows[target] = {
            "prior_delta": prior_delta,
            "weight_l2_difference": difference_norm,
            "weight_relative_l2_difference": difference_norm / max(control_norm, 1e-15),
            "weight_rms_difference": math.sqrt(math.fsum(value * value for value in differences) / max(1, len(differences))),
            "weight_max_absolute_difference": max((abs(value) for value in differences), default=0.0),
            "parameter_l2_difference_including_prior": parameter_difference_norm,
            "parameter_relative_l2_difference_including_prior": parameter_difference_norm / max(parameter_control_norm, 1e-15),
            "positive_event_count_delta": int(candidate.target_counts[target]["positive"] - control.target_counts[target]["positive"]),
            "negative_event_count_delta": int(candidate.target_counts[target]["negative"] - control.target_counts[target]["negative"]),
        }
    protected_max = max(float(rows[target]["weight_relative_l2_difference"]) for target in PROTECTED)
    protected_mean = sum(float(rows[target]["weight_relative_l2_difference"]) for target in PROTECTED) / len(PROTECTED)
    all_max = max(float(row["weight_relative_l2_difference"]) for row in rows.values())
    protected_parameter_max = max(float(rows[target]["parameter_relative_l2_difference_including_prior"]) for target in PROTECTED)
    protected_parameter_mean = sum(float(rows[target]["parameter_relative_l2_difference_including_prior"]) for target in PROTECTED) / len(PROTECTED)
    all_parameter_max = max(float(row["parameter_relative_l2_difference_including_prior"]) for row in rows.values())
    return {
        "targets": rows,
        "metric_definition": "relative L2 displacement of serialized target-guide parameters; the primary metric includes the prior/intercept and token weights",
        "protected_max_parameter_relative_l2_difference": protected_parameter_max,
        "protected_mean_parameter_relative_l2_difference": protected_parameter_mean,
        "all_target_max_parameter_relative_l2_difference": all_parameter_max,
        "legacy_weight_only_metrics": {
        "protected_max_relative_l2_difference": protected_max,
        "protected_mean_relative_l2_difference": protected_mean,
        "all_target_max_relative_l2_difference": all_max,
        },
        "control_model_sha256": hashlib.sha256(control_path.read_bytes()).hexdigest(),
        "candidate_model_sha256": hashlib.sha256(candidate_path.read_bytes()).hexdigest(),
        "models_identical": control_path.read_bytes() == candidate_path.read_bytes(),
    }


def create_activation_policy(source_dir: Path, fraction: float = ACTIVATION_FRACTION) -> dict[str, object]:
    policy = read_json(source_dir / "POLICY_ONLINE_THEOREM_CREDIT_FUNDED.json")
    if not isinstance(policy, Mapping):
        raise TypeError("invalid funded policy")
    out = json.loads(json.dumps(policy))
    full_cap = float(out["market"]["pool_cap"])
    activation_cap = full_cap * fraction
    out["version"] = __version__
    out["protocol"] = "model-drift-bond release-declared above-breakpoint authority tranche"
    out["market"]["full_safe_pool_cap"] = full_cap
    out["market"]["pool_cap"] = activation_cap
    out["market"]["activation_fraction"] = fraction
    out["market"]["retained_authority_fraction"] = 1.0 - fraction
    for row in out["transfer_rules"]:
        row["market_cap"] = activation_cap
        row["bond_activation_fraction"] = fraction
        row["bond_provisional"] = True
    return out


def create_broad_stress_policy(source_dir: Path) -> dict[str, object]:
    auction = read_json(source_dir / "POLICY_THEOREM_CREDIT_MARKET_AUCTION.json")
    if not isinstance(auction, Mapping):
        raise TypeError("invalid auction policy")
    broad = [row for row in auction["transfer_rules"] if "has_short_two_state_meet_bridge" in row["premises"]]
    if len(broad) != 1:
        raise RuntimeError("expected one broad stress candidate")
    return {
        **{key: value for key, value in auction.items() if key != "transfer_rules"},
        "version": __version__,
        "protocol": "forced broad-candidate deployment for delayed-credit clawback stress test",
        "transfer_rules": broad,
    }


def allocated_credit(policy: Mapping[str, object]) -> float:
    rules = list(policy["transfer_rules"])
    if not rules:
        return 0.0
    bids = [max(float(value) for value in row["objective_bonuses"].values()) for row in rules]
    caps = [float(row.get("market_cap", math.inf)) for row in rules]
    return min(sum(bids), min(caps))


def bond_account(
    *,
    candidate_id: str,
    online_balance: float,
    deployed_credit: float,
    direct_authority_floor: float,
    drift: Mapping[str, object],
    delayed_delta: Mapping[str, float],
    displacement: Mapping[str, object],
    admission_source: str,
) -> dict[str, object]:
    debt = protected_debt(delayed_delta)
    primary_drift = float(
        drift.get(
            "protected_max_parameter_relative_l2_difference",
            drift.get("protected_max_relative_l2_difference", 0.0),
        )
    )
    drift_surcharge = direct_authority_floor * min(1.0, primary_drift)
    debt_notional = direct_authority_floor * float(debt["total_lost_protected_events"])
    base_bond_requirement = deployed_credit + drift_surcharge
    clawback_liability = 0.0
    if bool(debt["has_debt"]):
        clawback_liability = deployed_credit + drift_surcharge + debt_notional
    retained_capital = online_balance - deployed_credit
    capital_adequate = online_balance >= base_bond_requirement and not bool(debt["has_debt"])
    status = "matured_bonded" if capital_adequate else ("revoked_clawback" if debt["has_debt"] else "withheld_underfunded")
    nonprotected_event_losses = {
        target: max(0.0, -float(delayed_delta.get(f"{target}_events", 0.0)))
        for target in ts.TARGETS
        if target not in PROTECTED
    }
    return {
        "candidate_id": candidate_id,
        "admission_source": admission_source,
        "online_gross_capital": online_balance,
        "deployed_authority_credit": deployed_credit,
        "retained_capital_after_deployment": retained_capital,
        "authority_utilization_fraction_of_gross_capital": 0.0 if online_balance <= 0.0 else deployed_credit / online_balance,
        "model_drift_surcharge": drift_surcharge,
        "bond_sizing_model_drift": primary_drift,
        "base_bond_requirement": base_bond_requirement,
        "bond_coverage_ratio": 0.0 if base_bond_requirement <= 0.0 else online_balance / base_bond_requirement,
        "capital_adequate": capital_adequate,
        "delayed_protected_debt": debt,
        "nonprotected_event_loss_vector": nonprotected_event_losses,
        "total_lost_nonprotected_events": sum(nonprotected_event_losses.values()),
        "unique_result_type_delta": {
            "useful": float(delayed_delta.get("unique_useful_result_types", 0.0)),
            "verified": float(delayed_delta.get("unique_verified_result_types", 0.0)),
        },
        "protected_debt_notional": debt_notional,
        "clawback_liability": clawback_liability,
        "post_episode_status": status,
        "selection_distribution_displacement": dict(displacement),
        "target_model_drift": dict(drift),
        "delayed_result_delta_vs_control": dict(delayed_delta),
    }


FINANCIAL_SIGNATURE_KEYS = (
    "model_drift_surcharge",
    "base_bond_requirement",
    "bond_coverage_ratio",
    "capital_adequate",
    "protected_debt_notional",
    "clawback_liability",
    "post_episode_status",
)


def financial_signature(account: Mapping[str, object]) -> dict[str, object]:
    return {key: account[key] for key in FINANCIAL_SIGNATURE_KEYS}


def auc_poison_invariance(
    account: Mapping[str, object], direct_authority_floor: float
) -> bool:
    poisoned_delta = dict(account["delayed_result_delta_vs_control"])
    poisoned_delta["mean_roc_auc"] = 1.0e300
    poisoned_delta["active_minus_baseline_mean_roc_auc"] = -1.0e300
    poisoned_drift = dict(account["target_model_drift"])
    poisoned_drift["sealed_test_mean_roc_auc"] = -1.0e300
    recomputed = bond_account(
        candidate_id=str(account["candidate_id"]),
        online_balance=float(account["online_gross_capital"]),
        deployed_credit=float(account["deployed_authority_credit"]),
        direct_authority_floor=direct_authority_floor,
        drift=poisoned_drift,
        delayed_delta=poisoned_delta,
        displacement=dict(account["selection_distribution_displacement"]),
        admission_source=str(account["admission_source"]),
    )
    return financial_signature(recomputed) == financial_signature(account)


def audit_result(result: Mapping[str, object]) -> dict[str, object]:
    checks: list[dict[str, object]] = []

    def check(name: str, passed: bool, detail: object = None) -> None:
        checks.append({"name": name, "passed": bool(passed), "detail": detail})

    grid = result["tranche_grid"]
    narrow = result["accounts"][result["narrow_candidate_id"]]
    broad = result["accounts"][result["broad_candidate_id"]]
    sequence_hashes = result["operation_sequence_sha256"]
    lower = float(grid["local_path_breakpoint_lower_subcritical_fraction"])
    upper = float(grid["local_path_breakpoint_upper_funded_fraction"])
    tolerance = float(grid["search_tolerance"])
    rows = {float(row["fraction"]): row for row in grid["rows"]}
    check("local_path_breakpoint_strictly_bracketed", lower < upper)
    check("local_path_breakpoint_within_tolerance", upper - lower <= tolerance, upper - lower)
    check("lower_endpoint_is_subcritical", str(rows[lower]["path_state"]) == "subcritical_transfer_path")
    check("upper_endpoint_is_fully_funded", str(rows[upper]["path_state"]) == "full_funded_path")
    check("activation_fraction_above_breakpoint", float(result["activation_fraction"]) > upper)
    check("grid_no_transfer_hash_matches_actual_run", str(grid["no_transfer_operation_sequence_sha256"]) == str(sequence_hashes["control"]), {"grid": grid["no_transfer_operation_sequence_sha256"], "actual": sequence_hashes["control"]})
    check("subcritical_transfer_path_is_distinct_from_no_transfer", str(grid["subcritical_transfer_operation_sequence_sha256"]) != str(grid["no_transfer_operation_sequence_sha256"]))
    check("grid_full_hash_matches_actual_run", str(grid["full_funded_operation_sequence_sha256"]) == str(sequence_hashes["full_funded"]), {"grid": grid["full_funded_operation_sequence_sha256"], "actual": sequence_hashes["full_funded"]})
    check("activation_path_identical_to_full_funded", bool(result["activation_path_identical_to_full_funded"]))
    check("activation_target_model_identical_to_full_funded", bool(result["activation_target_model_identical_to_full_funded"]))
    check("activation_preserves_all_protected_yields", all(float(narrow["delayed_result_delta_vs_control"][f"{target}_events"]) >= 0.0 for target in PROTECTED))
    check("activation_preserves_unique_result_type_coverage", all(float(value) >= 0.0 for value in narrow["unique_result_type_delta"].values()), narrow["unique_result_type_delta"])
    check("activation_discloses_nonprotected_event_losses", "nonprotected_event_loss_vector" in narrow, narrow.get("nonprotected_event_loss_vector"))
    check("activation_saves_verifier_events", float(narrow["delayed_result_delta_vs_control"]["event_count"]) < 0.0)
    check("activation_is_capital_adequate", bool(narrow["capital_adequate"]), narrow["bond_coverage_ratio"])
    check("activation_uses_less_than_one_third_safe_authority", float(result["activation_fraction"]) < 1.0 / 3.0)
    check("broad_stress_has_delayed_protected_debt", bool(broad["delayed_protected_debt"]["has_debt"]), broad["delayed_protected_debt"])
    check("broad_stress_is_revoked", str(broad["post_episode_status"]) == "revoked_clawback", broad["post_episode_status"])
    check("broad_model_drift_exceeds_narrow", float(broad["bond_sizing_model_drift"]) > float(narrow["bond_sizing_model_drift"]))
    check("broad_selection_displacement_exceeds_narrow", int(broad["selection_distribution_displacement"]["operation_cycle_symmetric_difference_count"]) > int(narrow["selection_distribution_displacement"]["operation_cycle_symmetric_difference_count"]))
    direct_floor = float(result["direct_authority_floor"])
    check("sealed_auc_poisoning_leaves_financial_status_invariant", auc_poison_invariance(narrow, direct_floor) and auc_poison_invariance(broad, direct_floor))
    check("all_run_audits_pass", all(bool(row["audit_passed"]) for row in result["run_results"].values()))
    return {
        "version": __version__,
        "check_count": len(checks),
        "passed_count": sum(bool(row["passed"]) for row in checks),
        "passed": all(bool(row["passed"]) for row in checks),
        "checks": checks,
    }


CAUSAL_RESULT_FILES = (
    "RESULT_CAUSAL_CURRICULUM_AUDIT.json",
    "RESULT_CAUSAL_CURRICULUM_EVALUATION.json",
    "RESULT_CAUSAL_CURRICULUM_MEMORY.json",
    "RESULT_CAUSAL_CURRICULUM_SELECTION.jsonl",
    "RESULT_CAUSAL_CURRICULUM_SUMMARY.json",
    "RESULT_CAUSAL_CURRICULUM_TARGET_MODEL.json",
    "RESULT_CAUSAL_CURRICULUM_UTILITY_MODEL.json",
    "RESULT_CAUSAL_EXACT_EVALUATION_LOG.jsonl",
)
EPISODE_PROVENANCE_FILE = "RESULT_CAUSAL_EPISODE_PROVENANCE.json"


def write_episode_provenance(
    source_dir: Path,
    output_dir: Path,
    transfer_policy: Mapping[str, object] | None,
) -> dict[str, object]:
    identity = episode_identity(source_dir, transfer_policy)
    output_hashes = {name: sha256_file(output_dir / name) for name in CAUSAL_RESULT_FILES}
    certificate = {
        "identity": identity,
        "identity_sha256": canonical_json_sha256(identity),
        "output_sha256": output_hashes,
    }
    write_json(output_dir / EPISODE_PROVENANCE_FILE, certificate)
    return certificate


def episode_complete(
    run_dir: Path,
    source_dir: Path,
    transfer_policy: Mapping[str, object] | None,
) -> bool:
    provenance_path = run_dir / EPISODE_PROVENANCE_FILE
    audit_path = run_dir / "RESULT_CAUSAL_CURRICULUM_AUDIT.json"
    if not provenance_path.is_file() or not audit_path.is_file():
        return False
    try:
        certificate = read_json(provenance_path)
        audit = read_json(audit_path)
        if not isinstance(certificate, Mapping) or not isinstance(audit, Mapping):
            return False
        expected_identity = episode_identity(source_dir, transfer_policy)
        if certificate.get("identity") != expected_identity:
            return False
        if certificate.get("identity_sha256") != canonical_json_sha256(expected_identity):
            return False
        output_hashes = certificate.get("output_sha256")
        if not isinstance(output_hashes, Mapping):
            return False
        for name in CAUSAL_RESULT_FILES:
            path = run_dir / name
            if not path.is_file() or output_hashes.get(name) != sha256_file(path):
                return False
        return bool(audit.get("passed"))
    except (OSError, ValueError, TypeError, KeyError):
        return False


def _run_causal_episode_in_process(
    source_dir: Path,
    output_dir: Path,
    *,
    transfer_policy: Mapping[str, object] | None,
) -> dict[str, object]:
    """Run one frozen v3.2.3 causal episode with provenance-bound inputs."""
    import causal_curriculum as cc

    require_causal_runtime()
    # Fail before touching a valid run when a required provenance input is absent.
    episode_identity(source_dir, transfer_policy)
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True)
    trace_path = source_dir / "RESULT_TERM_SEARCH_TRACES.jsonl"
    cc.preload_exact_event_cache(trace_path)
    memory_rule_ids = cc.load_memory_rule_ids(source_dir / "RESULT_IRREDUNDANT_DECISION_BASIS.json")
    transfer_rules = () if transfer_policy is None else tuple(transfer_policy["transfer_rules"])
    result = cc.build(
        output_dir,
        cycles=int(CAUSAL_RUN_PARAMETERS["cycles"]),
        bootstrap_count=int(CAUSAL_RUN_PARAMETERS["bootstrap_count"]),
        cycle_budget=int(CAUSAL_RUN_PARAMETERS["cycle_budget"]),
        global_predicates_path=source_dir / "RESULT_GLOBAL_PREDICATE_CERTIFICATE.json",
        objective_policy=str(CAUSAL_RUN_PARAMETERS["objective_policy"]),
        scout_limit=int(CAUSAL_RUN_PARAMETERS["scout_limit"]),
        use_utility=bool(CAUSAL_RUN_PARAMETERS["use_utility"]),
        use_memory=bool(CAUSAL_RUN_PARAMETERS["use_memory"]),
        memory_rule_ids=memory_rule_ids,
        transfer_rules=transfer_rules,
    )
    write_episode_provenance(source_dir, output_dir, transfer_policy)
    return result


def run_causal_episode(
    source_dir: Path,
    output_dir: Path,
    *,
    transfer_policy: Mapping[str, object] | None,
) -> dict[str, object]:
    """Run an episode in an isolated process to bound peak memory."""
    output_dir.parent.mkdir(parents=True, exist_ok=True)
    policy_path: Path | None = None
    command = [
        sys.executable,
        str(Path(__file__).resolve()),
        "episode",
        "--source-dir", str(source_dir.resolve()),
        "--output-dir", str(output_dir.resolve()),
    ]
    if transfer_policy is not None:
        policy_path = output_dir.parent / f".{output_dir.name}.transfer-policy.json"
        write_json(policy_path, transfer_policy)
        command.extend(["--transfer-policy", str(policy_path.resolve())])
    environment = dict(os.environ)
    environment["PYTHONHASHSEED"] = "0"
    log_path = output_dir.parent / f".{output_dir.name}.episode.log"
    try:
        with log_path.open("w", encoding="utf-8") as log:
            completed = subprocess.run(command, check=False, text=True, stdout=log, stderr=subprocess.STDOUT, env=environment)
    finally:
        if policy_path is not None:
            policy_path.unlink(missing_ok=True)
    if completed.returncode != 0:
        detail = log_path.read_text(encoding="utf-8") if log_path.exists() else ""
        raise RuntimeError(
            f"causal episode failed for {output_dir}: {detail.strip()}"
        )
    if not episode_complete(output_dir, source_dir, transfer_policy):
        raise RuntimeError(f"causal episode provenance validation failed for {output_dir}")
    return {
        "audit": read_json(output_dir / "RESULT_CAUSAL_CURRICULUM_AUDIT.json"),
        "summary": read_json(output_dir / "RESULT_CAUSAL_CURRICULUM_SUMMARY.json"),
    }


def tranche_row(
    fraction: float,
    policy: Mapping[str, object] | None,
    run_dir: Path,
    no_transfer_hash: str,
    subcritical_hash: str,
    full_hash: str,
) -> dict[str, object]:
    scalar = scalar_result(run_dir)
    digest = sequence_sha256(operation_sequence(run_dir))
    if digest == no_transfer_hash:
        state = "no_transfer_path"
    elif digest == subcritical_hash:
        state = "subcritical_transfer_path"
    elif digest == full_hash:
        state = "full_funded_path"
    else:
        state = "intermediate_path"
    return {
        "fraction": fraction,
        "allocated_credit": 0.0 if policy is None else allocated_credit(policy),
        "operation_sequence_sha256": digest,
        "path_state": state,
        "event_count": scalar["event_count"],
        "mean_roc_auc": scalar["mean_roc_auc"],
        "group_events": scalar["group_events"],
        "quasigroup_events": scalar["quasigroup_events"],
        "semilattice_events": scalar["semilattice_events"],
        "unique_useful_result_types": scalar["unique_useful_result_types"],
        "unique_verified_result_types": scalar["unique_verified_result_types"],
        "audit_passed": scalar["audit_passed"],
    }


CANONICAL_BREAKPOINT_LOWER_START = 0.25
CANONICAL_BREAKPOINT_UPPER_START = 0.30
CANONICAL_COARSE_FRACTIONS = (0.10, 0.20, 0.25, 0.30, 0.50)


def canonical_breakpoint_step(
    rows_by_fraction: Mapping[float, Mapping[str, object]],
    tolerance: float,
) -> tuple[float, float, float | None]:
    """Return the deterministic breakpoint bracket and next required midpoint."""
    lower = CANONICAL_BREAKPOINT_LOWER_START
    upper = CANONICAL_BREAKPOINT_UPPER_START
    if str(rows_by_fraction[lower]["path_state"]) != "subcritical_transfer_path":
        raise RuntimeError("canonical lower breakpoint seed is not subcritical")
    if str(rows_by_fraction[upper]["path_state"]) != "full_funded_path":
        raise RuntimeError("canonical upper breakpoint seed is not fully funded")
    while upper - lower > tolerance:
        midpoint = (lower + upper) / 2.0
        row = rows_by_fraction.get(midpoint)
        if row is None:
            return lower, upper, midpoint
        state = str(row["path_state"])
        if state == "subcritical_transfer_path":
            lower = midpoint
        elif state == "full_funded_path":
            upper = midpoint
        else:
            raise RuntimeError(f"non-binary path state at canonical midpoint {midpoint}: {state}")
    return lower, upper, None


def make_tranche_grid(
    source_dir: Path,
    rows_by_fraction: Mapping[float, Mapping[str, object]],
    *,
    no_transfer_hash: str,
    subcritical_hash: str,
    full_hash: str,
    tolerance: float,
) -> dict[str, object]:
    lower, upper, next_midpoint = canonical_breakpoint_step(rows_by_fraction, tolerance)
    if next_midpoint is not None:
        raise RuntimeError(f"canonical bisection incomplete; missing fraction {next_midpoint}")
    activation_row = rows_by_fraction[ACTIVATION_FRACTION]
    return {
        "version": __version__,
        "schema_version": SCHEMA_VERSION,
        "protocol": "canonical three-regime causal authority search; each row is a provenance-bound isolated curriculum episode",
        "claim_boundary": "This is an observed local path breakpoint for the frozen implementation and declared inputs, not a symbolic phase transition or universal threshold.",
        "search_status": "canonical deterministic bisection from the fixed [0.25, 0.30] seed bracket",
        "search_tolerance": tolerance,
        "canonical_initial_lower_fraction": CANONICAL_BREAKPOINT_LOWER_START,
        "canonical_initial_upper_fraction": CANONICAL_BREAKPOINT_UPPER_START,
        "local_path_breakpoint_lower_subcritical_fraction": lower,
        "local_path_breakpoint_upper_funded_fraction": upper,
        "local_path_breakpoint_bracket_width": upper - lower,
        "local_path_breakpoint_lower_allocated_credit": rows_by_fraction[lower]["allocated_credit"],
        "local_path_breakpoint_upper_allocated_credit": rows_by_fraction[upper]["allocated_credit"],
        "activation_fraction": ACTIVATION_FRACTION,
        "activation_fraction_above_upper_breakpoint": ACTIVATION_FRACTION > upper,
        "activation_operation_sequence_sha256": activation_row["operation_sequence_sha256"],
        "no_transfer_operation_sequence_sha256": no_transfer_hash,
        "subcritical_transfer_operation_sequence_sha256": subcritical_hash,
        "full_funded_operation_sequence_sha256": full_hash,
        "runtime": runtime_metadata(),
        "causal_input_sha256": causal_input_hashes(source_dir),
        "causal_run_parameters": dict(CAUSAL_RUN_PARAMETERS),
        "rows": [
            rows_by_fraction[f]
            for f in sorted({0.0, 0.10, 0.25, lower, upper, ACTIVATION_FRACTION, 0.50, 1.0})
        ],
    }


def build_tranche_grid(
    source_dir: Path,
    output_dir: Path,
    work_dir: Path,
    *,
    tolerance: float = SEARCH_TOLERANCE,
) -> tuple[dict[str, object], dict[str, Path]]:
    """Execute the canonical authority search with fresh provenance-bound runs."""
    output_dir.mkdir(parents=True, exist_ok=True)
    tranche_root = work_dir / "tranche_runs"
    tranche_root.mkdir(parents=True, exist_ok=True)
    control_dir = tranche_root / "control"
    full_dir = tranche_root / "full_funded"
    funded_policy = read_json(source_dir / "POLICY_ONLINE_THEOREM_CREDIT_FUNDED.json")
    if not isinstance(funded_policy, Mapping):
        raise TypeError("invalid funded policy")
    run_causal_episode(source_dir, control_dir, transfer_policy=None)
    run_causal_episode(source_dir, full_dir, transfer_policy=funded_policy)
    no_transfer_hash = sequence_sha256(operation_sequence(control_dir))
    full_hash = sequence_sha256(operation_sequence(full_dir))
    if no_transfer_hash == full_hash:
        raise RuntimeError("full funded policy does not depart from control")

    rows_by_fraction: dict[float, dict[str, object]] = {
        0.0: tranche_row(0.0, None, control_dir, no_transfer_hash, "pending", full_hash),
        1.0: tranche_row(1.0, funded_policy, full_dir, no_transfer_hash, "pending", full_hash),
    }
    run_dirs: dict[float, Path] = {0.0: control_dir, 1.0: full_dir}

    def materialize(fraction: float) -> Path:
        run_dir = _fraction_dir(work_dir, fraction)
        policy = create_activation_policy(source_dir, fraction)
        run_causal_episode(source_dir, run_dir, transfer_policy=policy)
        run_dirs[fraction] = run_dir
        return run_dir

    low_dir = materialize(0.10)
    subcritical_hash = sequence_sha256(operation_sequence(low_dir))
    if subcritical_hash in {no_transfer_hash, full_hash}:
        raise RuntimeError("expected a distinct subcritical transfer path at fraction 0.10")
    rows_by_fraction[0.0] = tranche_row(0.0, None, control_dir, no_transfer_hash, subcritical_hash, full_hash)
    rows_by_fraction[1.0] = tranche_row(1.0, funded_policy, full_dir, no_transfer_hash, subcritical_hash, full_hash)
    rows_by_fraction[0.10] = tranche_row(0.10, create_activation_policy(source_dir, 0.10), low_dir, no_transfer_hash, subcritical_hash, full_hash)

    def evaluate(fraction: float) -> dict[str, object]:
        fraction = float(fraction)
        if fraction in rows_by_fraction:
            return rows_by_fraction[fraction]
        run_dir = materialize(fraction)
        policy = create_activation_policy(source_dir, fraction)
        row = tranche_row(fraction, policy, run_dir, no_transfer_hash, subcritical_hash, full_hash)
        rows_by_fraction[fraction] = row
        return row

    for fraction in CANONICAL_COARSE_FRACTIONS:
        evaluate(fraction)
    while True:
        _, _, midpoint = canonical_breakpoint_step(rows_by_fraction, tolerance)
        if midpoint is None:
            break
        evaluate(midpoint)

    grid = make_tranche_grid(
        source_dir, rows_by_fraction,
        no_transfer_hash=no_transfer_hash,
        subcritical_hash=subcritical_hash,
        full_hash=full_hash,
        tolerance=tolerance,
    )
    write_json(output_dir / "RESULT_MODEL_DRIFT_TRANCHE_GRID.json", grid)
    return grid, {
        "control": control_dir,
        "full_funded": full_dir,
        "activation": run_dirs[ACTIVATION_FRACTION],
    }


def reproduce_release(source_dir: Path, output_dir: Path, work_dir: Path) -> dict[str, object]:
    """Rebuild all v3.2.3-specific causal evidence and bond reports end to end."""
    output_dir.mkdir(parents=True, exist_ok=True)
    grid, run_dirs = build_tranche_grid(source_dir, output_dir, work_dir)
    broad_policy = create_broad_stress_policy(source_dir)
    broad_dir = work_dir / "broad_forced_stress"
    run_causal_episode(source_dir, broad_dir, transfer_policy=broad_policy)
    for name in (*CAUSAL_RESULT_FILES, EPISODE_PROVENANCE_FILE):
        shutil.copy2(run_dirs["activation"] / name, output_dir / name)
    result = build(
        source_dir,
        run_dirs["control"],
        run_dirs["activation"],
        broad_dir,
        output_dir,
        full_dir=run_dirs["full_funded"],
        tranche_grid=grid,
    )
    return result


def _fraction_dir(work_dir: Path, fraction: float) -> Path:
    label = format(float(fraction), ".17g").replace(".", "p").replace("-", "m")
    return work_dir / "tranche_runs" / f"fraction_{label}"


def _chain_exec(source_dir: Path, output_dir: Path, work_dir: Path, tolerance: float) -> None:
    command = [
        sys.executable,
        str(Path(__file__).resolve()),
        "reproduce-chain",
        "--source-dir", str(source_dir.resolve()),
        "--output-dir", str(output_dir.resolve()),
        "--work-dir", str(work_dir.resolve()),
        "--tolerance", repr(float(tolerance)),
    ]
    environment = dict(os.environ)
    environment["PYTHONHASHSEED"] = "0"
    os.execve(sys.executable, command, environment)


def reproduction_state_identity(source_dir: Path, tolerance: float) -> dict[str, object]:
    identity = {
        "version": __version__,
        "schema_version": SCHEMA_VERSION,
        "tolerance": float(tolerance),
        "activation_fraction": ACTIVATION_FRACTION,
        "canonical_initial_bracket": [
            CANONICAL_BREAKPOINT_LOWER_START,
            CANONICAL_BREAKPOINT_UPPER_START,
        ],
        "runtime_contract": runtime_metadata(),
        "causal_input_sha256": causal_input_hashes(source_dir),
        "causal_run_parameters": dict(CAUSAL_RUN_PARAMETERS),
    }
    identity["identity_sha256"] = canonical_json_sha256(identity)
    return identity


def planned_reproduction_episode_count(tolerance: float) -> int:
    """Return the deterministic number of heavy episodes in the release chain."""
    if tolerance <= 0.0:
        raise ValueError("tolerance must be positive")
    width = CANONICAL_BREAKPOINT_UPPER_START - CANONICAL_BREAKPOINT_LOWER_START
    bisection_count = max(0, math.ceil(math.log2(width / tolerance)))
    return 2 + len(CANONICAL_COARSE_FRACTIONS) + bisection_count + 1


def reproduce_release_chain(
    source_dir: Path,
    output_dir: Path,
    work_dir: Path,
    *,
    tolerance: float = SEARCH_TOLERANCE,
) -> dict[str, object] | None:
    """Resume a provenance-bound one-episode-per-process reproduction."""
    source_dir = source_dir.resolve()
    output_dir = output_dir.resolve()
    work_dir = work_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    expected_state = reproduction_state_identity(source_dir, tolerance)
    state_path = work_dir / "REPRODUCE_V323_STATE.json"
    state: dict[str, object] | None = None
    if state_path.exists():
        loaded_state = read_json(state_path)
        if not isinstance(loaded_state, Mapping) or loaded_state.get("identity") != expected_state:
            print("[v3.2.3] stale reproduction state invalidated", flush=True)
            shutil.rmtree(work_dir)
        else:
            state = dict(loaded_state)
    work_dir.mkdir(parents=True, exist_ok=True)
    (work_dir / "tranche_runs").mkdir(parents=True, exist_ok=True)
    planned_count = planned_reproduction_episode_count(tolerance)
    if state is None:
        state = {
            "identity": expected_state,
            "completed": False,
            "planned_episode_count": planned_count,
            "completed_episode_labels": [],
        }
        write_json(state_path, state)

    funded_policy = read_json(source_dir / "POLICY_ONLINE_THEOREM_CREDIT_FUNDED.json")
    if not isinstance(funded_policy, Mapping):
        raise TypeError("invalid funded policy")
    control_dir = work_dir / "tranche_runs" / "control"
    full_dir = work_dir / "tranche_runs" / "full_funded"
    broad_dir = work_dir / "broad_forced_stress"

    def ensure_episode(run_dir: Path, policy: Mapping[str, object] | None) -> None:
        label = str(run_dir.relative_to(work_dir))
        completed_labels = list(state.get("completed_episode_labels", []))
        if episode_complete(run_dir, source_dir, policy):
            if label not in completed_labels:
                completed_labels.append(label)
                state["completed_episode_labels"] = completed_labels
                state["completed_episode_count"] = len(completed_labels)
                write_json(state_path, state)
            return
        if label in completed_labels:
            completed_labels.remove(label)
            state["completed_episode_labels"] = completed_labels
            state["completed_episode_count"] = len(completed_labels)
            write_json(state_path, state)
        ordinal = len(completed_labels) + 1
        print(f"[v3.2.3] episode {ordinal}/{planned_count} started: {label}", flush=True)
        _run_causal_episode_in_process(source_dir, run_dir, transfer_policy=policy)
        completed_labels.append(label)
        state["completed_episode_labels"] = completed_labels
        state["completed_episode_count"] = len(completed_labels)
        state["last_completed_episode"] = label
        write_json(state_path, state)
        print(f"[v3.2.3] episode {ordinal}/{planned_count} certified: {label}", flush=True)
        _chain_exec(source_dir, output_dir, work_dir, tolerance)

    # Exactly one heavy episode is executed per process image.
    ensure_episode(control_dir, None)
    ensure_episode(full_dir, funded_policy)
    for fraction in CANONICAL_COARSE_FRACTIONS:
        ensure_episode(
            _fraction_dir(work_dir, fraction),
            create_activation_policy(source_dir, fraction),
        )

    no_transfer_hash = sequence_sha256(operation_sequence(control_dir))
    full_hash = sequence_sha256(operation_sequence(full_dir))
    low_dir = _fraction_dir(work_dir, 0.10)
    subcritical_hash = sequence_sha256(operation_sequence(low_dir))
    if len({no_transfer_hash, subcritical_hash, full_hash}) != 3:
        raise RuntimeError("the expected no-transfer, subcritical, and fully funded regimes are not distinct")

    rows_by_fraction: dict[float, dict[str, object]] = {
        0.0: tranche_row(0.0, None, control_dir, no_transfer_hash, subcritical_hash, full_hash),
        1.0: tranche_row(1.0, funded_policy, full_dir, no_transfer_hash, subcritical_hash, full_hash),
    }
    for fraction in CANONICAL_COARSE_FRACTIONS:
        rows_by_fraction[fraction] = tranche_row(
            fraction,
            create_activation_policy(source_dir, fraction),
            _fraction_dir(work_dir, fraction),
            no_transfer_hash,
            subcritical_hash,
            full_hash,
        )

    while True:
        _, _, midpoint = canonical_breakpoint_step(rows_by_fraction, tolerance)
        if midpoint is None:
            break
        midpoint_policy = create_activation_policy(source_dir, midpoint)
        midpoint_dir = _fraction_dir(work_dir, midpoint)
        ensure_episode(midpoint_dir, midpoint_policy)
        rows_by_fraction[midpoint] = tranche_row(
            midpoint, midpoint_policy, midpoint_dir,
            no_transfer_hash, subcritical_hash, full_hash,
        )

    broad_policy = create_broad_stress_policy(source_dir)
    ensure_episode(broad_dir, broad_policy)
    activation_dir = _fraction_dir(work_dir, ACTIVATION_FRACTION)
    grid = make_tranche_grid(
        source_dir, rows_by_fraction,
        no_transfer_hash=no_transfer_hash,
        subcritical_hash=subcritical_hash,
        full_hash=full_hash,
        tolerance=tolerance,
    )
    write_json(output_dir / "RESULT_MODEL_DRIFT_TRANCHE_GRID.json", grid)
    for name in (*CAUSAL_RESULT_FILES, EPISODE_PROVENANCE_FILE):
        shutil.copy2(activation_dir / name, output_dir / name)
    result = build(
        source_dir, control_dir, activation_dir, broad_dir, output_dir,
        full_dir=full_dir, tranche_grid=grid,
    )
    state.update({
        "completed": True,
        "completed_episode_count": len(state.get("completed_episode_labels", [])),
        "planned_episode_count": planned_count,
        "audit_passed": bool(result["audit"]["passed"]),
        "local_path_breakpoint": [
            grid["local_path_breakpoint_lower_subcritical_fraction"],
            grid["local_path_breakpoint_upper_funded_fraction"],
        ],
    })
    write_json(state_path, state)
    print(
        f"[v3.2.3] reproduction complete: {state['completed_episode_count']}/{planned_count} episodes certified",
        flush=True,
    )
    return result


def build(
    source_dir: Path,
    control_dir: Path,
    activation_dir: Path,
    broad_dir: Path,
    output_dir: Path,
    *,
    full_dir: Path | None = None,
    tranche_grid: Mapping[str, object] | None = None,
) -> dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)
    grid = dict(tranche_grid) if tranche_grid is not None else read_json(source_dir / "RESULT_MODEL_DRIFT_TRANCHE_GRID.json")
    online_summary = read_json(source_dir / "RESULT_ONLINE_THEOREM_CREDIT_SUMMARY.json")
    online_ledger = read_json(source_dir / "RESULT_ONLINE_THEOREM_CREDIT_LEDGER.json")
    auction = read_json(source_dir / "POLICY_THEOREM_CREDIT_MARKET_AUCTION.json")
    if not all(isinstance(value, Mapping) for value in (grid, online_summary, online_ledger, auction)):
        raise TypeError("invalid source documents")
    activation_policy = create_activation_policy(source_dir)
    broad_policy = create_broad_stress_policy(source_dir)
    write_json(output_dir / "POLICY_MODEL_DRIFT_BOND_ACTIVATION.json", activation_policy)
    write_json(output_dir / "POLICY_MODEL_DRIFT_BOND_BROAD_STRESS.json", broad_policy)

    control_result = scalar_result(control_dir)
    activation_result = scalar_result(activation_dir)
    broad_result = scalar_result(broad_dir)
    full_dir = source_dir if full_dir is None else full_dir
    full_result = scalar_result(full_dir)
    control_sequence = operation_sequence(control_dir)
    activation_sequence = operation_sequence(activation_dir)
    broad_sequence = operation_sequence(broad_dir)
    full_sequence = operation_sequence(full_dir)
    activation_drift = target_model_drift(
        control_dir / "RESULT_CAUSAL_CURRICULUM_TARGET_MODEL.json",
        activation_dir / "RESULT_CAUSAL_CURRICULUM_TARGET_MODEL.json",
    )
    broad_drift = target_model_drift(
        control_dir / "RESULT_CAUSAL_CURRICULUM_TARGET_MODEL.json",
        broad_dir / "RESULT_CAUSAL_CURRICULUM_TARGET_MODEL.json",
    )
    activation_delta = result_delta(activation_result, control_result)
    broad_delta = result_delta(broad_result, control_result)
    activation_displacement = cycle_displacement(control_sequence, activation_sequence)
    broad_displacement = cycle_displacement(control_sequence, broad_sequence)

    candidate_rows = list(auction["transfer_rules"])
    narrow_row = next(row for row in candidate_rows if "short_binary_closure_size_ge_12" in row["premises"])
    broad_row = next(row for row in candidate_rows if "has_short_two_state_meet_bridge" in row["premises"])
    narrow_id = str(narrow_row["candidate_id"])
    broad_id = str(broad_row["candidate_id"])
    direct_floor = float(auction["market"]["protected_direct_bonus_floor"])
    accounts = {
        narrow_id: bond_account(
            candidate_id=narrow_id,
            online_balance=float(online_ledger[narrow_id]["balance"]),
            deployed_credit=allocated_credit(activation_policy),
            direct_authority_floor=direct_floor,
            drift=activation_drift,
            delayed_delta=activation_delta,
            displacement=activation_displacement,
            admission_source="online shadow ledger vested capital",
        ),
        broad_id: bond_account(
            candidate_id=broad_id,
            online_balance=float(online_ledger[broad_id]["balance"]),
            deployed_credit=allocated_credit(broad_policy),
            direct_authority_floor=direct_floor,
            drift=broad_drift,
            delayed_delta=broad_delta,
            displacement=broad_displacement,
            admission_source="forced stress deployment; not funded by online ledger",
        ),
    }
    result: dict[str, object] = {
        "version": __version__,
        "schema_version": SCHEMA_VERSION,
        "protocol": "release-declared above-breakpoint authority tranche plus model-drift reserve and delayed protected-yield clawback",
        "claim_boundary": "The broad candidate is a retrospective forced-deployment stress test. The local path breakpoint is implementation-specific. Sealed-test AUC is reported but never enters admission, bond sizing, or clawback status.",
        "protected_objectives": list(PROTECTED),
        "activation_fraction": ACTIVATION_FRACTION,
        "safe_pool_cap": float(auction["market"]["pool_cap"]),
        "activation_credit": allocated_credit(activation_policy),
        "retained_safe_pool_credit": float(auction["market"]["pool_cap"]) - allocated_credit(activation_policy),
        "authority_saved_fraction_vs_full_safe_cap": 1.0 - ACTIVATION_FRACTION,
        "direct_authority_floor": direct_floor,
        "bond_formula": "proposed policy schedule: required bond = deployed authority + direct_authority_floor * min(1, protected max parameter-relative-L2 drift including prior); delayed clawback adds one direct-authority-floor unit per lost protected event",
        "tranche_grid": grid,
        "narrow_candidate_id": narrow_id,
        "broad_candidate_id": broad_id,
        "activation_path_identical_to_full_funded": activation_sequence == full_sequence,
        "activation_target_model_identical_to_full_funded": (activation_dir / "RESULT_CAUSAL_CURRICULUM_TARGET_MODEL.json").read_bytes() == (full_dir / "RESULT_CAUSAL_CURRICULUM_TARGET_MODEL.json").read_bytes(),
        "run_results": {
            "control": control_result,
            "activation_30_percent": activation_result,
            "full_funded": full_result,
            "broad_forced_stress": broad_result,
        },
        "operation_sequence_sha256": {
            "control": sequence_sha256(control_sequence),
            "activation_30_percent": sequence_sha256(activation_sequence),
            "full_funded": sequence_sha256(full_sequence),
            "broad_forced_stress": sequence_sha256(broad_sequence),
        },
        "runtime": runtime_metadata(),
        "causal_input_sha256": causal_input_hashes(source_dir),
        "accounts": accounts,
    }
    result["audit"] = audit_result(result)
    summary = {
        "version": __version__,
        "audit_passed": bool(result["audit"]["passed"]),
        "local_path_breakpoint_lower_subcritical_fraction": grid["local_path_breakpoint_lower_subcritical_fraction"],
        "local_path_breakpoint_upper_funded_fraction": grid["local_path_breakpoint_upper_funded_fraction"],
        "activation_fraction": ACTIVATION_FRACTION,
        "activation_credit": result["activation_credit"],
        "authority_saved_fraction_vs_full_safe_cap": result["authority_saved_fraction_vs_full_safe_cap"],
        "activation_path_identical_to_full_funded": result["activation_path_identical_to_full_funded"],
        "activation_target_model_identical_to_full_funded": result["activation_target_model_identical_to_full_funded"],
        "narrow_post_episode_status": accounts[narrow_id]["post_episode_status"],
        "narrow_bond_coverage_ratio": accounts[narrow_id]["bond_coverage_ratio"],
        "narrow_protected_max_parameter_relative_l2_model_drift": activation_drift["protected_max_parameter_relative_l2_difference"],
        "narrow_legacy_weight_only_max_relative_l2_model_drift": activation_drift["legacy_weight_only_metrics"]["protected_max_relative_l2_difference"],
        "narrow_event_saving": -activation_delta["event_count"],
        "narrow_nonprotected_event_loss_vector": accounts[narrow_id]["nonprotected_event_loss_vector"],
        "narrow_unique_result_type_delta": accounts[narrow_id]["unique_result_type_delta"],
        "broad_post_episode_status": accounts[broad_id]["post_episode_status"],
        "broad_lost_quasigroup_events": accounts[broad_id]["delayed_protected_debt"]["counts"]["quasigroup"],
        "broad_clawback_liability": accounts[broad_id]["clawback_liability"],
        "broad_protected_max_parameter_relative_l2_model_drift": broad_drift["protected_max_parameter_relative_l2_difference"],
        "broad_legacy_weight_only_max_relative_l2_model_drift": broad_drift["legacy_weight_only_metrics"]["protected_max_relative_l2_difference"],
        "sealed_test_not_used_for_financial_status": True,
    }
    write_json(output_dir / "RESULT_MODEL_DRIFT_BOND_LEDGER.json", accounts)
    write_json(output_dir / "RESULT_MODEL_DRIFT_BOND_AUDIT.json", result["audit"])
    write_json(output_dir / "RESULT_MODEL_DRIFT_BOND_SUMMARY.json", summary)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    policies = sub.add_parser("policies")
    policies.add_argument("--source-dir", type=Path, default=Path("."))
    policies.add_argument("--output-dir", type=Path, default=Path("."))
    build_parser = sub.add_parser("build")
    build_parser.add_argument("--source-dir", type=Path, default=Path("."))
    build_parser.add_argument("--control-dir", type=Path, required=True)
    build_parser.add_argument("--activation-dir", type=Path, required=True)
    build_parser.add_argument("--broad-dir", type=Path, required=True)
    build_parser.add_argument("--full-dir", type=Path)
    build_parser.add_argument("--output-dir", type=Path, default=Path("."))
    grid_parser = sub.add_parser("tranche-grid")
    grid_parser.add_argument("--source-dir", type=Path, default=Path("."))
    grid_parser.add_argument("--output-dir", type=Path, default=Path("."))
    grid_parser.add_argument("--work-dir", type=Path, default=Path("tranche_grid_runs"))
    grid_parser.add_argument("--tolerance", type=float, default=SEARCH_TOLERANCE)
    reproduce_parser = sub.add_parser("reproduce")
    reproduce_parser.add_argument("--source-dir", type=Path, default=Path("."))
    reproduce_parser.add_argument("--output-dir", type=Path, default=Path("reproduced_v323"))
    reproduce_parser.add_argument("--work-dir", type=Path, default=Path("reproduced_v323_work"))
    reproduce_parser.add_argument("--tolerance", type=float, default=SEARCH_TOLERANCE)
    chain_parser = sub.add_parser("reproduce-chain", help=argparse.SUPPRESS)
    chain_parser.add_argument("--source-dir", type=Path, required=True)
    chain_parser.add_argument("--output-dir", type=Path, required=True)
    chain_parser.add_argument("--work-dir", type=Path, required=True)
    chain_parser.add_argument("--tolerance", type=float, default=SEARCH_TOLERANCE)
    episode_parser = sub.add_parser("episode", help=argparse.SUPPRESS)
    episode_parser.add_argument("--source-dir", type=Path, required=True)
    episode_parser.add_argument("--output-dir", type=Path, required=True)
    episode_parser.add_argument("--transfer-policy", type=Path)
    args = parser.parse_args()
    if args.command == "policies":
        args.output_dir.mkdir(parents=True, exist_ok=True)
        write_json(args.output_dir / "POLICY_MODEL_DRIFT_BOND_ACTIVATION.json", create_activation_policy(args.source_dir))
        write_json(args.output_dir / "POLICY_MODEL_DRIFT_BOND_BROAD_STRESS.json", create_broad_stress_policy(args.source_dir))
        print(json.dumps({"output_dir": str(args.output_dir), "activation_fraction": ACTIVATION_FRACTION}, indent=2))
        return 0
    if args.command == "episode":
        policy = None if args.transfer_policy is None else read_json(args.transfer_policy)
        if policy is not None and not isinstance(policy, Mapping):
            raise TypeError("invalid transfer policy")
        result = _run_causal_episode_in_process(args.source_dir, args.output_dir, transfer_policy=policy)
        passed = bool(result["audit"]["passed"])
        print(json.dumps({"output_dir": str(args.output_dir), "passed": passed}, indent=2))
        return 0 if passed else 1
    if args.command == "reproduce-chain":
        result = reproduce_release_chain(
            args.source_dir,
            args.output_dir,
            args.work_dir,
            tolerance=args.tolerance,
        )
        if result is None:
            return 0
        passed = bool(result["audit"]["passed"])
        print(json.dumps({"output_dir": str(args.output_dir), "passed": passed}, indent=2))
        return 0 if passed else 1
    if args.command == "tranche-grid":
        grid, _ = build_tranche_grid(args.source_dir, args.output_dir, args.work_dir, tolerance=args.tolerance)
        print(json.dumps({
            "output_dir": str(args.output_dir),
            "no_transfer_hash": grid["no_transfer_operation_sequence_sha256"],
            "subcritical_transfer_hash": grid["subcritical_transfer_operation_sequence_sha256"],
            "full_funded_hash": grid["full_funded_operation_sequence_sha256"],
            "lower": grid["local_path_breakpoint_lower_subcritical_fraction"],
            "upper": grid["local_path_breakpoint_upper_funded_fraction"],
        }, indent=2))
        return 0
    if args.command == "reproduce":
        _chain_exec(args.source_dir, args.output_dir, args.work_dir, args.tolerance)
        return 0
    result = build(
        args.source_dir,
        args.control_dir,
        args.activation_dir,
        args.broad_dir,
        args.output_dir,
        full_dir=args.full_dir,
    )
    passed = bool(result["audit"]["passed"])
    print(json.dumps({"output_dir": str(args.output_dir), "passed": passed, "activation_fraction": ACTIVATION_FRACTION}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
