# Pre-registered success criteria and stopping rule

Locked on 2026-10-20, before running the multi-dataset benchmark. Changes after this date must be
recorded below with date and reason; they may not be motivated by benchmark results.

## Protocol

- All hyper-parameters (window, kappa, beta, number of regions, combiner, ensemble size) are selected
  on the validation days of IBM HI-Small only and then frozen.
- Every other dataset is run with the frozen configuration, without any tuning.
- Labels are used only for evaluation.

## Datasets

Main: IBM AMLworld HI-Small, LI-Small, HI-Medium, LI-Medium; SAML-D; TransXion; Tide (HI, LI);
XBlock Ethereum phishing (real); AMLGentex (generated, controlled size/structure).
Boundary controls (K1 not expected to hold): PaySim (account takeover, no chains), Elliptic (no amounts).

## Criteria

| # | Criterion | Threshold |
|---|---|---|
| K1 | Effectiveness | On >= 80% of main datasets, AUPRC above the best unsupervised baseline (MIDAS-R, FlowScope, Isolation Forest, ...), with the 95% bootstrap CI of the difference excluding 0 |
| K2 | Value of nesting | On >= 80% of main datasets, nested null > flat null and > hash regions, statistically significant |
| K3 | Calibration | On normal traffic, fraction of p <= 0.001 within [0.0005, 0.002]; realized false-alert fraction at BH q = 0.1 <= 0.15 |
| K4 | Robustness | Seed variation (regions, ensemble) changes AUPRC by < 10% relative; +-50% parameter changes do not change the main conclusions |
| K5 | Scalability | Linear time, >= 1M transactions/s scoring, verified on >= 30M transactions |
| K6 | Ablation | Every component improves results on the majority of datasets; components that do not are removed |
| K7 | Diminishing returns | Improvements worth < 5% relative AUPRC averaged over datasets are not pursued (future work) |

## Stopping rule

1. Research is frozen when K1-K7 hold, or on 2026-11-24 at the latest, whichever comes first.
2. If a criterion fails at the 2026-11-17 checkpoint, exactly one repair iteration is allowed (until 2026-11-24).
3. After the freeze no new experiments are run; failing criteria are reported as limitations.
4. Boundary-control datasets are reported as limits of the method, not as failures.

## Change log

### 2026-10-20 (approved by the author before any held-out labels were inspected)

During development, results with labels were inspected on IBM HI-Small, IBM LI-Small and TransXion.
To keep the evaluation honest the datasets are split into:

- **Development datasets** (may inform method decisions; reported and marked as seen during
  development): IBM HI-Small, IBM LI-Small, TransXion.
- **Held-out datasets** (labels not inspected until the freeze; evaluated exactly once with the
  frozen configuration): SAML-D, Tide-HI, Tide-LI, XBlock Ethereum phishing, IBM HI-Medium,
  IBM LI-Medium, plus the boundary controls PaySim and Elliptic.

K1 and K2 are computed on the held-out main datasets only (stricter than before). Thresholds
are unchanged. Until the freeze, held-out datasets may only be used for label-free diagnostics
(runtime, score distributions, calibration of p-values on all traffic).

### 2026-10-21: configuration frozen (git tag `frozen-v1`), approved by the author

Decided on the validation periods of the development datasets only:

| Element | Frozen value |
|---|---|
| Regions | METIS, k = 64, seed 0, streaming assignment of new accounts |
| Window | 48 h (activity-normalised window rejected on development data) |
| Null model | parameters fitted on the burn-in period (online daily re-estimation rejected: no consistent gain, worse calibration on IBM) |
| Amount null | log-normal per payment format (per-account null rejected: mixed effect) |
| kappa, beta | 50, 0.5 |
| Calibration | day-matched ensemble of R = 20 null streams, at most 1M calibration rows per day, mid-p ties, exponential (POT) tail above the calibration maximum |
| Combination | Fisher over cons, chain, fan_out, fan_in, s_choice (omnibus rejected under ensemble calibration) |

