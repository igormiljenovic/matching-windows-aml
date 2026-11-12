# Stage 5, feasibility check: a detector that does not depend on the choice of window

Written on 2026-11-12, before any number of this check was computed. Git history timestamps this commit. This is development on
seen data only; it is exploratory and decides whether a confirmatory stage 5 (own pre-registration, fresh data) is worth running.
`paper2` (tag `paper2`) is frozen and is not changed by anything here.

## Question

Stages 3 and 4 showed that the better matching window depends on the laundering delays, which are unknown in practice. Can one
detector scan several windows and still rank about as well as the best fixed window, on data where short windows win and on data
where long windows win, while keeping a valid p-value?

## Data (all seen; no fresh label is read)

Validation periods of the frozen detector (`dbl_fisher_wo_fans`, double calibration), runs already in `results/exp_ensemble`
(now in OneDrive), windows 48, 96, 288 and 672 h:

| Dataset | 48 h run | Longer windows |
|---|---|---|
| Tide-HI, Tide-LI, HI-Small, LI-Small, SAML-D, TransXion | `<d>_metis64_R20_e0` | `<d>_metis64_R20_w{96,288,672}` |
| HI-Small-f6, LI-Small-f6 (attempts stretched sixfold) | `<d>_metis64_R20` | `<d>_metis64_R20_w{96,288,672}` |

The seen Tide sets favour short windows, the stretched IBM copies long ones. The labels of the fresh Tide seeds 201 to 204 are not
used (decision of the author, 2026-11-12). The longer-window runs were made without the fan components; the primary score does not
use them, so the four windows are comparable.

## Methods, fixed before computing

For window W, s_W is the detector statistic and p_W its calibrated p-value.

- **Fixed windows (reference):** rank by s_W, as in the paper, W in {48, 96, 288, 672}. The best of the four on each dataset is the
  *oracle window*, which a user could not know in advance.
- **MW-min (candidate):** rank by min_W p_W over the four windows. Ranking by the minimum equals ranking by its Bonferroni or Šidák
  correction, 4·min p or 1-(1-min p)^4, which is a valid p-value under any dependence between windows.
- **MW-cauchy (alternative):** Cauchy combination, mean over W of tan((0.5 - p_W)·π).
- **MW-fisher (alternative):** sum over W of -2·log p_W.

Ties are broken by row order, as in the paper. The metric is AP on the validation period.

## Decision rule, fixed before computing

Ratio = AP of the method / AP of the oracle window, on each of the eight datasets.

1. **GO with MW-min** if its ratio is at least 0.80 on all eight datasets.
2. Otherwise **GO with the alternative** (MW-cauchy before MW-fisher) whose ratio is at least 0.80 on all eight, recorded as such.
3. Otherwise **NO-GO** for this design. The numbers go to the author, and `paper2` remains the submission unless the author
   decides otherwise.

Reported as well, without changing the decision:

- the ratio to the 48 h window and to the 288 h window;
- the AP of each fixed window ranked by p_W instead of s_W;
- the share of unlabelled rows with Bonferroni-corrected p ≤ 10^-3.

## Control required before any confirmatory stage

The same multi-window scan applied to count-adjusted matching. It is computed after this check and does not affect the GO
decision, but the confirmatory pre-registration must compare against it.
