# Report for gate G1 (2026-11-03)

Internal working document. All results are exploratory. Details and rules are in `docs/PLAN_v4.md`.

## Summary

- **Cases did not succeed.** Criterion (b) fails on all 4 IBM datasets, so v4 in this form is shut down under the rule written before the results.
- **The main finding is tempo.** v2 is strong when laundering attempts are short. When they last 6 times longer, lift drops 2–5 times.
- **The cut into blocks is not the main cause.** On the same rows it makes a difference of 1.27–1.52 times.
- **ETH-Cryptopia is not usable as a test.** The address list does not say who laundered money in the test period.

## What we now know about the drop from Medium to Large

Lift = how many times AUPRC is above random ranking.

| Measurement | HI | LI |
|---|---|---|
| Medium, test | 91.7 | 62.6 |
| Medium slowed 6 times, test | 33.3 (D = 2.76, partial cause) | 13.9 (D = 4.50, strong cause) |
| Large full, test | 22.0 | 8.8 |
| Large full sped up 6 times, test | 58.2 | not done |
| Large full, validation, plain / sped up | 25.0 / 77.5 (Medium: 87.6) | 13.6 / not done |
| Large segments s5 and s6, test | 13.6 | 8.0 |
| Same rows s5 and s6, full split | 20.7 (1.52 times) | 10.2 (1.27 times) |

**Reading:**
- Tempo acts in both directions. The same detector on the same traffic changes lift 2.6–3.1 times just by changing the speed of the attempts on HI.
- On validation, the sped-up HI-Large almost reaches Medium, even though it has 6 times more rows, so dataset size is not needed as an explanation. On test it reaches 58 of 92. A likely reason is that there only 44% of positives belong to attempts, but that explanation was written after looking at the results.
- For LI we only have slowing down, because only HI-Large was sped up.
- v3 is not more robust to tempo than v2 (D = 2.75 and 3.67).

**Caveat:** the rule for speeding up ("approaches lift 92") has no numerical threshold, so this is my reading, not an automatic verdict. The condition that f = 6 resembles Large is not fully met (2.73 tx per attempt versus about 1.9).

## Gate G1

| Criterion | HI-Small | LI-Small | HI-Medium | LI-Medium | Verdict |
|---|---|---|---|---|---|
| a. Largest component ≤ 10% | 0.92% | 0.50% | 1.83% | 0.16% | Passes |
| b. Concentration ≥ 2 | 1.05 | 0.97 | 1.24 | 1.09 | **Fails** |
| c. AUPRC of cases versus the best of v2, v3 | 0.053 / 0.108 | 0.008 / 0.024 | 0.049 / 0.116 | 0.004 / 0.033 | Fails |
| d. Attempts in the first 100 cases, versus the best of v2, v3 | 48 / 91 | 15 / 31 | 282 / 522 | 8 / 60 | Fails |

(e) slow tempo and (f) harm outside IBM also fail. Thresholds were not changed.

**Why they do not work:** candidates that link through an account are not laundering more often than other candidates (ratio about 1). Linking brings no new information.

## Other checks

- **Regression:** v2 reproduces. AUPRC differences are at most 0.34% on all 8 datasets.
- **Seeds (E4):** the largest AUPRC change is 6.6% (TransXion), the rest up to 2.1%. The threshold is 10%, so v2 passes.
- **Transactions outside attempts (E8):** they touch attempt accounts in at most 1.7% of cases, yet make up 35–38% of positives on HI and 70–77% on LI. The "Expansion" variant is dropped.
- **Calibration on the full Large:** the share of p ≤ 0.001 is good (0.094% and 0.100%). Alarms pass on HI-Large (30, of which 26 correct), and fail on LI-Large (18, of which 5 correct).

## ETH-Cryptopia (counting only, no detector)

- One wallet carries 93.8% of the rows that touch labels: 75,689 senders over three days, all forwarded in 8 rows. This looks like the theft itself.
- Without it, activity is the same before and after the hack: about 49 and 54 rows per day.
- Only 8.4% of addresses are active, and 4.1% from the day of the hack onward. Almost half of those addresses were also active before the hack.
- The wallet of the second theft (1,675.89 ETH from 17,275 senders, consistent with reports) is not on the list.
- Activity spans from 2017 to 2020, with a peak almost a year after the hack. The repository does not explain how the list was made.

**Recommendation:** the dataset does not enter the families. Then, under appendix A of plan v4, it must pass on both remaining families (Tide and AMLGentex), and the paper explicitly states that there is no test on real laundering.

## What next

**The safe version of the paper goes ahead in any case** and does not depend on this decision: replication, tempo, leakage in the AMLGentex adapter, calibration, limitations.

**The question is whether another form of v4 exists.** Two candidates, both new hypotheses after seen results:

1. **Longer window (E11).** v2 looks for earlier transactions only 48 h back, and on Large the attempts last 6 times longer. One parameter, no new code and no new calibration.
2. **Rank fusion of channels (E10).** Mean relative AUPRC 0.733 versus 0.523 for v2. AUPRC is better on 4 of 8 datasets (SAML-D 3.6 times, TransXion 2.3 times), and R@1% on 6 of 8. But on HI-Medium and LI-Medium it loses 17% and 22%, and the top of the list weakens (P@100 0.75 versus 0.98). It also needs a new calibration.

**Addendum, pilot for the longer window (2026-11-03, validation, AUPRC, small IBM datasets only):**

| Dataset | 48 h | 96 h | 288 h |
|---|---|---|---|
| HI-Small slowed | 0.048 | 0.076 | 0.088 |
| LI-Small slowed | 0.007 | 0.019 | 0.021 |
| HI-Small | 0.108 | 0.144 | 0.130 |
| LI-Small | 0.024 | 0.047 | 0.039 |

Both windows pass the pilot rule. The best window grows with the duration of the attempts. Rank fusion on the slowed datasets barely changes AUPRC. The cost of a longer window is alarm delay, up to 4 and 12 days respectively.

**Recommendation:** one validation round, then a decision by gate N1–N4 from section 7 of the plan, which was written down before those results. If it fails, we stay with the safe version. If it passes, freezing by 2026-11-24 and a fresh test follow. My rough estimate, not a measurement: a clear success on both families has about 15–25%, because on AMLGentex MIDAS-R must also be beaten. A partial result, e.g. only on Tide, is more likely.
