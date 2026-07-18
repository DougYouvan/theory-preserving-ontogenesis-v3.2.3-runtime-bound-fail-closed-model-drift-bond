# Counterfactual Theorem Memory

## 1. Why theorem truth and theorem utility must be separated

An exact implication belongs in the theorem archive because it is true in the declared finite universe. That does not imply that the theorem should control search. A policy theorem must also satisfy two additional conditions:

1. its conclusion must concern an active objective;
2. its premises must be observable before the candidate is exactly evaluated and must match at least one unseen operation.

A true rule that fails either condition has zero acquisition-policy effect in the current curriculum.

## 2. Frozen-state intervention

For each acquisition cycle, the analysis reconstructs the exact state available immediately before selection:

- selected training operations;
- learned target guide retrained from those operations;
- active objectives;
- validation-promoted theorem memory available by that cycle;
- verifier-blind proposal scores for every unseen training operation.

The scheduler is then rerun under three interventions:

- full actionable memory;
- no theorem memory;
- full memory minus one rule.

Only theorem bonuses change. Learned target scores, uncertainty, diversity logic, budget, tie breaking, and the candidate pool remain fixed.

## 3. Local causal quantities

For a theorem r at cycle c, the ledger records:

- candidate operations matching r;
- operations admitted by r;
- operations displaced by r;
- change in objective-positive events;
- change in objective-positive operations;
- change in unique verified result types;
- change in unique useful result types.

These are exact one-step policy counterfactuals. They describe the immediate acquisition consequence of removing r from a frozen state. They do not assert the total effect of retraining an alternative history after every changed choice.

## 4. Decision-basis compression

All rules with identically zero policy contribution are removed analytically. The remaining rules are subjected to deterministic backward deletion. A rule is deleted when all five original acquisition batches remain unchanged without it. Deletion repeats until no remaining rule can be removed individually.

The result is an irredundant decision basis for the declared trajectory. It is not asserted to be a mathematical minimum over every subset.

## 5. Exact result

The source theorem archive contains 692 validation-promoted rules. Only two are actionable in the persistent rare-core curriculum, and both are necessary:

1. `has_short_quasigroup ⇒ search_has_quasigroup`;
2. `has_short_full_semilattice ⇒ search_has_semilattice`.

The two-rule rerun is identical to the full-memory run in acquisition trace, final selected operations, learned target model, and sealed-test evaluation.

## 6. Interpretation

The central distinction is:

```text
truth memory ≠ policy memory ≠ decision basis
```

The theorem archive preserves mathematical knowledge. Policy memory routes only knowledge relevant to current goals. The decision basis preserves only the rules that demonstrably change decisions. This layered memory is a more credible substrate for verifier-grounded self-training than an undifferentiated accumulation of hundreds of exact implications.
