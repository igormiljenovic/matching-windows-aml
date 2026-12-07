# Pre-registration, stage 6: do other window-based methods show the same reversal?

Fixed on 2026-12-06, before any dataset of stage 6 was generated. Git history timestamps this commit.

## Background, stated openly

Stages 3 and 4 found, on four Tide seeds, that multiplying the laundering delays by six reverses the order of a 48 h and
a 288 h window, for our detector and for plain amount matching. Both use the same candidate rule (the 64 most recent
inflows within the window), so the result could be specific to that rule. This stage asks whether methods from the
literature that use a time window in a different way show the reversal too.

Two methods with a time parameter were found:

- **FaSTMAN** (Tariq and Hassani, ECML PKDD 2023 Workshops) links a transaction to every later transaction of its
  receiver within a look-ahead window Δw, weights these links by second-order co-occurrence and finds flows as Leiden
  communities. The authors' notebook implements these steps; the final risk scoring is not published.
- **MonLAD-W** (Sun et al., WSDM 2022) counts, per account, completed "balanced states" (money in, then out) within
  sliding time windows. The public code holds only the cumulative MonLAD; MonLAD-W is Algorithm 3 of the paper.

Neither public repository has a license, so both methods are reimplemented from the papers (`src/nna/baselines/fastman.py`,
`src/nna/baselines/monlad.py`); the parts that are ours are stated below. The window plays different roles: in FaSTMAN it
bounds the delay between an inflow and a later outflow, as in our matching; in MonLAD-W it bounds the span over which
completed pass-throughs are counted, while a pass-through itself may take any time.

Development data: the two pairs of seed 301 (normal and slowed, HI and LI), generated for an earlier exploratory study,
whose labels have already been read. Both methods were run on them only to measure run time and memory (FaSTMAN at
48 h and 288 h on one stream and at 48 h on a second, MonLAD-W on all four streams); no label of them was read for this stage before this
commit. They are evaluated after this commit with the code fixed here (`scripts/v6/dev_run.sh`,
`scripts/v6/stage6_eval.py --dev`, `results/v6/report_dev.json`). If they reveal an error in the code, the fix is
recorded under Deviations before any stage-6 label is read; the methods and hypotheses below do not change otherwise.

## Data

Twelve new datasets from the public Tide generator (`~/ext/Tide`, the commit of stage 4), seeds 401, 402 and 403, with
the four configurations of stage 4 (`Tide-HI`, `Tide-LI`, and their slowed copies with the four delay ranges multiplied
by six), generated and sealed by `scripts/v6/stage6_run.sh`, which reuses the generation and sealing steps of
`scripts/v4/stage4_run.sh` unchanged. A **pair** is a normal dataset and its slowed copy with the same seed and ratio:
six pairs. Labels are read only by `scripts/v6/stage6_eval.py`, once, after all runs have finished.

## Methods, fixed before generation

Both on the whole stream (self-loops removed), each with a 48 h and a 288 h window, evaluated on the test period (last
30% of the active span, as in stages 1 to 4):

