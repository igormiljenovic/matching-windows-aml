# Pre-registration, stage 4: does the window effect replicate across seeds, and does plain matching show it too?

Fixed on 2026-11-10, after the author read and approved it and before any dataset of stage 4 was generated. Git history
timestamps this commit.

## Background, stated openly

Stage 3 (`docs/PREREGISTRATION_TIDE.md`, labels read on 2026-11-09) found, on one Tide seed (201), that multiplying the laundering
delays by six reverses the order of the detector at 48 h and at 288 h, at both illicit ratios. An anonymous review (2026-11-10) asked
for two things: whether the effect repeats in independent realizations, and how much of it a simple matching of amounts and times
already shows, without the null model. Both questions are open; this protocol is written before any data for it exist.

Known in advance from seen data (exploratory, `scripts/v4/stage4_seen.py`, `results/v4/stage4/seen/`): the numbers of the matching
baseline on the datasets used in stages 1 to 3. They were looked at to find errors in the new code and do not change anything below.

## Data

Twelve new datasets from the public Tide generator (`~/ext/Tide`, commit `522cceb`), seeds 202, 203 and 204. For each seed, the four
configurations of stage 3, changed only in `random_seed`:

| Dataset | Configuration |
|---|---|
| `Tide-HI-s<seed>` | `configs/graph_HI.yaml` |
| `Tide-LI-s<seed>` | `configs/graph.yaml` |
| `Tide-HI-slow-s<seed>` | as `Tide-HI-s<seed>`, delays multiplied by 6 exactly as in stage 3 |
| `Tide-LI-slow-s<seed>` | as `Tide-LI-s<seed>`, delays multiplied by 6 exactly as in stage 3 |

A **pair** is a normal dataset and its slowed copy with the same seed and ratio: six pairs. Labels are sealed on conversion
(`nna.data.adapters.tide_generated`) and read only by `scripts/v4/stage4_eval.py`, once, after all runs have finished.

**Pairing check, before any label is read** (`scripts/v4/stage4_pairs.py`, streams only): per pair, the number of rows, the share of
identical rows (time, sender, receiver, amount, format) and the 40/30/30 periods. Expected as in stage 3: equal row counts, more than
99% identical rows and identical periods. A pair that fails this is reported as unpaired and analysed per arm only.

## Methods, fixed before generation

All on the test period, with the code at the commit that fixes this file:

- **48h, 288h**: the frozen detector (`frozen-v2`) with a 48 h and a 288 h window, same 64 regions and 20 synthetic streams.
- **mix**: the fused ranking of stage 3, unchanged (RRF, c = 60, of 48h, 288h, the extension at 48 h, `s_choice`, chain at 48 h).
- **rrf_48_288**: plain RRF (c = 60) of 48h and 288h.
- **match48, match288**: the amount-and-time matching baseline (`nna.baselines.matching`, score `match`) with a 48 h and a 288 h
  window: same candidate inflows and the same inheritance by the matched inflow as the detector, ranked by the closeness of the
  log-amounts alone, no null model.
- **match_m48, match_m288**: the same with the number of candidates as a crude control (`match_m`). Secondary.

AUPRC is average precision (scikit-learn) with ties broken by row order, as in stages 1 to 3 (`e10_fusion.metrics`).

## Statistics

For a method pair (long, short) on one arm, **Δ = AUPRC(288 h) − AUPRC(48 h)**. For one pair of arms, the **contrast**
**C = Δ(slowed) − Δ(normal)**. Intervals: 95% percentile bootstrap, **2000 replicates**, generator seed 20261111; clusters are
laundering attempts for labelled rows and senders for the others, as in stage 3. The two arms of a pair are resampled independently,
because attempt identifiers are not assumed to correspond between arms; this ignores their positive correlation and so tends to widen
the interval of C. Within an arm, all methods use the same replicate weights.

## Hypotheses

- **H1, the reversal replicates (detector).** In each of the six pairs, C(detector) > 0 with an interval that excludes zero.
  **Supported if this holds in all six pairs.** Reported alongside, per arm: Δ with its interval (the P1 and P2 of stage 3).
