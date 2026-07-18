"""Exact Pareto and Shapley valuation of actionable theorem-memory portfolios.

This module treats theorem memory as a portfolio-selection problem.  Given the
four exact causal curriculum runs induced by two actionable rules—no rules,
each singleton, and the pair—it computes:

* a reproducible theorem-value ledger;
* exact two-player Shapley contributions for every reported metric;
* rule interaction terms;
* exact Pareto dominance among theorem portfolios;
* lexicographic basis recommendations for declared mathematical goals.

All values are empirical causal effects within the declared finite curriculum.
They are not claims of context-free mathematical importance.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Iterable, Mapping, Sequence

__version__ = "2.8.0-dev"
SCHEMA_VERSION = 1

PORTFOLIO_RULES = {
    "none": (),
    "quasigroup_only": ("curr_79b83016a101cad8e666",),
    "semilattice_only": ("curr_ba459ff8f6dc061deb43",),
    "both": (
        "curr_79b83016a101cad8e666",
        "curr_ba459ff8f6dc061deb43",
    ),
}
RULE_METADATA = {
    "curr_79b83016a101cad8e666": {
        "name": "short-quasigroup implication",
        "premises": ["has_short_quasigroup"],
        "target_atom": "search_has_quasigroup",
        "intended_target": "quasigroup",
    },
    "curr_ba459ff8f6dc061deb43": {
        "name": "short-full-semilattice implication",
        "premises": ["has_short_full_semilattice"],
        "target_atom": "search_has_semilattice",
        "intended_target": "semilattice",
    },
}
TARGETS = (
    "group",
    "quasigroup",
    "semilattice",
    "meet_bridge",
    "two_state_retraction",
    "novel_function",
    "new_derived_isomorphism_type",
    "new_property_signature",
    "useful_structure",
)
RARE_TARGETS = ("group", "quasigroup", "semilattice")

# Metrics used for exact portfolio dominance.  All are converted to a
# higher-is-better orientation by extract_oriented_metrics().
PARETO_METRICS = (
    "mean_roc_auc",
    "group_events",
    "quasigroup_events",
    "semilattice_events",
    "unique_useful_result_types",
    "unique_verified_result_types",
    "negative_verifier_event_cost",
)

GOAL_PROFILES = {
    "balanced_rare_structure": (
        ("max", "minimum_rare_yield_ratio"),
        ("max", "mean_roc_auc"),
        ("max", "unique_useful_result_types"),
    ),
    "quasigroup_discovery": (
        ("max", "quasigroup_events"),
        ("max", "group_events"),
        ("max", "unique_useful_result_types"),
        ("max", "mean_roc_auc"),
    ),
    "semilattice_discovery": (
        ("max", "semilattice_events"),
        ("max", "mean_roc_auc"),
        ("max", "unique_useful_result_types"),
    ),
    "open_ended_novelty": (
        ("max", "unique_useful_result_types"),
        ("max", "unique_verified_result_types"),
        ("max", "mean_roc_auc"),
    ),
    "broad_result_diversity": (
        ("max", "unique_verified_result_types"),
        ("max", "unique_useful_result_types"),
        ("max", "mean_roc_auc"),
    ),
    "verifier_economy": (
        ("min", "verifier_event_cost"),
        ("max", "mean_roc_auc"),
    ),
    "meet_bridge_transfer": (
        ("max", "meet_bridge_events"),
        ("max", "mean_roc_auc"),
    ),
    "two_state_transfer": (
        ("max", "two_state_retraction_events"),
        ("max", "mean_roc_auc"),
    ),
}


def read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_portfolio_run(directory: Path) -> dict[str, object]:
    summary_path = directory / "RESULT_CAUSAL_CURRICULUM_SUMMARY.json"
    audit_path = directory / "RESULT_CAUSAL_CURRICULUM_AUDIT.json"
    evaluation_path = directory / "RESULT_CAUSAL_CURRICULUM_EVALUATION.json"
    selection_path = directory / "RESULT_CAUSAL_CURRICULUM_SELECTION.jsonl"
    summary = read_json(summary_path)
    audit = read_json(audit_path)
    evaluation = read_json(evaluation_path)
    if not isinstance(summary, dict) or not isinstance(audit, dict) or not isinstance(evaluation, dict):
        raise TypeError(f"invalid causal run in {directory}")
    if not bool(audit.get("passed")):
        raise ValueError(f"causal audit failed in {directory}")
    return {
        "directory": str(directory),
        "summary": summary,
        "audit": audit,
        "evaluation": evaluation,
        "source_sha256": {
            summary_path.name: sha256_file(summary_path),
            audit_path.name: sha256_file(audit_path),
            evaluation_path.name: sha256_file(evaluation_path),
            selection_path.name: sha256_file(selection_path),
        },
    }


def extract_metrics(summary: Mapping[str, object]) -> dict[str, float]:
    discoveries = summary["final_discoveries"]
    events = discoveries["target_positive_events"]
    operations = discoveries["target_positive_operations"]
    metrics: dict[str, float] = {
        "mean_roc_auc": float(summary["active_test_mean_roc_auc"]),
        "matched_baseline_mean_roc_auc": float(summary["matched_baseline_test_mean_roc_auc"]),
        "unique_useful_result_types": float(discoveries["unique_useful_result_types"]),
        "unique_verified_result_types": float(discoveries["unique_verified_result_types"]),
        "verifier_event_cost": float(discoveries["event_count"]),
        "selected_operation_cost": float(discoveries["operation_count"]),
        "positive_memory_selections": float(summary["selections_with_positive_memory_bonus"]),
    }
    for target in TARGETS:
        metrics[f"{target}_events"] = float(events[target])
        metrics[f"{target}_operations"] = float(operations[target])
    return metrics


def extract_oriented_metrics(metrics: Mapping[str, float]) -> dict[str, float]:
    oriented = dict(metrics)
    oriented["negative_verifier_event_cost"] = -float(metrics["verifier_event_cost"])
    oriented["negative_selected_operation_cost"] = -float(metrics["selected_operation_cost"])
    return oriented


def dominates(
    left: Mapping[str, float],
    right: Mapping[str, float],
    metric_names: Sequence[str] = PARETO_METRICS,
) -> bool:
    """Return True when left is at least as good everywhere and better somewhere."""
    weak = all(float(left[name]) >= float(right[name]) for name in metric_names)
    strict = any(float(left[name]) > float(right[name]) for name in metric_names)
    return weak and strict


def pareto_front(portfolios: Mapping[str, Mapping[str, float]]) -> tuple[str, ...]:
    front = []
    for name, metrics in portfolios.items():
        if not any(
            other != name and dominates(other_metrics, metrics)
            for other, other_metrics in portfolios.items()
        ):
            front.append(name)
    return tuple(sorted(front))


def shapley_two_rule(
    values: Mapping[str, float],
) -> dict[str, float]:
    """Exact Shapley values and interaction for a two-rule portfolio game."""
    v0 = float(values["none"])
    vq = float(values["quasigroup_only"])
    vs = float(values["semilattice_only"])
    vb = float(values["both"])
    q = 0.5 * ((vq - v0) + (vb - vs))
    s = 0.5 * ((vs - v0) + (vb - vq))
    interaction = vb - vq - vs + v0
    return {
        "baseline": v0,
        "grand_portfolio": vb,
        "grand_delta": vb - v0,
        "quasigroup_rule_shapley": q,
        "semilattice_rule_shapley": s,
        "pair_interaction": interaction,
        "efficiency_residual": (q + s) - (vb - v0),
    }


def rank_for_goal(
    portfolio_metrics: Mapping[str, Mapping[str, float]],
    priorities: Sequence[tuple[str, str]],
) -> tuple[str, ...]:
    def key(item: tuple[str, Mapping[str, float]]) -> tuple[float, ...]:
        _, metrics = item
        values = []
        for direction, metric in priorities:
            value = float(metrics[metric])
            values.append(value if direction == "max" else -value)
        return tuple(values)

    return tuple(name for name, _ in sorted(portfolio_metrics.items(), key=key, reverse=True))


def build_analysis(runs: Mapping[str, Mapping[str, object]]) -> dict[str, object]:
    expected = set(PORTFOLIO_RULES)
    if set(runs) != expected:
        raise ValueError(f"expected portfolios {sorted(expected)}, got {sorted(runs)}")

    portfolio_metrics = {
        name: extract_metrics(run["summary"])
        for name, run in runs.items()
    }
    baseline = portfolio_metrics["none"]
    for metrics in portfolio_metrics.values():
        metrics["minimum_rare_yield_ratio"] = min(
            metrics[f"{target}_events"] / max(1.0, baseline[f"{target}_events"])
            for target in RARE_TARGETS
        )
        metrics["rare_event_total"] = sum(metrics[f"{target}_events"] for target in RARE_TARGETS)
        metrics["rare_operation_total"] = sum(metrics[f"{target}_operations"] for target in RARE_TARGETS)

    oriented = {name: extract_oriented_metrics(metrics) for name, metrics in portfolio_metrics.items()}
    exact_front = pareto_front(oriented)
    domination = {
        name: sorted(
            other for other, other_metrics in oriented.items()
            if other != name and dominates(other_metrics, metrics)
        )
        for name, metrics in oriented.items()
    }

    metric_names = tuple(sorted(portfolio_metrics["none"]))
    shapley = {
        metric: shapley_two_rule({name: metrics[metric] for name, metrics in portfolio_metrics.items()})
        for metric in metric_names
    }

    rule_ledgers = []
    for rule_id, metadata in RULE_METADATA.items():
        prefix = "quasigroup_rule_shapley" if metadata["intended_target"] == "quasigroup" else "semilattice_rule_shapley"
        intended = str(metadata["intended_target"])
        active_collateral = [target for target in RARE_TARGETS if target != intended]
        out_of_objective = [target for target in TARGETS if target not in RARE_TARGETS]
        rule_ledgers.append({
            "rule_id": rule_id,
            **metadata,
            "target_yield_shapley_events": shapley[f"{intended}_events"][prefix],
            "active_objective_transfer_shapley_events": {
                target: shapley[f"{target}_events"][prefix] for target in active_collateral
            },
            "out_of_objective_transfer_shapley_events": {
                target: shapley[f"{target}_events"][prefix] for target in out_of_objective
            },
            "model_value_shapley_mean_roc_auc": shapley["mean_roc_auc"][prefix],
            "novelty_value_shapley_unique_useful_types": shapley["unique_useful_result_types"][prefix],
            "diversity_value_shapley_unique_verified_types": shapley["unique_verified_result_types"][prefix],
            "verifier_cost_shapley_events": shapley["verifier_event_cost"][prefix],
            "positive_memory_selection_shapley": shapley["positive_memory_selections"][prefix],
        })

    goal_recommendations = {}
    for goal, priorities in GOAL_PROFILES.items():
        ranking = rank_for_goal(portfolio_metrics, priorities)
        goal_recommendations[goal] = {
            "priorities": [list(item) for item in priorities],
            "recommended_portfolio": ranking[0],
            "recommended_rule_ids": list(PORTFOLIO_RULES[ranking[0]]),
            "complete_ranking": list(ranking),
        }

    result = {
        "summary": {
            "version": __version__,
            "schema_version": SCHEMA_VERSION,
            "protocol": "exact four-portfolio causal theorem-memory valuation",
            "portfolio_count": len(runs),
            "actionable_rule_count": len(RULE_METADATA),
            "exact_pareto_front": list(exact_front),
            "dominated_portfolios": [name for name, dominators in domination.items() if dominators],
            "goal_profile_count": len(GOAL_PROFILES),
            "claim_boundary": (
                "Values are causal effects within the fixed five-cycle, 768-orbit, "
                "three-state curriculum and do not define context-free theorem importance."
            ),
        },
        "portfolio_runs": {
            name: {
                "rule_ids": list(PORTFOLIO_RULES[name]),
                "metrics": portfolio_metrics[name],
                "oriented_pareto_metrics": {key: oriented[name][key] for key in PARETO_METRICS},
                "dominated_by": domination[name],
                "audit_passed": bool(run["audit"]["passed"]),
                "source_summary": run["summary"],
                "source_audit": run["audit"],
                "source_sha256": run["source_sha256"],
            }
            for name, run in runs.items()
        },
        "rule_value_ledger": rule_ledgers,
        "metric_shapley_values": shapley,
        "pair_interactions": {
            metric: values["pair_interaction"] for metric, values in shapley.items()
        },
        "goal_recommendations": goal_recommendations,
    }
    result["audit"] = audit_analysis(result)
    return result


def audit_analysis(result: Mapping[str, object]) -> dict[str, object]:
    checks: list[dict[str, object]] = []

    def check(name: str, passed: bool, detail: object = None) -> None:
        checks.append({"name": name, "passed": bool(passed), "detail": detail})

    runs = result["portfolio_runs"]
    shapley = result["metric_shapley_values"]
    recommendations = result["goal_recommendations"]
    check("four_exact_portfolios", set(runs) == set(PORTFOLIO_RULES), sorted(runs))
    check("all_source_audits_pass", all(bool(row["audit_passed"]) for row in runs.values()))
    check(
        "shapley_efficiency",
        all(abs(float(row["efficiency_residual"])) < 1e-12 for row in shapley.values()),
        max(abs(float(row["efficiency_residual"])) for row in shapley.values()),
    )
    check(
        "no_memory_dominated",
        bool(runs["none"]["dominated_by"]),
        runs["none"]["dominated_by"],
    )
    check(
        "quasigroup_rule_preserves_novelty",
        runs["quasigroup_only"]["metrics"]["unique_useful_result_types"]
        == runs["none"]["metrics"]["unique_useful_result_types"],
    )
    check(
        "semilattice_rule_specializes",
        runs["semilattice_only"]["metrics"]["semilattice_events"]
        > runs["none"]["metrics"]["semilattice_events"],
    )
    check(
        "joint_portfolio_best_auc",
        runs["both"]["metrics"]["mean_roc_auc"]
        == max(row["metrics"]["mean_roc_auc"] for row in runs.values()),
    )
    check(
        "goal_recommendations_valid",
        all(row["recommended_portfolio"] in runs for row in recommendations.values()),
    )
    check(
        "goal_dependent_basis",
        len({row["recommended_portfolio"] for row in recommendations.values()}) >= 3,
        sorted({row["recommended_portfolio"] for row in recommendations.values()}),
    )
    check(
        "cost_accounting_nonconstant",
        len({row["metrics"]["verifier_event_cost"] for row in runs.values()}) > 1,
    )
    return {
        "version": __version__,
        "check_count": len(checks),
        "passed_count": sum(bool(row["passed"]) for row in checks),
        "passed": all(bool(row["passed"]) for row in checks),
        "checks": checks,
    }


def write_outputs(output_dir: Path, result: Mapping[str, object]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    write_json(output_dir / "RESULT_PARETO_THEOREM_SUMMARY.json", result["summary"])
    write_json(output_dir / "RESULT_THEOREM_PORTFOLIO_RUNS.json", result["portfolio_runs"])
    write_json(output_dir / "RESULT_THEOREM_VALUE_LEDGER.json", result["rule_value_ledger"])
    write_json(output_dir / "RESULT_THEOREM_SHAPLEY_VALUES.json", result["metric_shapley_values"])
    write_json(output_dir / "RESULT_THEOREM_INTERACTIONS.json", result["pair_interactions"])
    write_json(output_dir / "RESULT_THEOREM_GOAL_RECOMMENDATIONS.json", result["goal_recommendations"])
    write_json(output_dir / "RESULT_PARETO_THEOREM_AUDIT.json", result["audit"])


def analyze_directories(
    none_dir: Path,
    quasigroup_dir: Path,
    semilattice_dir: Path,
    both_dir: Path,
) -> dict[str, object]:
    directories = {
        "none": none_dir,
        "quasigroup_only": quasigroup_dir,
        "semilattice_only": semilattice_dir,
        "both": both_dir,
    }
    runs = {name: load_portfolio_run(directory) for name, directory in directories.items()}
    return build_analysis(runs)


def write_goal_basis(recommendations_path: Path, goal: str, output_path: Path) -> dict[str, object]:
    recommendations = read_json(recommendations_path)
    if not isinstance(recommendations, dict):
        raise TypeError("goal recommendations must be a JSON object")
    if goal not in recommendations:
        raise KeyError(f"unknown goal {goal!r}; choose from {sorted(recommendations)}")
    row = recommendations[goal]
    payload = {
        "version": __version__,
        "goal": goal,
        "portfolio": row["recommended_portfolio"],
        "rule_ids": list(row["recommended_rule_ids"]),
        "priorities": row["priorities"],
        "source_recommendations": str(recommendations_path),
    }
    write_json(output_path, payload)
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    analyze_parser = sub.add_parser("analyze", help="analyze four exact theorem portfolios")
    analyze_parser.add_argument("--none-dir", type=Path, required=True)
    analyze_parser.add_argument("--quasigroup-dir", type=Path, required=True)
    analyze_parser.add_argument("--semilattice-dir", type=Path, required=True)
    analyze_parser.add_argument("--both-dir", type=Path, required=True)
    analyze_parser.add_argument("--output-dir", type=Path, default=Path("."))

    select_parser = sub.add_parser("select", help="write a causal-curriculum memory basis for a declared goal")
    select_parser.add_argument("--recommendations", type=Path, default=Path("RESULT_THEOREM_GOAL_RECOMMENDATIONS.json"))
    select_parser.add_argument("--goal", choices=tuple(sorted(GOAL_PROFILES)), required=True)
    select_parser.add_argument("--output", type=Path, required=True)

    args = parser.parse_args()
    if args.command == "select":
        payload = write_goal_basis(args.recommendations, args.goal, args.output)
        print(json.dumps(payload, indent=2))
        return 0

    result = analyze_directories(
        args.none_dir,
        args.quasigroup_dir,
        args.semilattice_dir,
        args.both_dir,
    )
    write_outputs(args.output_dir, result)
    print(json.dumps({
        "output_dir": str(args.output_dir),
        "passed": result["audit"]["passed"],
        "pareto_front": result["summary"]["exact_pareto_front"],
    }, indent=2))
    return 0 if result["audit"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