Primary score: `ens_fisher`. Reported alongside: leave-one-out variants (K6), chain only, flat and hash
nulls (K2), baselines MIDAS-R, Isolation Forest, FlowScope (K1). K4 is taken from the development
robustness study (docs/results, results/dev_robustness.csv). K5 from the IBM Medium runs.

### 2026-10-21: frozen-v1 result and start of the single repair iteration (approved by the author)

frozen-v1 was evaluated on held-out SAML-D, Tide-HI and Tide-LI (results/final/report.md, kept as
reported). It failed K1/K3 there: individual components were strong (e.g. SAML-D counterparty
choice AUPRC 0.31, Tide chains 0.05-0.08) but some component null models were badly miscalibrated on
normal traffic (up to 40% of normal transactions with p <= 0.001), which dominated the Fisher
combination. The remaining datasets were not run (benchmark stopped by low system memory).

The single repair iteration permitted by the stopping rule is used now. Consequences:
- SAML-D, Tide-HI and Tide-LI become **seen** datasets (may inform the repair; reported as seen).
- Still held out, evaluated exactly once with frozen-v2: XBlock Ethereum phishing, IBM HI-Medium,
  IBM LI-Medium (main); PaySim, Elliptic (boundary controls). K1/K2 are computed on these.
- frozen-v1 and frozen-v2 results are both reported.
- Repair design rule, fixed before any repair result is seen: candidate variants are compared on the
  validation periods of the six seen datasets by the mean of AUPRC divided by the best candidate's
  AUPRC on that dataset; the best mean wins; ties (within 2%) go to the simpler variant.

### 2026-10-21: repair decision and freeze of frozen-v2 (git tag `frozen-v2`)

Decision rule applied to the validation periods of the six seen datasets (scripts/repair_decision.py):
mean relative AUPRC dbl_fisher_wo_fans 0.660 > dbl_fisher_wo_fan_out 0.618 > ens_fisher (v1) 0.535 >
dbl_fisher 0.455 > dbl_omni 0.385. Winner: **dbl_fisher_wo_fans**: Fisher combination of cons, chain
and s_choice with double calibration p = max(p_null_ensemble, p_observed_previous_3_days); all other
frozen-v1 settings unchanged. Fan components are dropped (also consistent with K6 on frozen-v1).
This is the single repair iteration; no further method changes are permitted. Final evaluation runs
once on the still held-out datasets (ETH-Phishing, HI-Medium, LI-Medium; controls PaySim, Elliptic)
and, for completeness, on the seen datasets.

### 2026-10-22: implementation-only change during the frozen-v2 run

The ensemble runs on XBlock Ethereum (3M accounts) ran out of memory. The simulator's hash maps were
replaced by an open-addressing pair set and a Fenwick tree that samples receivers with exactly the same
distribution (proportional to earlier in-activity within the region), and the pass-through ring buffer
uses int32 indices. The method, its parameters and all outputs' distributions are unchanged (unit tests
pass); only memory use differs. Completed frozen-v2 runs are kept; missing runs are resumed.

### 2026-11-02: status of the later studies (recorded after the v3 results were seen)

Rule 3 of the stopping rule ("After the freeze no new experiments are run") was written for the v1/v2 study. Read
literally it forbids everything done after `frozen-v2`, so this is recorded as a deviation from that literal reading, not
as something the rule allowed. The decision to continue was taken after the v2 results were known, which is why the later
work needs new data:
- The post-hoc analyses (`docs/posthoc_revision.md`), frozen v3 (`docs/V3_EVALUATION.md`) and the planned v4 are separate
  studies with their own protocols. None of them changes the frozen-v1 or frozen-v2 results or the reported outcome of K1-K7.
- AMLGentex, listed above among the datasets, was not run for v1/v2; it was first run in the v3 evaluation.
- v4 is pre-registered separately in `docs/PREREGISTRATION_v4.md` before its new data are evaluated. The working plan is
  `docs/PLAN_v4.md`.
