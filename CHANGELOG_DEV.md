# Development Changelog

## v2.8.0-dev

- Added exact four-portfolio evaluation of the two-rule actionable theorem basis.
- Added Pareto dominance analysis across predictive quality, rare-structure yield, novelty, diversity, and verifier cost.
- Added exact two-rule Shapley values and theorem interaction terms for every reported metric.
- Demonstrated that the no-memory policy is dominated by the quasigroup-only policy.
- Added explicit lexicographic mathematical goal profiles and goal-conditioned basis selection.
- Added machine-readable basis export compatible with `causal_curriculum.py --memory-basis`.
- Preserved the theorem archive independently of policy-memory choice.
- Added five theorem-valuation tests.

## v2.7.0-dev

- Added exact frozen-state counterfactual intervention on theorem-memory rules.
- Separated theorem archive, actionable policy memory, and decision basis.
- Derived a two-rule validation-only irredundant decision basis from 692 promoted rules.
- Verified an end-to-end basis rerun with identical selections, final target model, and sealed-test metrics.
- Added vector-valued local theorem effects, including target-yield and novelty tradeoffs.
- Added `--memory-basis` to the causal curriculum command.
- Restored the frozen fixtures required for a self-contained complete test run.
- Expanded the independently passing suite to 130 tests.

## v2.6.0-dev

- Replaced labeled-pool replay with causal exact acquisition from verifier-blind proposals.
- Demonstrated that theorem memory improves the best target-guide curriculum.
- Retained the negative findings that scalar utility and forced objective mutation degrade performance.

## 2.9.0-dev

- Added sparse screening of globally certified indirect theorem gates.
- Added prior-episode transfer-policy support to the causal curriculum.
- Added a protected-objective dominance cap for transfer bonuses.
- Identified the exact protected-loss boundary `0.1 ln 2`.
- Added transfer-strength sensitivity and exact capped/control comparison.
- Added 5 new tests; complete suite now passes 140 tests.

## 3.0.0-dev

- Added two-candidate sparse transfer admission with exact validation-support deduplication.
- Added finite proportional theorem-credit pooling under a protected direct-theorem cap.
- Added operation-level market allocation records to causal acquisition traces.
- Added four exact causal transfer portfolios and two-player Shapley attribution.
- Demonstrated that a bounded market can still fund a harmful validation correlation.
- Added protected-yield solvency settlement and automatic revocation of the broad transfer gate.
- Added isolated subprocess portfolio execution to avoid retaining multiple large exact ledgers in one process.
- Added five theorem-credit market tests.

## 3.1.0-dev

- Added an online shadow theorem-credit ledger.
- Added cycle-local standalone, added-last, and Shapley attribution without contaminating live training.
- Added decaying candidate balances, probation, dormancy, immediate protected-yield default, and next-episode vesting.
- Derived the vesting threshold from the weakest protected direct-theorem bonus, `0.1 ln(2)`.
- Separated secondary discovery dividends from authority capital.
- Demonstrated that frozen shadows can miss delayed retraining liabilities.
- Funded the same narrow candidate selected by prior exhaustive settlement.
- Reproduced all primary exhaustive-settlement metrics exactly in an independent funded episode.
- Reduced counterfactual-only exact work to three operations and 97 candidate events.
- Added four online-ledger unit tests; complete suite now passes 149 tests.

## 3.2.0

- Corrected the tranche model from two paths to three regimes: no transfer, subcritical transfer, and fully activated transfer.
- Bound the no-transfer run hash, subcritical path hash, and fully funded hash explicitly in the grid and audit.
- Revalidated the numerical transition endpoints 0.28753814697265623 and 0.2875392913818359 under the corrected code.
- Preserved the 29 percent authority policy, which reproduces the fully funded path and target model while saving 23 verifier events.
- Corrected trajectory displacement to 14 operation-cycle memberships for the narrow policy and 22 for the broad stress policy.
- Added prior-inclusive parameter-relative L2 drift while retaining the former weight-only metric as a compatibility diagnostic.
- Recast the bond equation as a proposed retrospective policy schedule rather than a derived theorem.
- Added strict stale-provenance failure checks, input hashes, runtime metadata, and normalized certificate provenance.
- Added exact-event trace preloading and one-process-image-per-episode reproduction to avoid repeated invariant algebra and memory accumulation.
- Added a complete one-command v3.2 reproduction and comparison path.
- Expanded the model-drift-bond tests from five to nine and the complete suite from 154 to 158 tests.

## 3.2.1

- Replaced history-dependent breakpoint reporting with a canonical bisection from the fixed `[0.25, 0.30]` seed interval.
- Renamed the numerical claim from a phase transition to an implementation-specific local path breakpoint.
- Increased the release-declared authority tranche from 29% to 30%, retaining 70% of the safe cap.
- Added per-episode provenance certificates binding the exact trace, behavioral inputs, source modules, effective policy, run parameters, and generated output hashes.
- Made a missing exact-event trace fatal and rejected stale, altered, incomplete, or mismatched cached episodes.
- Replaced the AUC substring audit with mutation-based financial-status invariance tests.
- Replaced the verifier-blind `assert` with an explicit runtime exception that remains active under `python -O`.
- Added disclosure of nonprotected event-multiplicity losses and unique result-type deltas.
- Added semantic reproduction comparison for numerical breakpoint certificates while retaining byte comparison for 12 stable artifacts.
- Removed data-dependent installed console scripts; the wheel is now explicitly an importable library and reproduction is a source-release operation.
- Clarified split licensing: MIT code and CC BY 4.0 documentation, policies, and results.
- Expanded the complete passing suite from 158 to 163 tests.

## 3.2.2

- Bound episode-cache and reproduction-state identity to the full deterministic runtime contract.
- Added Python version tuple, compiler, OS release, architecture, byte order, floating-point metadata, and hash seed to provenance.
- Replaced permissive subset comparison with fail-closed validation and complete grid equality.
- Required equality of version, schema, protocol, claim boundary, tolerance, runtime, inputs, run parameters, and all retained row values.
- Restricted numerical comparison tolerance to mean ROC AUC at `1e-12`; all other fields are exact.
- Added adversarial tests for fabricated top-level metadata, runtime, row values, audit states, and path hashes.
- Added visible per-episode progress and an explicit 24-episode completion registry in `REPRODUCE_V322_STATE.json`.
- Preserved the v3.2.1 numerical row payload while upgrading the verifier and provenance envelope to schema 4.
- Expanded the complete passing suite from 163 to 170 tests.

## 3.2.3

- Split release verification into same-runtime byte-exact comparison and cross-runtime independent verification.
- Added `v323-compare-exact` and `v323-verify-portable` stages.
- Made portable verification validate runtime schemas while reporting runtime divergence separately.
- Retained fail-closed equality for all discrete scientific, provenance, and governance fields.
- Added candidate-side recomputation of every provenance-bound causal output hash.
- Packaged the adopted 30% episode provenance certificate at the release root.
- Removed the regenerable unit-test transcript to retain the 100-file GitHub upload limit.
- Canonicalized ZIP, citation, and repository naming.
- Advanced the release provenance envelope to schema 5.
- Added three adversarial tests for runtime-only divergence, scientific corruption, and invalid provenance.