- **FaSTMAN** (`nna.baselines.fastman`, window Δw = 48 h or 288 h). As published: temporal graph of sequential
  transactions (t_s < t_d < t_s + Δw), co-occurrence weights W = max(P, P′) counted once per distinct moment, edges
  with W < 0.5 removed (the value of the authors' notebook), Leiden with modularity on the weighted directed graph
  (leidenalg, 5 iterations as in the notebook, seed 0). Ours, because the risk scoring is not published: every
  transaction in a community scores the community's longest time-respecting chain of transactions plus
  min(r, 1/r) ∈ [0, 1], r being the amount received by its sink accounts over the amount sent by its dispense accounts
  (a continuous form of the paper's criterion C2); transactions on no remaining edge score 0.
- **MonLAD-W** (`nna.baselines.monlad`, window 48 h or 288 h). Balanced states as in MonLAD (Algorithm 1) with
  δ_up = δ_down = ε = the median transaction amount of the stream (the authors' default of 10,000 is in the units of
  their bank data); windows end at every day boundary (stride one day); an account's feature is the largest number of
  balanced states it completes within one window (the paper uses the maximum of the window series); a transaction
  scores the larger feature of its sender and receiver.

AP is average precision (scikit-learn) with ties broken by row order (time), as in stages 1 to 4.

## Statistics

As in stage 4: Δ = AP(288 h) − AP(48 h) per stream and method; C = Δ(slowed) − Δ(normal) per pair; 95% percentile
intervals from a cluster bootstrap with 2000 replicates (laundering attempts for labeled rows, senders for the others;
the two arms of a pair resampled independently; within an arm all methods and windows share the weights), generator
seed 20261207. The development pairs use the same code with seed 301 only.

## Hypotheses

- **H1, FaSTMAN.** In each of the six pairs, C(FaSTMAN) > 0 with an interval that excludes zero. **Supported if this
  holds in all six pairs.** Reported alongside, per arm: Δ with its interval.
- **H2, MonLAD-W (estimation, no direction predicted).** C(MonLAD-W) per pair with its interval, read as in stage 4:
  the reversal is *present* if C > 0 with an interval excluding zero in all six pairs, *absent* if the interval
  includes zero or lies below it in all six, *mixed* otherwise.

Descriptive: lift of each method and window per arm; the share of transactions with a nonzero score, positives and
others separately.

## Limits known in advance

One generator, synthetic; three seeds of one configuration. Both methods are reimplementations; FaSTMAN's final scoring
and MonLAD-W's thresholds are our choices, fixed here. MonLAD scores accounts, so its transaction ranking is coarse.
Neither method was designed for this generator, so low absolute AP is expected; the question is the order of the two
windows, not which method is best.

## Deviations

None. Any change after this commit is recorded here with its time and whether any stage-6 label had been read.

## Results (labels read once, 2026-12-07, `scripts/v6/stage6_eval.py`, `results/v6/report.json`)

All twelve streams were generated, sealed and scored without failure; the evaluation ran once.

| Pair | C FaSTMAN, pp [95% CI] | Δ normal / slowed | C MonLAD-W, pp [95% CI] |
|---|---|---|---|
| HI-s401 | +0.07 [+0.03, +0.13] | −0.08 / −0.01 | +0.00 [−0.01, +0.02] |
| LI-s401 | +0.02 [−0.00, +0.05] | −0.03 / −0.01 | +0.00 [−0.01, +0.01] |
| HI-s402 | +0.04 [+0.01, +0.08] | −0.04 / −0.00 | −0.00 [−0.02, +0.02] |
| LI-s402 | +0.00 [−0.02, +0.02] | −0.03 / −0.02 | +0.00 [−0.01, +0.02] |
| HI-s403 | +0.01 [−0.02, +0.05] | −0.03 / −0.01 | +0.00 [−0.01, +0.01] |
| LI-s403 | +0.01 [−0.03, +0.11] | −0.02 / −0.01 | +0.00 [−0.01, +0.02] |

- **H1 (FaSTMAN): not supported.** C is positive in all six pairs but its interval excludes zero in two (HI-s401,
  HI-s402). Δ is negative on every arm: the 48 h window is ahead under normal delays and the gap shrinks after slowing,
  but the order never reverses. The effect is a few hundredths of a percentage point, against tenths to whole points
  for the detector and plain matching in stage 4.
- **H2 (MonLAD-W): absent.** Every interval includes zero; the window hardly changes the ranking.
- Descriptive: both methods rank close to chance on Tide (lift 0.84-1.31 for FaSTMAN, 1.28-1.74 for MonLAD-W, against
  roughly 1.5-30 for the detector in stage 4), so they say little about the delay mechanism either way. The window
  sensitivity of stages 3-4 is a property of methods that match an outflow to earlier inflows by amount and time and
  that rank laundering well enough for the order of two windows to matter.
