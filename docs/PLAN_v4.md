# Work plan until submission (INFOTEH 2026-12-15)

Working document. We follow it step by step and mark here what has been done.
Created 2026-11-02 based on the v3 results, the code in the repository and verified sources (list at the end).

Markers: `[ ]` not started, `[~]` in progress, `[x]` done.

*English version for publication, translated from the Bosnian original and edited: internal coordination notes (who does which step, scheduling between people) were removed. Rules, gates, results and the deviation log are unchanged.*

**Approved 2026-11-02:** the plan and the rules, local commits on branch `v4`, **no push until the very end**.

---

## 1. Goal

**Submit the strongest paper the data actually support, not the paper with the prettiest numbers.**

The paper has two possible main messages, depending on what the tests show:

| Outcome | Message of the paper |
|---|---|
| v4 passes the test on new data | Two-stage detector: a wide net, then calibrated cases. The success of v2 did not transfer, and this is the answer to that. |
| v4 does not pass | Pre-registered check: where the method works, where it does not, and why. Plus the negative result of v4. |

Both papers are legitimate. That is why we first build the safe version (phase 1), and v4 is an upgrade.

**Rough estimate, not a measurement:** gate G1 passes with about 50%, and a clear success of v4 on new data, including real data, with about 20–30%.

### Five questions the paper answers

| # | Question | How we answer it |
|---|---|---|
| P1 | Does the success of v2 transfer to new data? | We already have it: partly no (section 2) |
| P2 | Is the slow speed of laundering the cause of the drop, or the cut into blocks, or something else? | E2 and E3: intervention, not just a comparison of groups |
| P3 | Do cases give a better detector than v2, v3 and a simple two-stage list? | E5 on development, then v4 on new data |
| P4 | Does case-level testing give usable alarms with a controlled share of false ones? | v4 on new data, with an A/A test |
| P5 | What happens on real laundering? | ETH-Cryptopia, if it passes the feasibility check |

**Status 2026-11-03:** P2 is answered (E2, E3): the largest cause found is the speed of laundering. The answer to P3 is no: cases do not give a better detector (G1), so from now on P3 and P4 refer to the new form of v4, if it passes gate N1–N4. P5 is dropped (D4), and the paper states this explicitly.

---

## 2. What we know

### 2.1 Results of v3 (frozen, `frozen-v3`, 25 datasets, 14 new)

| Dataset | v2 AUPRC | v3 AUPRC | v2 lift | R@1% v2 → v3 | v2 > best baseline (CI) | v3 > best baseline (CI) | BH v2 alarms/correct | BH v3 alarms/correct |
|---|---|---|---|---|---|---|---|---|
| HI-Medium | 0.099 | 0.097 | 92 | 23.5 → 30.2% | yes | yes | 16/15 | 16/15 |
| LI-Medium | 0.032 | 0.016 | 63 | 11.3 → 13.6% | yes | yes | 0/0 | 0/0 |
| HI-Large (6 seg., mean) | 0.0167 | 0.0169 | 14 (5–23) | 12.0 → 15.9% | 6/6 | 6/6 | 9/6 | 212/28 |
| LI-Large (6 seg., mean) | 0.0042 | 0.0026 | 7 (3–13) | 6.6 → 8.0% | 2/6, rest undecided | 1/6 | 1946/39 | 713/4 |
| AMLGentex (2 seeds) | 0.013 | 0.013 | 2 | below random (0–0.6%) | 0/2, significantly worse | 0/2 | 15/0 | 14/0 |

Answers of v3 on the 14 new datasets: Q1 v3 > v2 AUPRC 3/14, recall 14/14. Q2 nested > flat 9/14 and 11/14. Q3 v3 > baseline 7/14 and 11/14.

On the 11 datasets from the paper, v3 has a worse R@1% on SAML-D (−15 p.p.), Tide-HI (−3.5) and ETH (−3). On TransXion and Elliptic, flat is better than nested.

Caveat: the segments are not independent replications (two simulations, HI and LI share almost the same traffic, the AMLGentex seeds share a configuration). That is why we read the results by generator family, not by counting datasets.

### 2.2 Diagnostics (exploratory)

| Finding | Numbers |
|---|---|
| No error in data preparation | `Patterns` and the processed table match exactly on all 4 splits |
| Attempts of the same size, but slower | Median duration 4.6 days on Medium, 27–28 on Large; mean 8.3–8.8 tx everywhere |
| The cut into blocks splits attempts | Visible in the test: 56% of attempts on Medium, 22–23% on Large; 4.6–4.8 tx versus 1.9 tx per attempt |
| The speed of laundering explains only part of the drop in v2 recall | HI 18–35%, LI 38–68% |
| The drop exists even within the same group | "Up to 48 h": v2 0.368 → 0.212 on HI |
| Transactions outside attempts are caught poorly | Recall about 4%, while they make up 43% of positives on HI-Large, 84% on LI-Large |
| The 6-fold drop in AUPRC is not explained | The speed-of-laundering analysis measures only the 1% budget |
| Disturbed traffic in s2 and s4 | Share of new links 9–14% versus 3–5%; v2 outside the K3 range on 3/12 segments (0.20–0.29%) |
| Struct p-values anticonservative in the tail | 1.5–4 times above nominal at 1e-4 |

### 2.3 Verified external facts

**Conference** (official website, checked 2026-11-02):
- Deadline for the full paper **2026-12-15**, notification 2027-02-15, symposium 2027-03-17–20.
- **4–6 pages.** The paper now has **7, so it must be shortened by at least one page, even in the safe version.**
- **Symbols, special characters, footnotes and mathematics are not allowed in the title and abstract.** The current abstract has `$p$-values` and `$p$`, which must be fixed.
- Student section: student authors, confirmation of status after acceptance, oral presentation, no registration fee for the web proceedings.
- The IEEE Xplore proceedings are paid (400 KM, 300 KM for IEEE members) and require the paper in English. The organizers should be asked how this applies to student papers.

**Data:**

| Source | Status | Consequence |
|---|---|---|
| IEEE DataPort Upbit/Cryptopia | Requires a subscription and says "Files have not been uploaded" | **The previous plan is not feasible** |
| GitHub `BridgingNodesAndCommunityStructures` | Address lists for Cryptopia (8787 in `label.csv`), Alpha Homora, PlusToken; no transactions; the repository has no license | Labels exist, transactions need to be obtained |
| AWS Public Blockchain | Ethereum `transactions` per day, Parquet, no account needed (about 106 MB for 2019-01-20) | **The full stream can be downloaded for free** |
| Tide generator | Public code, MIT, `random_seed`, YAML for the speed of laundering | New datasets are possible |
| AMLGentex | Public code, works on our side, about 6–7 h per seed on the server | New datasets are possible, but slow |
| TransXion generator | Code exists, but requires an LLM and Git LFS | Not included in the plan |
| Elliptic2 | Labeled subgraphs, but time and amounts are categorical | Does not fit the detector input |
| Public IBM AMLworld generator | Not found | No new IBM datasets |

**Related work:**
- Non-parametric graph scan (Chen and Neill, KDD 2014) uses empirical p-values on connected subgraphs. It is the closest known framework to our second stage.
- Wang, Neill and Chen (2022) show that such statistics must be calibrated because of the maximization over many subgraphs.
- The truncated product method (Zaykin et al. 2002) is a natural statistic for p-values below a threshold.
- The search did not find an unsupervised AML paper that combines a threshold, cases and FDR, but that **is not proof that none exists**. Step E7 checks this.

**An open item from the paper is closed:** Tide PR-AUC 78.05 (LI) and 85.12 (HI) matches the numbers in the paper.

---

## 3. Rules we do not break

