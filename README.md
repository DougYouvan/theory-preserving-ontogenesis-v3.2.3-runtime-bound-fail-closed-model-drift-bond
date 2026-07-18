# Theory-Preserving Ontogenesis v3.2.3

## Runtime-Bound, Fail-Closed Model-Drift Bonds

v3.2.3 preserves the v3.2.2 numerical result and repairs three release-boundary defects found during independent audit:

1. exact reproduction and cross-runtime verification were not distinguished operationally;
2. the adopted 30% causal episode provenance certificate was generated in the work directory but omitted from the release root;
3. the archive, citation, and repository names were not canonicalized.

The scientific conclusion is unchanged. The causal curriculum payloads remain frozen numerical evidence. Bond policies, breakpoint metadata, release provenance, comparator behavior, package metadata, and documentation are v3.2.3 schema 5.

The canonical repository and archive stem is:

    theory-preserving-ontogenesis-v3.2.3-runtime-bound-fail-closed-model-drift-bond

## Policy hierarchy

    certified theorem archive
    -> direct policy memory
    -> empirical transfer hypotheses
    -> online shadow credit
    -> bounded authority tranche
    -> retained model-drift bond
    -> delayed exact settlement.

## Three acquisition regimes

The retained evidence contains three distinct acquisition paths:

| Regime | Operation-sequence SHA-256 |
|---|---|
| No transfer | `5d91e65b119e66262965817c1e6ebeb44adb394b07c6335ccb8dc6006c716e88` |
| Subcritical transfer | `d8f468b46f9e796c8093495fdbbf414e2b63df26dce24f77964b0265e8acc884` |
| Fully activated transfer | `700858ff4c1b938e72cb3ea6f9db3b0cf85642f2cf21a8ff64c6631bc2e7e1ed` |

The canonical bisection starts from the fixed 25% subcritical and 30% funded endpoints. It gives:

    lower subcritical fraction = 0.2875389099121094
    upper funded fraction      = 0.2875396728515625
    bracket width              = 7.629394531138978e-7

This is a local path breakpoint for the declared implementation and inputs. It is not a symbolic phase transition or universal threshold.

## Release-declared 30% authority tranche

The narrow candidate earned 0.23 online capital. The complete safe transfer cap is 0.062383246250395076. This release deploys 30%:

    beta_activation = 0.018714973875118522.

The 30% episode reproduces the funded acquisition path and final target model while retaining 70% of the safe cap. It yields:

- mean sealed-test ROC AUC 0.8748900898167299;
- 10 group events;
- 72 quasigroup events;
- 231 semilattice events;
- 1,786 useful result types;
- 2,251 verified result types;
- 26,667 verifier events, 23 fewer than no transfer.

Protected yields and unique useful/verified result-type coverage are preserved. The verifier-event reduction is 23 of 26,690 events, approximately 0.0862%. The principal contribution is governance, evidence accounting, and reproducibility rather than a large search-performance gain.

## Packaged episode provenance

`RESULT_CAUSAL_EPISODE_PROVENANCE.json` now ships beside the eight adopted causal outputs. Its identity binds:

- the exhaustive 124,276-record exact-event trace;
- every causal input and computational source hash;
- the effective transfer policy;
- the exact causal run parameters;
- every generated causal output hash;
- Python implementation and full version tuple;
- compiler, operating system, release, and machine architecture;
- byte order and floating-point representation;
- `PYTHONHASHSEED=0`.

The manifest protects both the certificate and the certified outputs. A cached episode is reused only when identity, runtime contract, output hashes, and audit all match.

## Two verification contracts

The importable Python library supports Python 3.10 or newer and remains platform-independent at the wheel level. The frozen evidence has a stricter contract.

### 1. Same-runtime exact reproduction

Use this when reproducing under the recorded interpreter and platform contract. Every retained v3.2.3 artifact must be byte-identical, including the packaged provenance certificate:

```bash
python reproduce.py --stage v323-compare-exact --output-dir reproduced_v323
```

A runtime change, source change, serialization change, or single-byte artifact change fails.

### 2. Cross-runtime independent verification

Use this on another supported Python/OS/architecture combination. Runtime metadata is validated and reported separately rather than treated as scientific disagreement:

```bash
python reproduce.py --stage v323-verify-portable --output-dir reproduced_v323
```

Portable verification remains fail-closed. It requires:

- complete schemas and no unexplained extra or missing fields;
- identical versions, protocols, claim boundaries, source/input hashes, policies, run parameters, path states, path hashes, fractions, credits, counts, protected yields, and unique coverage;
- passing causal and bond audits;
- internally valid provenance identity and output hashes;
- relative and absolute numerical agreement within `1e-12` for finite floating-point values.

Only the explicit `runtime` and `runtime_contract` objects may differ. The report returns `runtime_diverged: true` when they do. Scientific corruption still fails.

## Reproduction with visible progress

Run from the complete flat source archive:

```bash
python model_drift_bond.py reproduce \
  --source-dir . \
  --output-dir reproduced_v323 \
  --work-dir reproduced_v323_work
```

The resumable chain writes `REPRODUCE_V323_STATE.json`, records all 24 planned heavy episodes, and flushes start/certification messages immediately.

The stage wrapper is equivalent:

```bash
python reproduce.py --stage v323 --output-dir reproduced_v323
```

Then choose one of the two verification contracts above.

## Tests

Run:

```bash
python -m unittest discover -v
```

The release contains 173 passing tests. The suite includes adversarial corruption tests for version, schema, protocol, claim boundary, tolerance, runtime, row fractions, credits, counts, AUC, audit status, path state, path hash, unique coverage, provenance identity, and certified output hashes. It also proves that a runtime-only mutation fails exact comparison but passes portable verification with explicit divergence reporting.

## Evidence migration boundary

v3.2.3 is a release-verification and packaging patch, not a new breakpoint search. The eight retained breakpoint rows and causal outputs remain numerically unchanged. The metadata envelope advances to schema 5. The adopted 30% episode was freshly certified under v3.2.3 so the release root contains a provenance object whose source hashes match this release.

## Installation boundary

The wheel is an importable research library. Data-dependent console entry points remain absent because complete policies, traces, frozen results, and release certificates belong to the source archive rather than the installed wheel.

## Licenses

- Python code: MIT, in `LICENSE-CODE-MIT.txt`.
- Documentation, policies, and result artifacts: CC BY 4.0, in `LICENSE-CONTENT-CC-BY-4.0.txt`.

## Claim boundary

Exact finite verification remains authoritative for acquired candidate results and certified implications. Source gates remain empirical policy hypotheses when used for indirect transfer. The breakpoint depends on the declared carrier, grammar, split, scheduler, bootstrap, budget, policy rules, code, exact trace, and runtime. Sealed-test AUC is retrospective and does not enter admission, bond sizing, maturity, or clawback.

See `MODEL_DRIFT_BOND.md`, `DEVELOPMENT_FINDINGS_V323.md`, `ONLINE_THEOREM_CREDIT.md`, and `CAUSAL_CURRICULUM.md`.
