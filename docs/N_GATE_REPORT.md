# Report for gate N1–N4 (2026-11-04)

Internal working document. Everything is on the validation periods of already seen datasets, and therefore exploratory. The rules are in `docs/PLAN_v4.md`, section 7, and the raw numbers in `docs/n_gate.json`.

## Summary

- **The gate fails; the outcome is D from section 8.** No freezing of v4 and no fresh test.
- **A longer window is not a general solution.** It helps on the IBM datasets (up to 4.8 times on Large), and hurts on TransXion, Tide and AMLGentex (0.55, 0.06–0.08 and 0.56–0.57 times at 28 days).
- **Fusion does not solve slow tempo.** The selected `rrf_fans` is 1.33 times above v2 on average, but on the stretched Medium it stays below v2, and on Tide it loses 34%.
- **None of the 20 candidates meets N2, N3 and N4 together,** even when the selection rule is ignored.

## Reading

| Criterion | Threshold | `rrf_fans` | Passes |
|---|---|---|---|
| N1 | Best mean, a difference of up to 2% goes to the simpler one | 0.632; threshold 0.619, `rrf_core` 0.611 | selected |
| N2 | ≥ 1.1 × v2 (0.475) | 1.33 × | yes |
| N3 | ≥ v2 on ≥ 3/4 stretched datasets | 1.16; 1.88; 0.87; 0.57 (2/4) | **no** |
| N4 | Ratio to v2 ≥ 0.9 per family | Tide 0.66; AMLGentex 1.27 | **no** |

## Mean relative AUPRC per family

| Method | Mean | IBM | IBM-Large | TransXion | SAML-D | Tide | AMLGentex |
|---|---|---|---|---|---|---|---|
| `rrf_fans` | 0.632 | 0.74 | 0.21 | 0.76 | 0.59 | 0.58 | 0.93 |
| `rrf_core` | 0.611 | 0.59 | 0.25 | 0.33 | 0.87 | 0.98 | 0.64 |
| `rrf_all` | 0.610 | 0.61 | 0.20 | 1.00 | 0.47 | 0.46 | 0.93 |
| `cauchy_core` | 0.579 | 0.48 | 0.25 | 0.30 | 0.89 | 0.86 | 0.70 |
| `cauchy_all` | 0.574 | 0.47 | 0.20 | 0.88 | 0.48 | 0.40 | 1.00 |
| `minrank_core` | 0.551 | 0.43 | 0.25 | 0.30 | 1.00 | 0.77 | 0.56 |
| `minrank_all` | 0.541 | 0.44 | 0.18 | 0.91 | 0.51 | 0.39 | 0.81 |
| `rrf_core_w96` | 0.537 | 0.72 | 0.32 | 0.26 | 0.92 | 0.44 | 0.56 |
| `v2multi_96_672` | 0.515 | 1.00 | 0.86 | 0.09 | 0.35 | 0.29 | 0.49 |
| `v2multi_96_288` | 0.490 | 1.00 | 0.62 | 0.09 | 0.34 | 0.37 | 0.52 |
| `rrf_core_w288` | 0.478 | 0.67 | 0.46 | 0.20 | 0.93 | 0.11 | 0.49 |
| `v2` | 0.475 | 0.62 | 0.22 | 0.15 | 0.24 | 0.89 | 0.73 |
| `rrf_v2_v3` | 0.473 | 0.64 | 0.20 | 0.17 | 0.17 | 0.90 | 0.76 |
| `v2_w96` | 0.467 | 0.97 | 0.36 | 0.09 | 0.27 | 0.52 | 0.59 |
| `tier_10000` | 0.467 | 0.65 | 0.23 | 0.16 | 0.14 | 0.85 | 0.76 |
| `rrf_core_w672` | 0.464 | 0.67 | 0.55 | 0.18 | 0.87 | 0.07 | 0.46 |
| `v2_w672` | 0.460 | 0.88 | 1.00 | 0.08 | 0.32 | 0.06 | 0.41 |
| `tier_1000` | 0.456 | 0.69 | 0.22 | 0.16 | 0.09 | 0.80 | 0.78 |
| `v2_w288` | 0.435 | 0.88 | 0.69 | 0.08 | 0.35 | 0.13 | 0.47 |
| `tier_100` | 0.431 | 0.61 | 0.16 | 0.17 | 0.08 | 0.79 | 0.78 |
| `v3` | 0.394 | 0.43 | 0.14 | 0.14 | 0.08 | 0.79 | 0.78 |
| `rrf_v2_struct` | 0.336 | 0.38 | 0.16 | 0.14 | 0.12 | 0.49 | 0.73 |

## Limitations

- Synthetic datasets, mostly from the same generators, and already seen data.
- The threshold and the selection rule were not changed. The 672 h window and `v2multi` were added after the first round, before the results of the windows outside the pilot datasets, which is recorded in appendix B of the plan.
- Inflow and chain scores arrive later, so the windows were measured as a lookback, and the delay up to the window length is not accounted for. The canceled check of scoring on arrival did not measure this.
- Fusion had been seen on some of the datasets before the gate was written down.