1. **Frozen stays frozen.** The tags `frozen-v1`, `frozen-v2`, `frozen-v3` are not moved. New code is on branch `v4`, in new files. Frozen modules only get optional flags whose off state gives identical output, which is checked by a test.
2. **Development only on validation periods.** All v4 development is done on the validation periods of already seen datasets, not on their test periods.
3. **The labels of the new datasets are sealed.** They are kept in a separate file and are read only by the final evaluation, which checks that the code matches the tag `frozen-v4`.
4. **One freeze.** There is no v5. A failure of v4 is published.
5. **Selection by a rule fixed in advance.** The gate criteria and the variant selection rule are written before the results.
6. **Everything after the freeze is exploratory** and is labeled as such.
7. **We report everything,** including deviations, in the deviation log.
8. **All numbers in the paper come from scripts,** none is copied by hand.
9. **No push of any kind until the very end** (the author's decision). At the end the author chooses what goes to GitHub at all. Local commits on `v4` are approved; the tags `paper-safe-1` and `frozen-v4` require separate approval.

---

## 4. Data roles

| Group | Datasets | Allowed | In the paper |
|---|---|---|---|
| **Development A** | HI/LI-Small, HI/LI-Medium, TransXion, SAML-D, Tide-HI/LI | Validation: labels allowed. Test: not for selection | "Seen" |
| **Development B** | HI/LI-Large s1–s6, AMLGentex s0, s1 | Same as A, need the server | "Seen" |
| **Controls** | ETH-Phishing, PaySim, Elliptic | Final reporting only | "Seen" |
| **Fresh (v4 test)** | See below | Only QC without labels until the freeze, labels once | **Main result** |

**Proposed fresh datasets** (the final list is locked in the pre-registration):

| Family | Dataset | Configuration | Why |
|---|---|---|---|
| Tide | T-HI-s201, T-LI-s201 | Reference, new seed | Clean replication |
| Tide | T-HI-slow-s202 | Delays in `patterns.yaml` and `hop_delay_hours` ×6 | Direct test of the speed of laundering on another generator |
| AMLGentex | A-s2, A-s3 | Same 100k configuration, new seeds, random order within a step (E1) | Replication, but the same generator as the seen ones |
| AMLGentex | A-slow-s4 | Same, with `burstiness_bias_alert: 0`, `mean_duration_alert: 60` | Without the burst signal that MIDAS uses |
| Real | ETH-Cryptopia | **Dropped 2026-11-03 (D4).** The list does not say who laundered money in the test period (E6, part 2) | No test on real laundering |
| Real (option) | ETH-PlusToken | **Dropped.** The repository has an empty folder, so there are no labels | |

Caveat for ETH: the labels are at account level and incomplete, and only native ETH is covered, without tokens.

---

## 5. Design of v4

**Status 2026-11-03:** the cases described in 5.1–5.5 were shut down at G1, and this description remains only as a record. The new form of v4 is chosen by the rule from 5.5 among the candidates from E10 and E11, and goes through gate N1–N4 (section 7).

### 5.1 Idea

```
First stage: wide net (v3)              Second stage: cases
all transactions → top ρ per day  →  linking via accounts → case statistic
                                                  ↓
                     same procedure on synthetic streams and on earlier real traffic
                                                  ↓
                                 case p-value → BH → cases for investigation
```

**Tier 1:** cases that BH lets through (for investigation). **Tier 2:** the rest of the net (enhanced monitoring). This way the author's two-stage idea is obtained without choosing between v2 and v3.

### 5.2 Specification

The values are initial. They change only through the selection in step 3.5.

| Step | Definition | Initial value |
|---|---|---|
| **A. Threshold** | `C_d` = top share ρ of the transactions of day d by score `S` | ρ = 1%, `S` = v3 |
| **B. Hubs** | An account with more than HUB distinct counterparties in the window does not link, but its transactions remain candidates | HUB = 50 (as in v3) |
| **C. Linking** | Connected components on accounts, in consecutive non-overlapping windows of length H days | H = 5 days, L1: shared account |
| **D. Statistic** | `T = Σ −log(u_i / ρ)`, where `u_i` is the rank within the day / the number of rows of the day | Truncated product on ranks |
| **E. Calibration** | `p_E` against M additional synthetic streams through steps A–D, `p_R` against cases from earlier windows without shared accounts, `p = max(p_E, p_R)` | M = 20, new seeds, existing `conformal_p` |
| **F. Alarms** | BH on cases across the test period | q = 0.1 |
| **G. Transaction ranking** | Candidates by case `p`, then `T`, then `S`; then the rest by `S` | For comparison with v2/v3 |

The additional M synthetic streams do not change the R = 20 reference, so the v2/v3 p-values remain frozen.

### 5.3 Why this can work

- **Slow speed of laundering:** the link via accounts does not depend on gaps of up to 48 h, but only on the window H.
- **BH power:** a rough illustration: with 10 million tests the first threshold is q/m = 1e-8, and with 20,000 cases 5e-6.
- **Drift:** within-day ranks do not depend on floods of small p-values (s2, s4), and the final statistic is recalibrated anyway. The first stage therefore does not have to be perfectly calibrated.
- **No loss of coverage:** the second stage only reorders the candidates, so R@1% stays approximately as in the first stage. The test is whether AUPRC and the top of the list increase.

### 5.4 Known design risks

| Risk | Why it is real | How we check it |
|---|---|---|
| Giant component | The mean degree is small (roughly 0.12 on HI-Medium), but hubs can join everything | G1(a), without labels |
| On Large the cases remain small | In the test we see only about 1.9 tx per attempt | E2, E3, validation on Large |
| Synthetic streams give different components than real ones | We have already seen the weakness of the null reference alone (v1) | Double calibration, A/A test, range on normal cases |
| Self-reference in `p_R` | A slow attempt would end up in its own reference | Non-overlapping windows, exclusion of cases with the same accounts |
| The first stage is blind | On AMLGentex the net contains almost no positives, so cases cannot help | E1, variant with a burst channel |
| Transactions outside attempts | They may not link to anything | E8 |
| p-values are not strictly valid | Exchangeability is not proven, nor is the condition for BH | A/A test, explicit caveat in the paper |

### 5.5 Variants for selection (factor by factor, not a full grid)

| Factor | Initial | Alternatives |
|---|---|---|
| Score `S` | v3 (Fisher) | Cauchy(p_v2, p_struct); the same with fan components in the v2 part (`dbl_fisher`); Cauchy with a burst channel (E1 justified it) |
| ρ | 1% | 0.5%, 2% |
| H | 5 days | 3, 7 (limited by the period length) |
| Linking | L1 | L2: time-ordered flow with a similar amount |
| Statistic | Ranks (truncated product) | Berk-Jones (share of candidates in the case activity, Chen and Neill 2014); `−log p` instead of the rank |
| Extension | None | Add transactions of accounts from strong cases up to ρ₂ = 10%, only if E8 justifies it |

**Selection rule (as in the v2 fix):** mean relative AUPRC on validation, with equal weight per family (IBM Small/Medium, IBM Large, TransXion, SAML-D, Tide, AMLGentex). A difference of up to 2% goes to the simpler variant.

### 5.6 Comparisons

| Label | Method | Purpose |
|---|---|---|
| B0 | v2 | Frozen baseline |
| B1 | v3 | First stage alone |
| B2 | Simple two-stage list: top K from v2 (K = 1000), then v3 | Whether cases add anything beyond merging lists |
| B3 | Best of MIDAS-R, FlowScope, Isolation Forest | External baseline |
| v4-flat | v4 with a flat null | Value of nesting |

---

## 6. Phases and steps

| Phase | Dates | Output |
|---|---|---|
| F0 Foundations | Nov 2-3 | Saved, documented, branch `v4` |
| F1 Safe version of the paper | Nov 3-9 | **6-page PDF, ready for submission** |
| F2 Experiments | Nov 3-15 | Answers to P2, prototype, **gate G1 (Nov 15)** |
| F3 Building v4 | Nov 16-24 | **Tag `frozen-v4`, gate G2** |
| F4 Fresh test | Nov 23-30 | Results, **gate G3 (Dec 1)** |
| F5 Final writing | Dec 1-14 | **Submission Dec 14, one day before the deadline** |
| F6 After submission | from Dec 15 | Repository release, if the author decides so |

### F0 Foundations (Nov 2-3)

- [x] **0.1 Approve the plan** and the decisions from section 11. Approved Nov 2.
- [ ] **0.2 Make a copy of the results** `results/v3/` and `results/exp_ensemble/` on an external disk or cloud. `results/` is in `.gitignore`, and the server has been cleaned, so this is currently the only copy.
- [x] **0.3 Create the branch `v4`** from `v3-evaluation` and run the existing tests to record the starting state. State: 11/11 tests pass.
- [x] **0.4 Write `docs/V3_EVALUATION.md`:** the v3 protocol, deviations (parallel lanes on the server, Python 3.11.16 versus 3.11.2, different hardware, scores for the paper's datasets taken over from the laptop), the full table for 25 datasets, diagnostics marked as exploratory.
- [x] **0.5 Save the scripts to the repo:** `diag_*.py` in `scripts/v3/exploratory/`, server scripts and package versions in `scripts/v3/server/`, with a check that there are no secrets.
- [x] **0.6 Extend `docs/PREREGISTRATION.md`:** v3 and v4 are new studies. A literal reading of the old rule 3 forbids everything after `frozen-v2`, so this is recorded as a deviation.
- [ ] **0.7 Postpone Windows Update** for the periods of overnight runs, because one run has already been interrupted that way.

**Done when:** the copy exists, tests pass, everything is committed after the author's permission.

### F1 Safe version of the paper (Nov 3-9)

The goal is that from Nov 9 there is a paper that can be submitted even if everything else fails. Order (decision of Nov 2): experiments have priority, the mechanical part goes right away, and the text on speed of laundering and the cut is written only once E2 and E3 arrive, so that it is not written twice.

- [~] **1.1 Compare with the template:** the template and the instructions have been reviewed. Applied in `main.tex`: the symposium header, the title page style and Letter format as in the template PDF (612×792), instead of A4. The template still carries the date for 2026, so check it again before submission. Since Letter is shorter than A4, the shortening will be more than one page.
- [x] **1.2 Generator for the table `table_replication.tex`** from `results/v3/eval/*.json`, by family: HI-Large, LI-Large, AMLGentex, with Medium as comparison. Done Nov 4: `scripts/v4/paper_summary.py` writes `docs/replication_summary.json`, and `paper/make_tables.py` writes `table_replication.tex` from it.
- [x] **1.3 Fill in the missing figures:** v2 calibration on AMLGentex from `scores_test.parquet`; v2 versus v2 flat (per sender, because `attempt` is not stored in the scores). Done Nov 4: `scripts/v4/paper_v2_flat.py`. Nested is above flat on 6/6 HI-Large (17% on average), 1/6 LI-Large and 2/2 AMLGentex (3%).
- [x] **1.4 New section "Check on new data":** table, interpretation, v3 as a pre-registered extension, diagnostics as exploratory. Done Nov 4. v2 has no frozen success criterion on new data, so the paper says exactly that, and the title does not claim a pre-registered replication.
- [x] **1.5 Correct outdated claims:** `main.tex:28-48` (abstract, without math and with Large results), `:42`, `:87`, `:548` (calibration), `:372-375` (baselines), `:535`, `:537-538` (AMLGentex and Large), `:550` (conclusion), K3 in the criteria table. Done Nov 4.
- [x] **1.6 Shorten to 6 pages** according to section 9. Done Nov 4. The typology, post-hoc and criteria tables and the method diagram were removed, and there are 20 references. The paper is exactly full, so every addition requires a cut.
- [x] **1.8 Independent review:** the PDF and the source results are checked for errors from scratch, without our conclusions. We check every figure with a script. Done Nov 4. Every finding was checked in the source before correction. Old errors found on that occasion: 19 times instead of 18 (LI-Medium), the explanation that v1 is better because of double calibration (actually because of the removed fan components, at least on Medium), "everything is causal" (scoring is retrospective), the fix rule "fixed in advance" (fixed after v1 failed, before the results of the fix).
- [ ] **1.9 Read the whole paper.** Mark everything that cannot be explained, and then we go through it.
- [ ] **1.10 (optional) Send this version to the professor** and ask for feedback.
- [ ] **1.11 Tag `paper-safe-1`** after the author's permission.

**Done when:** 6 pages, it compiles, abstract without math, all figures from scripts.

### F2 Experiments (Nov 3-15)

The rules for reading the results are written here, before the results. Everything is exploratory.

**E0. Validation scores and regression (C, laptop, about 4 h)**
- [x] Add an optional flag `--save-val` to `exp_ensemble.py`. Output goes to a separate folder `..._e0`; the frozen results are not touched.
- [x] Rerun v2 on the 8 datasets of Development A and save the validation scores (`scripts/v4/e0_val_scores.sh`). On the laptop: Tide-HI, Tide-LI, TransXion, HI-Small, LI-Small, SAML-D. The job was stopped on Nov 2 at about 17:13 because the laptop was running out of memory, so HI-Medium and LI-Medium were done on the server (`scripts/v4/server/lane2.sh`, finished Nov 3).
- [x] Run `scripts/v4/check_regression.py`. Passes on 6/6: Tide-HI and Tide-LI exactly identical, the others up to 0.30% AUPRC difference. Medium is compared via metrics (`scripts/v4/g1_report.py`) and passes: at most 0.34% (LI-Medium, validation), and on the test up to 0.005%.
- **Check (corrected before running, see appendix B):**
  - Tide-HI and Tide-LI: the primary score must be **identical** to the saved one.
  - The other 6: rows identical, and the relative AUPRC difference at most 2% on the test and on validation.
  - Anything else stops the work until the cause is found.

**E1. Audit of AMLGentex (C, laptop) — done on a small dataset, Nov 2**

Recall below random is suspicious, so it has to be explained before the paper reports it as a failure.
- [x] Generate the template configuration (smaller scale, same mechanism), 3 seeds, about 8 min per seed.
- [x] Check: are amounts preserved within an attempt (`mean_amount_sar` looks independent)? Does the scheduling of transactions within a daily step in `adapters.amlgentex()` break the causal order? What fills the top 1%? How much comes from the burst signal (`burstiness_bias_alert: 10`)?
- [x] Run the same dataset in two versions, differing only in the order within the daily step (`scripts/v4/e1_amlgentex.sh`). From the generator code: laundering transactions are written after all normal ones in the step, and the adapter spreads them through the day in that order.
- **Reading (recorded before the results):**
  - If MIDAS-R AUPRC drops by at least 50% with random order: MIDAS's win on AMLGentex is largely a consequence of the adapter. The frozen result stays as it is with an explicit note, and the fresh datasets use random order.
  - If v2 recall stays below random also with random order: the cause is in the generator, and the composition of the top 1% and the preservation of amounts explain why. The paper states this as a limitation of the method, and the burst channel enters the variants only if it has signal also with random order.
- **Result (3 seeds, 10,000 accounts, 159–191 positives in the test, `docs/V3_EVALUATION.md`):**
  - **The adapter caused leakage:** 94–100% of positives are in the last hour of the day, and 3.4% of normal ones. With random order both are about 4%.
  - **MIDAS-R drops 33–59% (average 46%), Isolation Forest 49–63%, and v2 does not change.** The 50% threshold is not reached on average, so MIDAS's win is **partially** an artifact. With random order MIDAS is still about 1.6 times above v2, which is still much less than the 4–5 times from v3. This has not been measured on 100k accounts; we do that in round 2.
  - **v2 recall stays at 0–0.6%, so that weakness is real.** 84–87% of the top 1% is the normal model `mutual` (a loan repaid in exactly the same amount), although that is 8.3–8.7% of the traffic. Laundering transaction amounts are not entirely random: 19–22% are close to some inflow, versus 4–5% for normal ones, but exact repayments push them down.
  - **The laundering signal is elsewhere:** raw `fan_in` gives AUPRC 0.034–0.064, and `s_local_novel` 0.015–0.027, versus 0.010–0.015 for v2 (random 0.005–0.007).
- **Consequences:** (1) fresh AMLGentex datasets use random order; (2) the burst channel and the variant with fan components enter the variants (section 5.5); (3) `V3_EVALUATION.md` and the paper state the leakage as a limitation of the frozen result.

**E2. Intervention on speed of laundering (C, laptop)**

So far we have only compared groups. This directly changes the speed of laundering and leaves the traffic the same.
- [x] Script `scripts/v4/exp_stretch.py`: for attempt transactions `t' = t0 + f·(t − t0)`. A row that passes the end of the test period wraps around to the beginning (`t' mod E`), as if it belonged to an attempt started before the data. This keeps the same number and density of positives, as on Large, where attempts start as often as on Medium (measured 171 versus 172 per day). Dropping rows, as was first written, would change the frequency of positives.
- [x] HI-Small and LI-Small, f ∈ {1, 2, 4, 6}: finished Nov 2. HI-Medium and LI-Medium, f ∈ {1, 6}: finished Nov 3 on the server (`lane2.sh`).
- **Check:**
  - f = 1 must give the same v2 score as E0.
  - At f = 6 HI-Medium must resemble HI-Large in what the test sees (about 1.9 tx per attempt). If it does not, the intervention does not reproduce Large, and this is stated.
- **Reading, D = v2 lift (f=1) / v2 lift (f=6):**

  | D | Conclusion |
  |---|---|
  | ≥ 3 | Speed of laundering is a strong cause of the drop |
  | 1.5–3 | Partial cause |
  | < 1.5 | Speed of laundering is not the main cause |

  We compute the same for v3 and v4. The result is also a candidate for the most important figure of the paper.
- **Result on the Small datasets (Nov 2, test, v2 lift):** HI-Small f = 2, 4, 6 gives D = 1.6, 2.1, 2.2. LI-Small gives D = 1.7, 2.3, 4.6. The increase is almost monotonic, and f = 1 gives exactly the same scores as E0. On v3, D is smaller (2.0 and 2.8). Since the drop from Medium to Large is 6.7 times (HI) and 9.1 times (LI), speed of laundering is real, but not the whole cause.
- **Result on Medium (Nov 3, test, v2 lift):** HI-Medium 91.7 → 33.3, D = 2.76, by the rule a partial cause, close to the threshold for strong. LI-Medium 62.6 → 13.9, D = 4.50, strong cause. v3 is not more robust: D = 2.75 and 3.67, and the lift at f = 6 is 32.8 and 8.5. v3 keeps an advantage only in R@1% (0.223 versus 0.179 and 0.097 versus 0.086).
- **Checks:** f = 1 gives the same AUPRC as E0 to 5 decimals. The condition that f = 6 resembles Large is not entirely met: the test sees 2.73 and 2.78 tx per attempt, and the Large segments about 1.9. The intervention therefore probably slows down less than Large is slow, so D is more likely underestimated than overestimated. There are 12% (HI) and 5% (LI) fewer positives in the test, because some stretched rows fall into earlier periods.

**E3. Large without segmentation (I launches, server, round 1) — launched Nov 2 at 15:42**

Question: how much of the drop comes from the cut into blocks? On the server the memory limit that required segments no longer applies.
- [x] HI-Large and LI-Large whole, v2 and struct (metis), `scripts/v4/server/lane1.sh`. The estimate was up to about 150 GB and 6–8 h per split. Actual: about 3 h per split (derived from the logs, because steps wait on a shared lock), and the machine at most 89 GB.
- [x] (E3b) Whole HI-Large with attempts sped up 6 times (f = 1/6), v2 only. This is the exact opposite of E2, and not possible on segments, because a segment sees only a piece of an attempt. The original proposal with s3 and s5 is therefore dropped. If the lift approaches HI-Medium (92), speed of laundering is the main cause.
- **Reading:** we compare with the average of s5 and s6, which overlap in time with the test of the whole split. If the lift is at least 2 times larger, the cut is an important cause. Otherwise it is not.
- **Result by the rule (Nov 3, test, days 67–95, v2 lift):** HI-Large 22.03 versus 13.58 (1.62 times, threshold 27.2), LI-Large 8.83 versus 8.03 (1.10 times, threshold 16.1). **The cut is not an important cause.** The drop from Medium remains even without the cut: 92 → 22 (4.2 times) and 63 → 8.8 (7.1 times). v3 is here too weaker than v2 in AUPRC (lift 20.2 and 5.1), and better in R@1% (0.199 versus 0.166 and 0.091 versus 0.077). Calibration on the whole split: 0.094% and 0.100% of unlabeled rows have p ≤ 0.001, within the K3 range, while 3 of 12 segments were outside it.
- **Caveat:** s5 and s6 cover only 10 of 29 test days, so the comparison mixes the cut and the period. `scripts/v4/e3_paired.py` (exploratory, written after reading the rule, does not change the rule's outcome) compares the same rows.
- **Same rows (Nov 3, test):** on s5 and s6 the whole split gives lift 24.24 and 17.07 versus 16.71 and 10.46 on HI-Large (1.52 times), and 15.08 and 5.37 versus 11.60 and 4.46 on LI-Large (1.27 times). R@1% rises from 0.130 and 0.113 to 0.173 and 0.161 (HI), and from 0.071 and 0.065 to 0.082 and 0.076 (LI). The rule's outcome stands: the cut costs something, but it is not the main cause. Lift per day also varies strongly on the whole split (HI 12–35, LI 3–24), so a good part of the difference between segments is a real difference between periods.
- **Second part of K3 (alarms):** BH q = 0.1 on the whole split gives on HI-Large 30 alarms, 26 correct (13% false, passes), and on LI-Large 18 alarms, 5 correct (72% false, does not pass the 15% threshold). The range for p ≤ 0.001 is good, but in the very tail of LI-Large calibration still does not hold.
- **Result of E3b (Nov 3):** speeding up 6 times raises the HI-Large lift on the test from 22.0 to 58.2 (2.64 times) and P@1000 from 0.754 to 0.958, and R@1% only from 0.166 to 0.182. The rule has no numeric threshold: this is 52% of the gap to HI-Medium (68% on a logarithmic scale). On validation, which I looked at after the test, so this is exploratory: 25.0 → 77.5 versus 87.6 on HI-Medium (84% and 90%, respectively). The test/validation difference probably comes from composition: after speeding up, only 44% of positives in the test belong to attempts, versus 60% on validation and 63% on the HI-Medium test. Duration after speeding up is as on Medium (median 0.96 versus 1.20 days).
- **Answer to P2:** speed of laundering is the largest cause found. On HI it is visible in both directions: slowing Medium 2.76 times, speeding up Large 2.64 times (test) and 3.10 times (validation), with a total drop of 4.2 times (test) and 3.5 times (validation). The cut gives another 1.3–1.6 times. Dataset size is not needed as an explanation, at least on validation: 50 million rows give almost the same lift as 8 million. LI-Large was not sped up, so for LI we only have E2.

**E4. Stability across seeds (C, laptop, about 1 h)**
- [x] v2 on HI-Small, LI-Small and TransXion, 2 additional seeds each for regions and the ensemble.
- **Reading:** an AUPRC change below 10% means that K4, which is now "not assessable", gets an exploratory answer.
- **Result (Nov 3, test, largest AUPRC change):** HI-Small 0.4%, LI-Small 2.1%, TransXion 6.6% (region seed). Everything is below 10%, so K4 gets an exploratory answer: v2 is stable across seeds on these 3 datasets.

**E5. Prototype of cases (C, laptop, 2–3 days)**
- [x] `src/nna/scoring/cases.py` and tests. Without calibration: cases are ranked by `T`.
- [x] Run on the Development A validation and on the stretched HI-Small (f = 6). Compute the G1 criteria. **Result (Nov 3):** G1 does not pass, see section 7.

**E6. Feasibility of fresh data, without labels (C, I as needed, by Nov 13)**
- [ ] Tide: install, reproduce the reference dataset (seed 42), measure the time, see whether attempt ids come out in `generated_patterns.json`, find the speed-of-laundering parameters. License: MIT.
- [ ] AMLGentex: confirm the parameters for `A-slow`.
- [x] ETH-Cryptopia, part 1: hack date confirmed (Jan 13, 2019, Elementus and others), one day downloaded without an account (538,000 transactions, 106 MB), 40% have amount > 0, which is about 21 million rows for 100 days.
- [x] ETH-Cryptopia, part 2: adapter and a check on the server of how active the labeled addresses are by day (only the number of transactions per day, without any detector). If the activity is almost entirely outside the test period, the dataset is changed or dropped, which is recorded before freezing.
- **Result of part 2 (Nov 3, counting only, no detector; `scripts/v4/e6_eth_structure.py`, each row counted once):** 100 days, 25.84 million rows, 8,787 addresses, 81,139 rows touch labeled addresses. The literal rule passes, because 95.8% of those rows are from the day of the hack. But:
  - **One wallet carries almost everything:** address `0xc8b75986…` receives 76,082 rows from 75,689 different senders over Jan 13-15, 28,774 ETH in total, and forwards everything in 8 rows. That is 93.8% of all rows touching labels. It looks like the theft itself, collecting from drained wallets, not laundering.
  - **The rest does not change:** without that wallet, 48.8 rows per day before the hack, 56 during the first 5 days and 54 after (18.1 and 24.1 per 100,000 rows before and after).
  - **Most addresses are not in the window:** 734 of 8,787 (8.4%) are active, 362 (4.1%) from the day of the hack on, and 170 of those 362 were active before the hack as well. A typical active address has 2 rows in the test (median).
  - **The second theft is not in the labels:** on Jan 28 address `0x3b46c790…` receives 1,675.89 ETH from 17,275 senders, which matches the reports (1,675 ETH, 17,000 accounts), and that address is not on the list.
  - **No temporal link:** a scan of every 7th day from July 2017 to the end of 2020 (183 days, no errors, `scripts/v4/e6_eth_scan.py`) shows activity throughout the whole period: 3.5 rows per 100,000 in mid-2017, 12–17 in 2018, a peak of 85 in the last quarter of 2019, 23 at the end of 2020. At least 494 of 2,495 seen addresses are active before the hack. The weekly sample skips Jan 14 and 15.
  - **The list is not explained:** the repository does not say how it was made.
- **Recommendation for D4:** ETH-Cryptopia does not enter the families. The list does not say who laundered money in the test period, and shifting the window toward label activity would be selection by labels, without any ground truth about that period. According to appendix A, both remaining families are then required, and P5 remains unanswered, with an explicit caveat in the paper.
- [ ] ETH-Cryptopia, part 3: terms of use of the AWS data, source and license of the labels (`GoodmorningChris`, no license in the repository). Citation: T. Cao, IEEE DataPort, DOI 10.21227/54p6-7s10. Dropped if D4 is no.
- **Reading:** ETH enters the plan only if everything is ready by Nov 13. The time frame is 2 days of work. Otherwise it goes without real data, with an explicit caveat.

**E7. Related work (C, in parallel)**
- [x] Read Chen and Neill 2014: two-step empirical p-values, the Berk-Jones statistic, greedy expansion of a connected subgraph. They do not assess significance with a randomization test, as first assumed. Two differences from us: they search for the best subgraph by maximization, while we take ready-made components; and they have no reference from synthetic flows. Berk-Jones was added to the variants (recorded before any case result).
- [ ] Read Wang et al. 2022, Zaykin et al. 2002. Dropped if cases do not come back, because both concern them.
- [~] Targeted search: unsupervised AML at the level of subgraphs or cases, FDR for groups and clusters. Nothing identical found so far. Closest: FlowScope (dense flows, already a baseline), RADIO (DASFAA 2025, RL over subgraphs, no FDR), Graph Feature Preprocessor (supervised), Elliptic2 (supervised subgraph classification).
- **Reading:** if the same thing already exists, we change the contribution claim, and possibly the design, before G1.

**E8. Transactions outside attempts (C, laptop, half a day)**
- [x] On Small/Medium validation: what share touches an account that has an attempt transaction in the same period? What share ends up in the same case with them?
- **Reading:** if at least 50% touch such an account, the "Extension" variant enters the selection. Otherwise it is dropped.
- **Result (Nov 3):** HI-Small 0.3%, LI-Small 0.0%, stretched HI-Small 0.9%, HI-Medium 1.7%, LI-Medium 0.3%. These transactions almost never share an account with attempts, so **"Extension" is dropped**. They make up 35–38% of positives on HI and 70–77% on LI.

**E9. Reproducibility across machines — done Nov 2**
- [x] HI-Small v2 on the server, compared with the laptop. This is the real test we did not have, because for the paper's datasets the server got copies.
- **Result:** v2 passes. Rows are identical, 99.95% of scores are identical, the largest difference is 2.6e-6, and AUPRC is the same to 6 decimals (0.118665).
- **Found along the way:** `p_struct` from v3 is not deterministic even on the same machine (0.1% identical rows, difference up to 0.004, up to 2 times in the tail), although the raw structural score is identical. The cause is `scripts/v3/run_struct.py:77`: a random mask over rows whose order depends on the polars group-by. v3 AUPRC on HI-Small shifts 0.0956 → 0.0930, and R@1% stays the same. Differences of a few percent in v3 AUPRC should therefore not be read as real.
- **Reading:** the paper may claim reproducibility of v2 at this scope (one dataset, two machines), but not for `p_struct`. **Code for v4 must sort rows before such sampling**, and this goes into step 3.1.

**E10. Fusion of channel rank lists (C, laptop) — added Nov 2, after the E5 results**

Added when it became clear that criterion G1(b) cannot pass, so this is a new hypothesis, not part of the original plan. Exploratory, on validation only, and the list of methods was fixed in `scripts/v4/e10_fusion.py` before the first run.
- **Why:** post-hoc analyses and E1 show that each generator shows laundering in a different channel, and that Fisher dilutes a strong channel. Rank fusion (RRF) rewards rows high in several lists, and does not require the evidence to coincide everywhere. The author's two-tier list is a special case of merging two lists.
- [~] Run on all 8 datasets of Development A (finished Nov 3), then on Large and AMLGentex in round 2.
- [x] Addition: the same methods on HI-Small-f6 and LI-Small-f6, with channels from `exp_nested --lean`. The list of methods does not change. **Result (Nov 3):** `rrf_core` barely changes AUPRC versus v2 (0.0499 versus 0.0479 and 0.0072 versus 0.0073), and raises R@1% from 0.181 to 0.310 and from 0.110 to 0.193. So fusion does not fix speed of laundering in AUPRC, but gives breadth.
- **Result on 8 datasets (Nov 3, validation):** the rule picks `rrf_core` (average relative AUPRC 0.733), ahead of `rrf_fans` (0.710) and v2 (0.523). Versus v2, AUPRC is better on 4 of 8: LI-Small 0.031 versus 0.024, TransXion 0.022 versus 0.010, SAML-D 0.091 versus 0.025, Tide-LI 0.033 versus 0.026. It is worse on HI-Medium 0.096 versus 0.116 (−17%), LI-Medium 0.026 versus 0.033 (−22%), HI-Small and Tide-HI by −3% each. R@1% is better on 6 of 8 (e.g., HI-Medium 0.363 versus 0.258), and the top of the list is worse on all IBM datasets except LI-Small (P@100 on HI-Medium 0.75 versus 0.98). So it gives breadth, and loses at the top of the list where v2 is already good. `tier_1000` is the best on IBM (relative 0.90), but almost useless on TransXion and SAML-D.
- **Not yet measured:** stretched datasets, Large, AMLGentex and the calibrated version (RRF does not give a p-value).

**E11. Longer window (C, laptop for the pilot) — added Nov 3, after E2 and E3b**

A new hypothesis after seen results. Exploratory, validation only. The rule was recorded and committed before the first run.
- **Why:** `cons` and `chain` look for an earlier transaction only in the preceding 48 h, and attempts on Large last 6 times longer. If that is the mechanism, a longer window is a single parameter value, with no new code and no new calibration. I have already seen that raw `cons` on Small validation rises from 48 to 72 h (HI 0.053 → 0.076, LI 0.012 → 0.029, from the old K4 checks), and that is part of the motivation. v2 with a longer window has not been measured, nor has any other window on the stretched datasets.
- [x] Pilot: v2 (metis, R = 20, without fan components) with `--window-hours` 96 and 288 on HI-Small-f6, LI-Small-f6, HI-Small, LI-Small (`scripts/v4/e11_window.sh`, output in `..._w96` and `..._w288`). 288 = 6 × 48, the same factor as the speed of laundering.
- **Reading, AUPRC of the primary score on validation:** a window passes the pilot if it is at least 1.25 times above 48 h on both stretched datasets. If none passes, E11 stops. A drop on the ordinary datasets is reported, and the rule from 5.5 decides in the end. The share of p ≤ 0.001 on unlabeled validation rows is also reported.
- **Pilot result (Nov 3, validation, AUPRC):** both windows pass the rule.

  | Dataset | 48 h | 96 h | 288 h |
  |---|---|---|---|
  | HI-Small-f6 | 0.0479 | 0.0763 (1.59 times) | 0.0879 (1.83 times) |
  | LI-Small-f6 | 0.0073 | 0.0187 (2.58 times) | 0.0206 (2.83 times) |
  | HI-Small | 0.1080 | 0.1440 (1.33 times) | 0.1296 (1.20 times) |
  | LI-Small | 0.0243 | 0.0467 (1.92 times) | 0.0392 (1.61 times) |

  R@1% and P@100 rise relative to 48 h on all 4 datasets and with both windows. The share of p ≤ 0.001 on unlabeled rows is 0.05–0.07%, similar to 48 h (0.07%). **The best window grows with the duration of attempts:** 96 h is better at ordinary speed of laundering, and 288 h at slow. In addition, with 96 h R@1% is higher than with 288 h on all 4 datasets.
- **Cost:** `cons` also flags an inflow when a matching outflow comes along, so an alarm can be delayed by up to the window length, 4 or 12 days instead of 2. This must be stated in the paper.
- **Caveat:** this is only the IBM generator, one period per dataset, on datasets we have already seen. The 48 h window was frozen in v2 after K4 checks only up to 72 h, so this result does not change the frozen figures.
- [~] Round 2, recorded before any window result outside these 4 datasets. Windows 96, 288 and 672 h on all 6 families (`scripts/v4/server/lane4.sh`, `scripts/v4/e11_round2.sh`). 672 h is the median attempt duration on Large. Because of the trade-off between speeds of laundering, two candidates that combine two windows are added, `v2multi_96_288` and `v2multi_96_672`: RRF over v2 lists with those two windows (`scripts/v4/e11_rows.py`), with no new runs. The gate is read with the script `scripts/v4/n_gate.py`.

**Gate G1, Nov 15:** section 7.

### F3 Building v4 (Nov 16-24)

**Canceled Nov 4: gate N1–N4 did not pass, no freezing and no `frozen-v4`.** The steps remain only as a record.

Starts only if gate N1–N4 passes (section 7). Steps 3.1 and 3.2 refer to the selected method: v2 with a longer window does not require new calibration, only the A/A test and the determinism test, while fusion requires both.

- [ ] **3.1 Calibration of cases:** additional M flows, steps A–E, exclusion of overlaps in `p_R`, unit tests, deterministic selection of the calibration sample (finding E9) and a test that two consecutive runs give identical output.
- [ ] **3.2 A/A test:** a synthetic flow is treated as observed, and the others as references. Required: share of `p ≤ α` in [0.5α; 2α] for α ∈ {0.1; 0.01; 0.001} and BH with no or very few alarms.
- [~] **3.3 Server, round 2:** moved forward, because gate N1–N4 depends on it. Medium, stretched Medium, whole Large and AMLGentex s0, s1 (`scripts/v4/server/lane4.sh`, generation about 7 h per seed), and the other datasets on the laptop (`scripts/v4/e11_round2.sh`).
- [ ] **3.4 Generation of fresh datasets may begin** (labels sealed, configurations already fixed), to reduce risk.
- [ ] **New, Nov 4: check of scoring at arrival, before freezing.** The inflow and chain score arrives later, so the result measures a retrospective review, not an alarm at the moment of arrival, whereas MIDAS-R scores at arrival. With a 28-day window the delay is up to 28 days. Exploratory, on validation: the same score without later inheritance, with a flag whose off state gives identical output. The output is what part of the longer window's gain already exists at arrival, and that goes into the paper. It does not change gate N1–N4. If the gate fails, there is no freezing, and so no such check; the limitation of retrospective scoring remains in the paper. **Canceled Nov 4.**
- [ ] **3.5 Selection of the variant** by the rule from 5.5, on validation only. The output is a table and one selected variant.
- [ ] **3.6 Evaluation script `scripts/v4/evaluate_v4.py`:** dry run on seen datasets, tag check, sealed labels.
- [ ] **3.7 `docs/PREREGISTRATION_v4.md`** according to appendix A.
- [ ] **3.8 Read and approve the pre-registration.** Before that, we go through every criterion together.
- [ ] **3.9 Approve the commit and the tag `frozen-v4`.** The deadline is **Tuesday, Nov 24.** Send the tag hash to someone by e-mail or timestamp it, as external evidence without releasing the repository.

**Gate G2:** section 7.

### F4 Fresh test (Nov 23-30)

**Canceled Nov 4:** without a frozen method there is no fresh test. Of this phase only the server cleanup from step 4.7 remains.

- [ ] **4.1 Prepare the server:** new `~/nna_v4/`, the same way of working as for v3.
- [ ] **4.2 Generation and download:** AMLGentex (in parallel, about 7 h), Tide, ETH.
- [ ] **4.3 QC without labels:** number of rows, time span, new accounts, errors. Decisions are recorded before evaluation.
- [ ] **4.4 Run v2, v3, v4, v4-flat and the baselines** on all fresh datasets.
- [ ] **4.5 Run the final evaluation once,** with `--final` and the tag `frozen-v4`.
- [ ] **4.6 Bring back the results** and verify with checksums, as for v3.
- [x] **4.7 Clean the server** after verification, only after confirming that everything has arrived. Done Nov 4: 16 result files have identical checksums, `~/nna_v4` was deleted (usage from 248 GB to 89 GB), and locally `~/nna_v4_stage` was deleted as well.

**Gate G3, Dec 1:** section 7.

### F5 Final writing (Dec 1-14)

- [ ] **5.1 Dec 1-2.** Summary of results and choice of the paper variant (section 8). Decision.
- [ ] **5.2 Dec 2-6.** Text, tables and figures from scripts. If v4 did not succeed, the safe version gets E2, E3 and a short negative result for v4.
- [ ] **5.3 Dec 7.** Independent review from scratch, without our conclusions, then a check of the figures.
- [ ] **5.4 Dec 8-10.** Reading and questions. Preparation so that every part can be explained. Possibly the professor.
- [ ] **5.5 Dec 11-12.** Corrections, check against the instructions for student papers, PDF.
- [ ] **5.6 Dec 13.** Reserve.
- [ ] **5.7 Dec 14. Submission.** We take the Dec 15 deadline as hard. Earlier editions have sometimes extended the deadline, but we do not count on it.

### F6 After submission

- [ ] **6.1** Repository release, only if and when the author decides. The author first chooses what goes public at all (e.g., this plan and internal notes need not). Then a check for secrets, commit history, README, data licenses, archive with DOI.
- [ ] **6.2** Update the paper if there are reviewer comments.
- [ ] **6.3** Confirmation of student status and registration after acceptance.

---

## 7. Gates

The criteria were written before the results. If we want to change them, we do so before seeing the data they refer to, and we record it in the log.

### G1, Nov 15: do we continue with v4?

Measured on the **validation** split of HI-Small, LI-Small, HI-Medium, LI-Medium, with a check on TransXion, SAML-D, Tide and stretched HI-Small.

| # | Criterion | Threshold |
|---|---|---|
| a | Without labels: largest component | ≤ 10% of candidates on all 4 IBM datasets |
| b | Concentration: precision of candidates in components of size ≥ 3 | ≥ 2 times above the precision of the whole candidate list on ≥ 3/4 IBM datasets |
| c | Ranking: AUPRC of the reordered list | ≥ max(v2, v3) on ≥ 3/4 IBM datasets and ≥ B2 on ≥ 3/4 |
| d | Review: attempts uncovered in the first 100 cases | ≥ those in the same number of transactions from the top of v2 and v3, on ≥ 3/4 |
| e | Slow speed: the same ranking on stretched HI-Small (f = 6) | ≥ max(v2, v3) |
| f | No harm outside IBM | Loses no more than 10% relative to v3 on TransXion, SAML-D, Tide-HI and Tide-LI |

| Outcome | Decision |
|---|---|
| Everything passes | We go to F3 |
| a and b pass, but c–f do not | **One** additional iteration until Nov 18 (L2, Cauchy, Berk-Jones), then G1 again. The freeze deadline does not move |
| a or b does not pass | **v4 is shut down** in this form. Safe version plus E1–E4, and optionally E9 |

**Outcome (Nov 3, `scripts/v4/g1_report.py`, validation, thresholds not changed):**

| # | HI-Small | LI-Small | HI-Medium | LI-Medium | Verdict |
|---|---|---|---|---|---|
| a. Largest component | 0.92% | 0.50% | 1.83% | 0.16% | Passes |
| b. Concentration ratio | 1.05 | 0.97 | 1.24 | 1.09 | **Does not pass, 0/4** |
| c. AUPRC cases / v2 / v3 / B2 | 0.053 / 0.108 / 0.085 / 0.125 | 0.008 / 0.024 / 0.019 / 0.027 | 0.049 / 0.116 / 0.089 / 0.132 | 0.004 / 0.033 / 0.013 / 0.034 | Does not pass, 0/4 |
| d. Attempts, cases / v2 / v3 | 48 / 68 / 91 | 15 / 30 / 31 | 282 / 412 / 522 | 8 / 60 / 57 | Does not pass, 0/4 |

e. Stretched HI-Small: cases 0.027, v2 0.048, does not pass. f. Relative to v3: TransXion +9%, SAML-D −18%, Tide-HI −26%, Tide-LI −29%, does not pass.

**By the table, v4 is shut down in this form.** Because of (b) there is no additional iteration.

**New form (D8, approved by the author on Nov 3).** Recorded on Nov 3, before the E11 pilot and before any fusion results on the stretched datasets, Large and AMLGentex. Everything stays on validation, and the freeze and the fresh test remain the only evidence.

| # | Criterion | Threshold |
|---|---|---|
| N1 | Selection | Rule from 5.5, 6 families. Candidates: methods from E10, v2 with the window that passes E11, `rrf_core` with that window, and the combination of two windows (`v2multi`, added after the pilot). A difference of up to 2% goes to the simpler one, in the order in `n_gate.py`: one window, two windows, two lists, fusions |
| N2 | Overall | Mean relative AUPRC of the selected method ≥ 1.1 × the same for v2 |
| N3 | Slow speed | AUPRC ≥ v2 on ≥ 3/4 stretched datasets (HI/LI-Small-f6, HI/LI-Medium-f6) |
| N4 | Fresh families | On Tide and on AMLGentex the selected method loses no more than 10% relative to v2, per family |

**Reading on 2026-11-04: the gate does NOT pass, the outcome is D.** The rule selected `rrf_fans` (0.632 versus 0.475 for v2, N2 yes, 1.33×). N3 does not pass (2/4: 1.16, 1.88, 0.87, 0.57), and N4 does not pass on Tide (0.66; AMLGentex 1.27). None of the 20 candidates meets N2, N3 and N4 together, even without the selection rule. Details are in `docs/N_GATE_REPORT.md`, and the numbers in `docs/n_gate.json`.

If everything passes, we go to F3 with a calibrated version of the selected method, an A/A test and new hypotheses in appendix A. If not, the outcome is D from section 8. Large enters as a whole split (validation, days 38–66), not through 12 segments, because we already have those scores.

### G2, Nov 24: may we freeze?

Everything must be met:
- The A/A test passes on at least 4/5 development datasets. If it does not pass, we freeze **without an FDR claim**, and this is stated in the pre-registration.
- Tests pass, the dry run of the evaluation works, the labels are sealed.
- The fresh list and the configurations are locked.
- The author understands and approves the pre-registration.

**If not done by Nov 24:** we go without ETH and with fewer variants. **If not done by Nov 28:** v4 is shut down, because there is no time for a fair test and the writing.

### G3, Dec 1: what does the paper claim?

We read the result per family (Tide, AMLGentex, real): a family passes if the hypothesis holds on most of its datasets. The hypotheses are in appendix A. The decision is in section 8.

---

## 8. Decision tree for the paper

| Situation | Paper |
|---|---|
| **A.** H1 and H3 pass on both families, Tide and AMLGentex (ETH dropped out, D4) | **Main paper:** selected v4, v2 and v3 as motivation, replication and speed as the reason |
| **B.** Partial: e.g. only Tide | Safe version plus v4 as a promising but limited result, with exactly what passed |
| **C.** v4 does not pass | Safe version plus E1–E4 and a short negative result for v4 |
| **D. (outcome as of Nov 4)** v4 shut down at gate N1–N4 or G2 | Safe version plus E1–E4. Cases and the window are mentioned as a negative result, or as future work |

The claim "better than v2" may be made only for what passed on fresh data. Results on seen datasets go in as secondary and are labeled as such.

---

## 9. Plan for a 6-page paper

### 9.1 Safe version

| Section | Pages | Change |
|---|---|---|
| Abstract, introduction | 0.6 | Abstract without math, new message |
| Related work | 0.2 | Shortened |
| Method | 1.3 | Now about 1.7; condensed description, simpler or smaller figure |
| Protocol, data | 0.8 | More compact dataset table |
| Results on the datasets from the paper | 1.0 | The results table stays, shorter text |
| **Check on new data** | 0.9 | New: table by family, v3, calibration, diagnostics |
| Criteria, post-hoc | 0.4 | The criteria table becomes a sentence or a short table; post-hoc only the key findings |
| Discussion, conclusion | 0.4 | New message |
| References | 0.4 | About 30 → about 20 references |

**Candidates for removal:** Table III (typologies), most columns of Table IV, details on K5–K7, the part on Ethereum `pnew`.

### 9.2 Version with v4 (outcome A)

| Section | Pages |
|---|---|
| Abstract, introduction, related work | 0.7 |
| Method: nested null and calibration (condensed) | 0.8 |
| **Second stage: cases and their calibration** | 0.7 |
| Protocol and data | 0.6 |
| Replication of v2 and v3, speed (motivation) | 0.8 |
| **v4 results on fresh data** | 1.2 |
| Seen datasets, ablations, limitations | 0.5 |
| Conclusion, references | 0.6 |

### 9.3 Possible titles (decision at G3)

- Safe version: *Testing a Nested Null Model Detector for Money Laundering on New Data: A Pre-Registered Replication*
- v4: *From Transactions to Cases: Two-Stage Calibrated Detection of Money Laundering with Nested Null Models*

---

## 10. Computation and server

### 10.1 Measured costs

| Job | Machine | Time |
|---|---|---|
| v2, R=20, with calibration: HI-Small / LI-Small / TransXion | Laptop | about 8 / 9 / 11 min |
| v2, R=20, with calibration: Tide-HI / Tide-LI | Laptop | about 30 / 31 min |
| v2, R=20, with calibration: HI-Medium / LI-Medium | Laptop | about 39 / 38 min |
| Struct, R=20: HI-Small / HI-Medium | Server | 1.4 / 8.6 min |
| Large segment: v2 / struct / baselines | Server | about 25 / 9 / 18 min |
| Whole lane, 6 Large segments | Server | about 9.5 h |
| AMLGentex, generating one seed | Server | 6–7 h |

The laptop times are the intervals between the completions of the frozen runs. The first version of this table read `run.json`, which does not include calibration, so it was 3–4 times too low.

Laptop: 16 threads, WSL limited to 20 GB. Server: 48 threads, 251 GB. Peak machine memory in the parallel run for a segment was about 42 GB, of which about 17 GB was occupied even without us.

### 10.2 Server rounds

The way of working is the same: scripts and commands are prepared locally and run on the server with `$SRV`. Everything is in one folder, and cleanup comes only after the checksums are verified.

| Round | When | What | Estimate |
|---|---|---|---|
| **1 (exploratory)** | As soon as the author can, Nov 9–13 at the latest | Preparing Large; E3; E3b; E9; Ethereum flow and label activity (E6) | Up to 1 day |
| **1b (Medium)** | Right after the laptop interruption | E0, E2, E5, E10 on Medium; E4 | About 2–3 h |
| **2 (v4 development)** | From Nov 3, earlier than planned | E11 and E10: Medium, stretched Medium, whole Large, AMLGentex s0, s1 (`lane4.sh`) | About 1 day |
| **3 (fresh test)** | Nov 23–30 | Generation, v2, v3, v4, baselines, evaluation | 1–2 days |

The server can be kept between rounds or cleaned each time. **Proposal:** keep `~/nna_v4/` until the end of round 3, since that way everything is not downloaded again, then one full cleanup. We will know the estimates for Tide and ETH only after E6.

### 10.3 Needed

- Server access in three rounds and running the commands.
- A Kaggle token for Large. If the old one was revoked, a new one is needed, and it is again kept as a secret.
- No new accounts, if the AWS route works.

---

## 11. Open decisions

| # | Decision | Recommendation | By |
|---|---|---|---|
| D1 | Are the plan and the rules from section 3 approved? | **Approved on Nov 2** | |
| D2 | Commit locally on `v4` after each step, without pushing? | **Approved on Nov 2,** with no push at all until the very end. The tags `paper-safe-1` and `frozen-v4` require separate approval | |
| D3 | The server in these three rounds as well? | Yes, if it is still fine to use it | Nov 9 |
| D4 | ETH-Cryptopia with labels from a repository without a license, with citation? | **Decision Nov 3: it is not included.** The list does not say who laundered money in the test period | |
| D5 | Should the safe version be sent to the professor? | Yes, if that is still relevant | Nov 9 |
| D6 | IEEE Xplore or only the web proceedings? | Ask the organizers; decision only after acceptance | By 2027-02-15 |
| D8 | Do we try a new form of v4 (longer window or fusion), up to gate N1–N4 from section 7? | **Decision Nov 3: yes,** up to that gate | |

---

## 12. Risks

| Risk | Probability | Impact | What we do |
|---|---|---|---|
| G1 does not pass | Medium | v4 is shut down | The safe version already exists, E1–E4 remain useful |
| F3 delay | Medium | Less time for the test | Deadlines Nov 24 and Nov 28 in G2 |
| The A/A test does not pass | Medium | No FDR claim | v4 only as a ranking, explicitly in the pre-registration |
| ETH is not feasible | Medium | No real data | A caveat in the paper, no forced substitute |
| Laptop interruption | Medium | Lost time | Resumable steps, long jobs on the server |
| Server not available | Low | No Large and no fresh large datasets | Tide and the AMLGentex template on the laptop, narrower claims |
| Loss of results | Low | Recomputation | Step 0.2 |
| AMLGentex adapter bug | Low–medium | Changes the reading of part of the results | E1 before any claim |
| Similar work already exists | Low–medium | Changes the contribution claim | E7 before G1 |
| 6 pages are not enough | High | Not everything can be shown | Tables by family, details in the repository |
| Deviation from the rules under deadline pressure | Medium | Loss of credibility | Section 3, deviation log |

---

## 13. What we consciously do not do

| Idea | Why not now |
|---|---|
| GNN over calibrated components | Requires labels and a separate protocol |
| Supervised reference on the same split | Nice, but not essential; only if time remains |
| TransXion generator | Requires an LLM and Git LFS |
| Elliptic2 | Different task and categorized time |
| Upbit via IEEE DataPort | No files available |
| More than one freeze | Leads to tuning until a good result |
| Measuring throughput (K5) as a goal | Does not affect the scientific conclusions |

---

## 14. The first few days

| When | Decisions and reading | Development |
|---|---|---|
| Now | D1, D2 | Waits for decisions |
| Nov 2–3 | 0.2, 0.7 | 0.3–0.6; E0 in the background |
| Nov 3–5 | Nothing in particular | 1.1–1.5, E1 |
| Nov 5–7 | Reads the draft if time allows | 1.6–1.8, E2 on Small, E4 |
| Nov 7–9 | 1.9, D5 | Corrections, 1.11, E8 |
| Nov 9–13 | Round 1 on the server | E5, E6, E7 |
| Nov 15 | **Decision G1** | One-page report |

---

## Appendix A. Draft pre-registration of v4

**Inactive since Nov 4:** gate N1–N4 did not pass, so this draft is not used. It remains as a record.

The final values are entered in `docs/PREREGISTRATION_v4.md` before the `frozen-v4` tag.

**Statement of prior knowledge:** all 25 datasets have been seen, the fresh ones have not. Development was done only on validation, after the test results of v2/v3 were already known, which is stated explicitly.

**Primary score:** v4 with the selected variant (fixed at the freeze).

**Hypotheses on fresh datasets, 1000 replications, paired cluster bootstrap by attempt (by sender where there are no attempts, by account for ETH):**

| # | Hypothesis | Measure | Threshold |
|---|---|---|---|
| H1 | v4 > max(v2, v3) | AUPRC | Lower CI bound > 0 |
| H2 | v4 > B2 (simple two-stage list) | AUPRC | Lower CI bound > 0 |
| H3 | v4 > best baseline | AUPRC | Lower CI bound > 0 |
| H4 | R@1% of v4 is not lower than v3 | R@1% | Difference ≥ −1 p.p. |
| H5 | Calibration of cases | Share of normal cases with `p ≤ 0.01` | In [0.5%; 2%] |
| H6 | Case-level alarms | BH q = 0.1 | Share of false cases ≤ 15%, with at least one alarm on most datasets |
| H7 | Speed | AUPRC slow / reference on Tide and AMLGentex | v4 more stable than v2 (CI) |
| H8 | Nesting | v4 > v4-flat | Lower CI bound > 0, reported only |

A case is **correct** if at least 50% of its candidates are positive, and a **hit** if it has at least one positive; both are reported. The labels are not complete, so "false" is always an upper estimate.

**Decision:** outcome A if H1 and H3 pass on both families, Tide and AMLGentex (ETH dropped out, D4). H4–H8 describe what the success looks like, and do not decide on their own.

**Status Nov 3:** hypotheses H2, H5, H6, H8 and the definition of a case were written for cases. For the selected method they are rewritten in step 3.7, before the freeze and without looking at the fresh data.

**Secondary:** the same indicators on seen datasets, labeled as seen; ablations; the number of uncovered attempts per number of reviewed cases and transactions.

**Execution rules:** each fresh dataset once; an interruption due to a technical error is fixed without looking at the labels and is recorded; everything after that is exploratory.

---

## Appendix B. Deviation log

| Date | What | Why |
|---|---|---|
| 2026-11-02 | The E0 check was relaxed before running: identity is required only on Tide-HI and Tide-LI, and on the other 6 an AUPRC difference of up to 2%. | The simulator was changed on Oct 22 at 18:45 (commit 564f397: same distribution, different random numbers), and those 6 datasets were computed before that. The original sentence in the plan was wrong. |
| 2026-11-02 | E2: rows past the end wrap around to the beginning instead of being dropped; D is computed on lift instead of on AUPRC. Changed before any run of E2. | Dropping would change the frequency of positives and thus the AUPRC, so the test would not change only the speed. |
| 2026-11-03 | Added `e3_paired.py`, `e6_eth_structure.py`, `e6_eth_scan.py` (`scripts/v4/server/lane3.sh`). | Written after reading the E3 rule and the daily E6 counts. The outcome of the E3 rule does not change. E6 looks at the structure of the labels without a detector, which was the purpose of E6. We now know that the ETH-Cryptopia test contains a sudden inflow to a few addresses, so this knowledge explicitly does not enter the selection of the v4 method, which follows a fixed rule on validation. |
| 2026-11-03 | G1 does not pass. A new form of v4 with gate N1–N4 and experiment E11 were proposed. The G1 thresholds were not changed. | Cases fail on (b). The new hypotheses arose after seen results: E11 after E2 and E3b, which also read the test periods of already seen datasets, and after the raw components on Small validation. Only fresh data can confirm them. |
| 2026-11-03 | D4: ETH-Cryptopia is not included. D8: the new form of v4 goes up to gate N1–N4. | The author's decisions at G1. According to appendix A, both remaining families are now required. |
| 2026-11-03 | E11, round 2: a window of 672 h (28 days) was added. Large goes as a whole split instead of 12 segments. Round 2 was moved forward. `exp_nested.py` got an optional flag `--no-fans`. | 672 h is the median duration of attempts on Large (27–28 days), and 288 h covers only part. Recorded after the pilot on the Small datasets, and before any window result on Large, Medium, Tide, TransXion, SAML-D and AMLGentex. With the flag off, the output is the frozen one. |
| 2026-11-03 | E11, round 2: candidates `v2multi_96_288` and `v2multi_96_672` were added. | The pilot shows that 96 h is better at normal speed and 288 h at slow speed, and we do not choose the speed of the fresh datasets in advance. Added before any window result outside the 4 pilot datasets. More candidates mean more chances for a lucky hit on validation, and only the fresh test corrects that. |
| 2026-11-04 | F1: the method schematic and three tables were removed from the paper, and the title does not claim a pre-registered replication. A check of scoring on arrival was added. | The 6-page limit; an independent review showed that for v2 on new data no success criterion was frozen and that the scoring is retrospective. The frozen results do not change. |
| 2026-11-04 | Interim reading of gate N1–N4 after Tide, 5 of 6 families: `rrf_core` leads (0.605 versus 0.424 for v2), but N3 is 1/4. All candidates with a longer window or with two windows fail on the Tide part of N4 (ratio to v2 from 0.07 to 0.58). No candidate meets N2, N3 and the Tide part of N4 together. The thresholds and the rule do not change. | The formal reading waits for AMLGentex. It could be changed only by a situation in which `rrf_v2_v3` or `tier_10000` are nearly the best on AMLGentex while the leader is close to zero there, and N2 also requires v2 to be weak there. The expected outcome is D from section 8. |
| 2026-11-04 | Gate N1–N4 read with all 6 families: does not pass, outcome D. F3 and F4 are canceled, except for the server cleanup. | Thresholds were not changed, there are no new candidates. Choosing the window per dataset or a new candidate would be a new hypothesis after seen results. |
| 2026-11-05 to 2026-11-09 | Reopened with the author's explicit approval: the hypothesis that the window should follow the speed of laundering and one mix (RRF of the 48 h and 288 h detectors, 48 h expansion, `s_choice` and `chain`) fixed in `docs/PREREGISTRATION_TIDE.md` before reading the fresh Tide labels. | A new test on fresh data (round 3), not a rescue of v4 on seen data. All other fusions and windows remain exploratory. |
| 2026-11-08 | The server became unavailable during round 3; nothing was downloaded. Round 3 finished on the laptop (`scripts/v4/laptop_r3.sh`); the deviation was recorded before reading any fresh label. | The detector on IBM Medium gives the same metrics on both machines (AUPRC exactly the same on 4/4). |
| 2026-11-09 | Fresh Tide labels read once (`results/v4/tide_fresh/report.json`): P1–P4 hold on HI and LI. The mix was chosen as the final method of the paper. | The mix has no calibrated p-value; the claims about calibration and BH hold only for the 48 h detector. The results of the mix on seen datasets are exploratory. |
| 2026-11-09 to 2026-11-10 | Round 4 on the laptop (`scripts/v4/laptop_r4.sh`, `scripts/v4/mix_controls.py`): the mix on the control datasets and on AMLGentex 100k, regenerated with the same seeds and configuration. IBM Large was not evaluated for the mix (does not fit in the laptop's memory). | The regenerated 100k gives, to the last digit, the same detector metrics (48 h and 288 h) as round 2 on the server. The mix is weaker than the detector on AMLGentex (10k and 100k) and PaySim (interval below zero), and stronger on ETH-Phishing and marginally on Elliptic; MIDAS-R remains better on AMLGentex and PaySim. |
| 2026-11-03 | Corrected numbers in part 2 of E6: 81,694 → 81,139 rows, 95.3% → 95.8%, 10.3% → 8.4%. | The first script (`e6_eth_activity.py`) counts twice a row whose both ends are labeled and does not drop `from = to`. The conclusion does not change. |
| 2026-11-03 | The finding on calibration on the whole Large was supplemented. | The first version stated only the range for p ≤ 0.001. The second part of K3 (alarms) does not pass on LI-Large: 13 of 18 alarms are false. |
| 2026-11-02 | The Medium part of E0 and E2, as well as E4, moved from the laptop to the server. | The local jobs were stopped due to lack of memory (31 GB total, WSL up to 20 GB). The result does not change: E9 shows that v2 gives the same scores on both machines to the order of 1e-6. |
| 2026-11-02 | Added E10 (rank fusion of channels) and exploration of other case variants (`--first-stage`, Berk-Jones). | On HI-Small and LI-Small the concentration ratio is 1.05 and 0.97, so G1(b) cannot pass. Thresholds were not changed. These are new hypotheses after seen validation results and require a test on fresh data. |
| 2026-11-02 | Added variant `S` with fan components; the burst channel confirmed as a variant. | Result of E1 on AMLGentex (a seen family). Selection still goes only by the rule on validation, and the fresh AMLGentex datasets cannot confirm this independently of the other families. |
| 2026-11-02 | Rule 3 of the old stopping rule, taken literally, does not apply to the new studies. | Recorded in `docs/PREREGISTRATION.md` as a deviation. |

---

## Sources

- INFOTEH-JAHORINA 2027: https://infoteh.etf.ues.rs.ba/indexe.php (instructions `UputstvoStudentEng.docx`, `UputstvoEng.docx`)
- Tide: https://arxiv.org/abs/2603.01863, https://github.com/mntijn/Tide
- AMLGentex: https://github.com/aidotse/AMLGentex
- TransXion: https://arxiv.org/abs/2604.17420, https://github.com/chaos-max/TransXion
- IEEE DataPort: https://ieee-dataport.org/documents/bridging-nodes-and-community-structures-datasets
- Labels: https://github.com/GoodmorningChris/BridgingNodesAndCommunityStructures, https://github.com/forta-network/labelled-datasets
- Cryptopia, theft reports: https://financemagnates.com/cryptocurrency/news/16-million-in-eth-and-erd-20-coins-stollen-from-cryptopia-report, https://www.financemagnates.com/cryptocurrency/exchange/cryptopia-hacker-steals-another-175000-from-17000-users/ (the Elementus originals were not available on Nov 3)
- AWS Public Blockchain: https://registry.opendata.aws/aws-public-blockchain/
- Elliptic2: https://arxiv.org/abs/2404.19109
- Chen and Neill, KDD 2014: https://www.cs.nyu.edu/~neill/papers/kdd2014.pdf
- Wang, Neill, Chen 2022: https://arxiv.org/abs/2206.12786
- Zaykin et al. 2002: https://brcwebportal.cos.ncsu.edu/zaykin/some/TruncProdMethod.pdf
