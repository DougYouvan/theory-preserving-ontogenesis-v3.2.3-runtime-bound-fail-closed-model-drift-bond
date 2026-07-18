# Model-Drift Bonds and Delayed-Credit Clawbacks

## 1. Purpose

The online ledger determines whether a transfer hypothesis earns gross policy capital. Gross capital does not automatically become acquisition authority. A small theorem-conditioned score change can alter acquisition timing, the subsequent training distribution, and the final learned model even when protected event counts are preserved.

The v3.2.3 protocol separates:

    earned capital
    deployed authority
    retained bond capital
    observed parameter drift
    delayed protected-yield debt
    disclosed nonprotected event loss.

These are computational policy accounts. They are not financial instruments and do not alter theorem truth.

## 2. Three acquisition regimes

Provenance-bound causal episodes reveal three distinct paths:

    no transfer          -> 5d91e65b...716e88
    subcritical transfer -> d8f468b4...acc884
    fully funded         -> 700858ff...7e1ed

The canonical search starts from the fixed interval `[0.25, 0.30]` and bisects only that interval. Unrelated previously evaluated fractions cannot change the search history or endpoints.

The observed local path breakpoint is:

    0.2875389099121094  subcritical transfer path
    0.2875396728515625  fully funded path.

The bracket width is 7.629394531138978e-7. This is an implementation-specific numerical certificate, not a symbolic phase transition.

## 3. Adopted authority tranche

The narrow candidate earned 0.23 online capital. The certified safe transfer cap is:

    beta_safe = 0.062383246250395076.

The release-declared authority fraction is:

    tau = 0.30,

so:

    beta_activation = tau beta_safe
                    = 0.018714973875118522.

This tranche reproduces the fully funded operation sequence and final target model exactly. The remaining 70% of the safe cap stays undeployed.

## 4. Acquisition displacement

Relative to no transfer, the 30% policy has an operation-cycle symmetric difference of 14.

Cycles 1 and 2 exchange the timing of six operations:

    cycle 1 admits 13503, 14208, 14694
            instead of 13251, 13467, 14904;

    cycle 2 admits 13251, 13467, 14904
            instead of 13503, 14208, 14694.

The final selected set differs by one replacement in cycle 5:

    admit 13704,
    displace 480.

Final-set displacement and acquisition-trajectory displacement are reported separately.

## 5. Target-model drift

For every target, the serialized smoothed log-odds prior and token weights are reconstructed from public model fields. The primary coordinate includes both the prior/intercept and token-weight vector:

    D_t = ||theta_t(candidate) - theta_t(control)||_2
          / max(||theta_t(control)||_2, epsilon).

For protected targets:

    narrow maximum D_t = 0.05716855993183479,
    broad maximum D_t  = 0.11164500523249965.

Legacy weight-only values are retained for comparison:

    narrow = 0.057179615926720724,
    broad  = 0.11165939573510572.

The metric is representation-dependent and retrospective. Selection displacement and exact yield changes provide complementary functional coordinates.

## 6. Proposed bond schedule

Let d_min be the weakest protected direct-theorem authority:

    d_min = 0.1 ln(2) = 0.06931471805599453.

Let D be the maximum protected parameter-relative drift and beta the deployed authority. The release proposes:

    B = beta + d_min min(1, D).

This is a chosen risk-accounting rule, not a theorem forced by the experiment.

For the narrow candidate:

    deployed authority = 0.018714973875118522,
    drift surcharge    = 0.003962622613342354,
    bond requirement   = 0.022677596488460877,
    online capital     = 0.23,
    coverage ratio     = 10.142168290058065.

The candidate preserves all protected yields, saves 23 verifier events, and matures as `matured_bonded`.

## 7. Secondary loss vector

Protected maturity does not imply that every event multiplicity is preserved. Relative to no transfer, the narrow episode loses:

    meet bridge                         4
    new derived isomorphism type       25
    new property signature             13
    novel function                     25
    two-state retraction                2
    useful structure                   25.

Unique useful result types and unique verified result types both have delta zero. The release therefore interprets these changes as compressed repeated evidence rather than lost unique coverage. They are disclosed but do not trigger protected clawback.

## 8. Delayed debt and forced clawback

For each protected target, delayed debt is the loss in exact event yield relative to no transfer. Each lost protected event adds one d_min unit of debt notional.

The broad gate is not funded by the online protocol. It is forcibly deployed only to test whether delayed settlement rejects a locally plausible but causally harmful policy.

Its account is:

    deployed authority = 0.014033361919581802,
    drift surcharge    = 0.007738642060050747,
    debt notional      = 0.13862943611198905,
    clawback liability = 0.1604014400916216.

It loses two quasigroup events and is assigned `revoked_clawback`.

## 9. AUC exclusion certificate

The financial account receives no sealed-test metric as an input. The audit additionally poisons every AUC-shaped field with extreme values and recomputes both accounts. Admission status, bond sizing, maturity, and clawback remain identical. This mutation test replaces the former substring-only audit.

## 10. Provenance and stale-cache rejection

Each episode certificate binds the exact trace, source modules, policies, run parameters, effective transfer policy, every causal output hash, and the complete deterministic runtime contract. The adopted 30% certificate is packaged at the release root rather than left only in a work directory.

The runtime contract includes Python implementation and version tuple, compiler, operating system and release, machine architecture, byte order, floating-point representation and rounding fields, and `PYTHONHASHSEED`.

The following conditions force rejection or rerun:

- missing exact-event trace;
- changed trace or source data;
- changed computational code;
- changed effective transfer policy;
- changed run parameters;
- changed interpreter, platform, byte order, floating-point contract, or hash seed for cache reuse;
- altered or incomplete result files;
- failed causal audit.

## 11. Exact reproduction and portable verification

The release provides two distinct fail-closed checks.

The same-runtime exact comparator requires all 15 v3.2.3 artifacts to be byte-identical. It is intentionally sensitive to runtime metadata, serialization, provenance identity, and every output byte.

The portable verifier is for independent execution on another supported runtime. It validates both runtime objects but excludes only `runtime` and `runtime_contract` from source-to-candidate equality. It then requires complete structural agreement for policies, versions, schemas, protocols, claim boundaries, source hashes, run parameters, operation-sequence hashes, row ordering, fractions, credits, path states, audit states, counts, protected yields, unique coverage, and all other retained fields.

Every candidate provenance output digest is recomputed from the candidate artifacts. Finite floating-point values permit relative and absolute tolerance `1e-12`; discrete values and hashes remain exact. Runtime divergence is returned as an explicit report field and is not silently accepted.

## 12. Claim boundary

The local breakpoint applies only to the frozen three-state curriculum and its declared split, scheduler, bootstrap, budget, policy rules, model class, exact trace, code, and implementation. The bond is retrospective unless a future release supplies an ex-ante drift bound. No claim is made that the same breakpoint or schedule transfers unchanged to larger carriers or other mathematical domains.
