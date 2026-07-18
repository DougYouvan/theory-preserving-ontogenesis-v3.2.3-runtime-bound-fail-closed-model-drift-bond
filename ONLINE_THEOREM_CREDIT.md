# Online Shadow Theorem-Credit Ledger

## 1. Purpose

The v3.0 theorem-credit market determined transfer solvency by running four complete causal portfolios. That protocol was exact but scales exponentially with the number of candidate hypotheses. The online ledger replaces complete portfolio episodes with cycle-local shadow interventions.

## 2. Noncontamination rule

Provisional transfer hypotheses do not control the live training episode. At cycle k:

1. the live learner trains from exactly acquired operations;
2. direct theorem memory and learned guides are frozen;
3. the no-transfer acquisition set is selected;
4. each candidate-only and joint-market acquisition set is selected from the same frozen state;
5. only changed operations are sent to the exact verifier;
6. shadow outcomes update the credit ledger;
7. the no-transfer set alone enters training.

Counterfactual labels therefore cannot influence the episode in which they are measured.

## 3. Online attribution

For two candidates A and B, each cycle computes four acquisition sets:

    none, A, B, A+B.

The ledger records standalone effects, added-last effects, and the exact two-player Shapley average. Effects include protected yields, secondary yields, unique result types, and verifier events.

No sealed-test metric enters the ledger.

## 4. Capital accounting

Let G(r) be positive protected-objective yield attributed to candidate r and let E(r) be verifier-event savings. Authority capital earned in one cycle is

    earned(r) = G(r) + 0.01 E(r).

Balances decay between active contributions:

    balance_(k+1) = 0.85 balance_k + earned_k.

Secondary diversity or transfer discoveries are recorded as dividends, but they do not capitalize policy authority. This prevents a hypothesis aimed at semilattice search from purchasing control merely by increasing meet-bridge counts or unrelated novelty.

Any negative standalone or added-last group, quasigroup, or semilattice effect causes immediate default.

## 5. Protected capital adequacy

A candidate vests only when its balance reaches the authority of the weakest protected direct theorem:

    d_min = min direct theorem bonus
          = 0.1 ln(2)
          = 0.06931471805599453.

This gives an endogenous threshold rather than a free hyperparameter. A candidate below d_min remains on probation and receives no next-episode policy authority.

## 6. Exact result

Candidate A earns 0.23 capital from 23 verifier-event savings and vests. Candidate B earns no protected capital and remains on probation.

The funded set is therefore exactly {A}, matching the prior exhaustive v3.0 settlement.

## 7. Counterfactual cost

Although 643 operations were evaluated in the shadow ledger, 640 were the live acquisitions already chosen for the episode. Only three operations were evaluated solely because a counterfactual portfolio differed from the live choice. Those three operations contained 97 candidate events.

## 8. Limitation discovered

The broad candidate's delayed quasigroup liability is not visible in cycle-local frozen-state attribution. The liability appears only after the candidate changes training data and later learned models.

The online ledger therefore establishes safe admission, not complete dynamic causal diagnosis. Its safety comes from shadow probation and capital adequacy, not from claiming that local shadows predict every downstream retraining effect.

## 9. Next target

The next layer should attach a model-drift bond to every funded theorem. A theorem that changes the training distribution should reserve part of its capital against predicted future model displacement. Credit would vest in tranches across subsequent episodes and be clawed back when delayed protected-yield debt appears.
