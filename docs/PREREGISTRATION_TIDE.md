# Pre-registration: does the matching window follow the speed of laundering? (fresh Tide data)

Fixed on 2026-11-04, before any of these datasets was generated. Git history timestamps this file. Approved by the author.

## Background, stated openly

On data already inspected, the detector with a longer matching window is much better on IBM AMLworld and SAML-D and much worse on
Tide, where the generator limits the delay between layering hops to 48 h. The hypothesis below arose from those results, so it can be
tested only on data that did not exist when it was formed. No public generator of IBM AMLworld is known to us, so the test uses the
public Tide generator (`~/ext/Tide`, commit `522cceb`).

## Data

Four new datasets, all with `random_seed: 201`, so that background traffic differs as little as the generator allows:

| Dataset | Configuration |
|---|---|
| `Tide-HI-s201` | `configs/graph_HI.yaml`, unchanged apart from the seed |
| `Tide-LI-s201` | `configs/graph.yaml` (the generator's lower illicit ratio), unchanged apart from the seed |
| `Tide-HI-slow-s201` | as `Tide-HI-s201`, with the delays below multiplied by 6 |
| `Tide-LI-slow-s201` | as `Tide-LI-s201`, with the delays below multiplied by 6 |

Delays multiplied by 6, and nothing else: `hop_delay_hours` [1, 48] to [6, 288], `inflow_to_withdrawal_delay` [1, 24] to [6, 144],
`international_delay_days` [1, 7] to [6, 42], `transfer_delay_hours` [1, 8] to [6, 48].

Labels are sealed on conversion (`nna.data.adapters.tide_generated`) and read only by `scripts/v4/tide_fresh_eval.py`, once, after all
runs have finished. Checks before that use row counts, time ranges and accounts only.

## Methods, all unchanged from the frozen code (`frozen-v2`) apart from the window parameter

Same 40/30/30 periods, same 20 synthetic streams and 64 regions. Windows: 48 h (the frozen detector), 96 h and 288 h. 288 h is 6 times
48 h, so it is the window that matches the slowed hops. Fusions `rrf_core` and `rrf_v2_v3` as defined in `scripts/v4/e10_fusion.py`.

## Predictions, on test-period AUPRC

- **P1, normal speed.** On `Tide-HI-s201` and `Tide-LI-s201`, 48 h is above 288 h.
- **P2, slowed.** On `Tide-HI-slow-s201` and `Tide-LI-slow-s201`, 288 h is above 48 h.
- **P3, interaction.** The ratio of AUPRC at 288 h to AUPRC at 48 h is higher on the slowed dataset than on its normal counterpart,
  for HI and for LI.

Differences for P1 and P2 are reported with a 95% paired cluster bootstrap interval (200 replicates; laundering attempts and, for
other rows, senders as clusters). P1 and P2 hold on a dataset only if the interval excludes zero in the predicted direction. P3 is read
from the point estimates. **The hypothesis is supported only if P1, P2 and P3 all hold on both HI and LI.** Otherwise we report it as not
supported, with the numbers.

## Descriptive, no prediction

96 h on all four datasets; R@1% and P@100 for every method; `rrf_core` and `rrf_v2_v3` against 48 h; the share of labelled hops within
48 h on each dataset, measured as in the exploratory analysis.

Added on 2026-11-04, while the first dataset was being generated and before any label was read: the rank fusion of the detector at 96 h and
at 288 h with the 48 h extension (`96h+v3`, `288h+v3`), also descriptive. It comes from an exploratory look at seen data, where keeping the
extension at 48 h limited the loss of a longer window on Tide. The predictions above do not change.

## The mix, added on 2026-11-04 before any fresh label is read and before its test scores are read anywhere

**mix** is the unweighted reciprocal rank fusion (c = 60) of five lists: the detector at 48 h, the detector at 288 h, the extension at 48 h,
the counterparty surprise `s_choice` and the chain score at 48 h. It is the mix with the highest mean relative AUPRC among the 19 lists compared
on validation periods of HI-Small, LI-Small, their slowed copies, SAML-D, TransXion and Tide (`scripts/v4/mix_val.py`, `results/v4/mix_val.json`),
and it is above the detector at 48 h on all eight. That selection does not count as evidence.

- **P4.** On each of the four fresh datasets, mix has an AUPRC at least that of the detector at 48 h (point estimates, with the paired interval reported).

Runs on the server instead of the laptop, with the same seed. On IBM Medium and Large, where a fresh dataset cannot be generated, mix is reported on
validation and test as exploratory, because those periods have been inspected (`scripts/v4/mix_eval.py`).

## Limits known in advance

One seed and one generator, which is synthetic and not the IBM benchmark; the slowed delay is a configuration parameter, not observed
criminal behaviour. Scores are retrospective, so a longer window delays alarms by up to its length, which this test does not measure.

## Deviations

Bug fixes that do not read labels are allowed and are recorded here with their reason. Any other change after labels are read makes the
affected result exploratory.

- Server setup, 2026-11-04, no label read: the first generation on the server failed because the generator's `requirements.txt` omits numpy and pandas. The packages were installed in the laptop's versions (commit `d04ac23`).
- Machine, 2026-11-08, before any fresh label was read: the server became unreachable during round 3 and nothing was retrieved from it. The four fresh datasets are generated and run on the laptop instead, with the same code, seed and commands (`scripts/v4/laptop_r3.sh`), one job at a time. The sealed labels are read once, by `scripts/v4/tide_fresh_eval.py`, on these outputs.
- IBM, same date: mix is computed on Medium from new 48 h and 288 h scores and the channel files already on the laptop. IBM Large does not fit the laptop, so mix is not evaluated there unless the server returns.
- Reanalysis, approved by the author on 2026-11-10 after an anonymous review, recorded before it is run: the labels of the four fresh datasets are read a second time by `scripts/v4/stage4_eval.py --reanalysis`, with the statistics of `docs/PREREGISTRATION_STAGE4.md` (2000 replicates, an interval for the contrast of 288 h minus 48 h between slowed and normal, the matching baseline and the plain fusion of the two windows). The scores are those of the first reading. The verdict above, with 200 replicates, stays the result of this protocol; the reanalysis is reported as such.
- Sensitivity analysis, approved by the author on 2026-11-11 and recorded before it is run: the labels of the four fresh datasets are
  read a third time by `scripts/v4/stage4_paired.py` (see `docs/PREREGISTRATION_STAGE4.md`, deviations), on the same scores. The
  verdict above stays the result of this protocol.
- Tie rule, approved by the author on 2026-11-11 and recorded before it is run: the labels of the four fresh datasets are read a
  fourth time by `scripts/v4/stage4_ties.py` (see `docs/PREREGISTRATION_STAGE4.md`, deviations), on the same scores. The verdict
  above stays the result of this protocol.