- **H2, plain matching (estimation, no direction predicted).** C(match) per pair, with its interval, and the difference
  C(detector) − C(match) with a paired interval (same weights for both methods). Read as: the reversal is *present* in matching if
  C(match) > 0 with an interval excluding zero in all six pairs, *absent* if the interval includes zero or lies below it in all six,
  *mixed* otherwise. The same for match_m (secondary).
- **H3, fusion (estimation).** Per arm, AUPRC of mix divided by the larger of AUPRC(48 h) and AUPRC(288 h), and the same for
  rrf_48_288; mix − rrf_48_288 with a paired interval. A fusion is said to *retain* performance on an arm if its share is at least
  0.8 (point estimate); this threshold is fixed here, and stage 3 suggests it will fail on slowed arms.

Everything else is descriptive: P@100 and the number of distinct attempts among the top 100, per method; the share of labelled hops
within 48 h per arm (as in stage 3); the share of transactions with a match at 48 h and 288 h, positives and others separately.

## Reanalysis of stage 3 (approved by the author on 2026-11-10, recorded before it is run)

The stage-3 scores of seed 201 are evaluated again with the statistics above (2000 replicates, intervals for C, H2 and H3 methods).
This reads the stage-3 labels a second time. The stage-3 result with 200 replicates stays the primary result of stage 3; the
reanalysis is reported as such, and seed 201 does not count towards H1.

## Limits known in advance

One generator, synthetic; three seeds are three realizations of the same configuration, not new generators. The slowed delay is a
configuration parameter. Scores are retrospective. The matching baseline is one simple choice among many.

## Deviations

Bug fixes that do not read labels are allowed and recorded here with their reason. Any other change after labels are read makes the
affected result exploratory.

- Storage, 2026-11-10, before any stage-4 dataset was generated: the Windows disk has 25 GB free and twelve datasets need about
  23 GB, so the raw generator output goes to the WSL disk (`~/stage4_raw`) instead of `data/raw/tide_fresh`. Nothing else changes.
- Storage, same evening, during the runs and before any stage-4 label was read: the WSL disk is a file on the same Windows disk, so
  this saved less than expected. Raw generator CSVs are gzip-compressed once their dataset is sealed (stage 3's as well); they are
  read only when sealing. Nothing else changes.
- Sensitivity analysis, approved by the author on 2026-11-11 after a second review and recorded before it is run: the labels of
  stage 4 (second reading) and of stage 3 (third reading) are read again by `scripts/v4/stage4_paired.py`, on the saved scores, for
  two things. (a) A paired bootstrap: the same cluster weights (laundering attempts, and senders for the other rows) in the normal and
  the slowed stream of a pair, so that the interval of C keeps the covariance between the arms; 2000 replicates, seed 20261112,
  everything else as above. (b) A description of what the longer window changes for the matching: per stream and label, the share
  of test transactions whose number of candidate inflows grows from 48 h to 288 h (cap 64) and whose matching score changes. The
  independent bootstrap above stays the primary result; the paired one is reported as a sensitivity analysis, and nothing in this
  protocol changes.
- Tie rule of AP, approved by the author on 2026-11-11 after a third review and recorded before it is run: AP above is
  scikit-learn's average precision after ties are broken by row order (time order of the test rows), as in stages 1 to 3. A
  label-free census of the saved scores found almost no ties for the detector (groups of at most ten rows, none in the top 1%)
  but many for the matching baseline (about 72% of the rows tied, including about 98% of the top 1%, because an exact amount
  match gives the maximal score). The labels of stage 4 (third reading) and of stage 3 (fourth reading) are therefore read again
  by `scripts/v4/stage4_ties.py`, on the saved scores, to compute AP with tied scores grouped (scikit-learn's own rule) for every
  method, and the intervals of C (detector, matching, count-adjusted matching) with the statistics above: 2000 replicates, arms
  resampled independently, generator seed 20261113. The row-order results stay the primary result; this is reported as a
  sensitivity analysis, and nothing in this protocol changes.
