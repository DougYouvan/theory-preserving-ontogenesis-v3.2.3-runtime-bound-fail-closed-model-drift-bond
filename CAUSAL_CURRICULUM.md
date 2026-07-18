# Causal Verifier-Grounded Curriculum

## Protocol

For every unselected training orbit, the learner may inspect only:

- the base operation table and exact orbit profile;
- height-one parent term functions;
- candidate term syntax;
- verifier-blind features computed from the base operation and parent functions.

The proposal record contains no candidate result, result code, canonical result type, label, or exact utility.

A cycle performs:

1. train the target guide on the exact ledger accumulated so far;
2. mine implications from acquired operations;
3. validate provisional implications on the fixed validation split;
4. add newly validated implications to theorem memory;
5. score unseen orbit scouts with the target guide and theorem-memory bonuses;
6. acquire a new orbit batch;
7. invoke the exact finite verifier only for those acquired orbits;
8. append verified events to the ledger and repeat.

The sealed test split is evaluated only after the last acquisition cycle. Complete-atlas rule certification is a final exact pass and cannot influence training.

## Current interpretation

The system is now genuinely causal with respect to training-orbit labels. It remains bounded in four declared ways:

- carrier size is three;
- source terms have height at most one;
- candidate terms have height two;
- objectives and conjecture grammar are human-declared.

It is therefore a verifier-grounded finite mathematical learner, not yet an unbounded autonomous mathematician.

## Memory architecture after v2.7

Counterfactual intervention now separates the complete theorem archive from actionable policy memory and an irredundant decision basis. The current rare-core curriculum requires only two policy rules while preserving all 692 validation-promoted implications in the mathematical archive. See `COUNTERFACTUAL_MEMORY.md`.

The next research problem is vector-valued theorem valuation: retain distinct effects on target yield, novelty, diversity, and verifier cost rather than forcing theorem usefulness into one scalar.
