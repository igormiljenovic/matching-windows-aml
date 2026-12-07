# matching-windows-aml

Code, pre-specified protocols and result summaries for the paper

> I. Miljenović, "Matching Windows and Laundering Delays in Unsupervised Transaction Ranking,"
> 26th International Symposium INFOTEH-JAHORINA, March 2027 (student paper).

Many unsupervised detectors of money laundering link an account's outgoing payment to an earlier incoming payment
within a fixed time window. The paper tests how the best window depends on how fast laundering moves. With the public
Tide generator, paired transaction streams were produced in which only the laundering delays were scaled sixfold
(three new generator seeds and two illicit ratios, under a protocol fixed before the data existed). A 48-hour window
ranked laundering better under normal delays and a 288-hour window after slowing, in every pair, and plain amount
matching showed the same reversal. A window much longer than the delays lost about 80% of the average precision, while
even a window matched to slow laundering recovered only a small part of it. Two window-based methods from the
literature (a FaSTMAN-style flow ranking and MonLAD-W), tested the same way on three further seeds, ranked laundering
close to chance and did not show the reversal.

The repository also contains the detector used in the paper: amount matching within a window, chains of matched hops,
and calibration against a nested null model of counterparty choice (`src/nna`).

## Repository layout

```
src/nna/          the detector and its parts
  data/           dataset adapters and registry (IBM AMLworld, SAML-D, TransXion, Tide, AMLGentex, PaySim,
                  Ethereum phishing, Elliptic); labels of new datasets are sealed in separate files
  partition/      METIS regions
  models/         nested null model of counterparty choice and its simulator
  scoring/        pass-through (amount matching), chains, Fisher combination, calibration, structural tests
  baselines/      MIDAS-R, FlowScope, amount-and-time matching, FaSTMAN-style flow ranking and MonLAD-W
                  (reimplemented from the papers)
  eval/           periods, metrics, cluster bootstrap
scripts/          stage 1 entry points (scripts/), stage 2 (scripts/v3/), development and stages 3-4 (scripts/v4/),
                  stage 5 feasibility check (scripts/v5/), stage 6 comparison methods (scripts/v6/); server/ folders hold the scripts used on a rented server
docs/             protocols, deviation logs, reports and the working plan (see below)
results/          summaries of the results the paper reports (JSON); raw scores are not included
paper/            scripts that generate the paper's tables and figure from results/ and docs/, and their output
pilot/            early structural pilot on development data
tests/            unit tests (pytest)
```

## How the work was done

The project ran in stages. Before each stage its success criteria were written down and committed, and the labels of
new data stayed sealed until the stage's evaluation. The commit history is the record of that order.

| Stage | Protocol | Fixed | Outcome |
|---|---|---|---|
| 1. Benchmark of the frozen detector | `docs/PREREGISTRATION.md` | commit `6bbae02` (2026-10-20); tags `frozen-v1`, `frozen-v2` | `docs/final_report_v2.md`, `docs/final_criteria_v2.json` |
| 2. Extended detector on new data | `docs/PREREGISTRATION.md` (v3 part) | tag `frozen-v3` (2026-10-30) | `docs/V3_EVALUATION.md` |
| Exploratory development | `docs/PLAN_v4.md` | 2026-11-02 | `docs/G1_REPORT.md`, `docs/N_GATE_REPORT.md` |
| 3. Fresh Tide data: window and speed | `docs/PREREGISTRATION_TIDE.md` | commit `6c53232` (2026-11-04) | `results/v4/tide_fresh/report.json` |
| 4. Replication on three new seeds | `docs/PREREGISTRATION_STAGE4.md` | commit `ef820f3` (2026-11-10) | `results/v4/stage4/` |
| 5. Feasibility of a multi-window detector | `docs/STAGE5_FEASIBILITY.md` | commit `bcc481a` (2026-11-12) | NO-GO, recorded in the same file |
| 6. Other window-based methods (FaSTMAN-style, MonLAD-W) | `docs/PREREGISTRATION_STAGE6.md` | commit `9fd5146` (2026-12-06) | results in the same file, `results/v6/` |

Deviations from a protocol are logged in the protocol file itself (and in appendix B of the plan), with the time they
were recorded relative to reading any label. Tag `paper2` marks the state of the repository when the paper was rewritten after stage 4.

Before publication the history was cleaned: local file paths and a personal name were masked and commit-message
trailers were removed. This changed every commit hash. Documents written during the work cite the original short
hashes; `docs/commit_map.tsv` maps each original hash to the one in this repository. The two gate reports were
written in Bosnian and are given in English translation, with the original text in the history. The working plan
(`docs/PLAN_v4.md`) is published only in its final version, translated into English and edited (internal coordination
notes removed); three commits that changed only the plan are therefore not part of this history. The LaTeX source and PDF of the
paper are not included yet; seven commits that changed only them are likewise left out.

## Reproducing the paper

Everything was run in WSL (Debian) on a laptop; IBM Large and parts of the development used a rented server.

```bash
bash scripts/setup_env.sh                 # virtualenv ~/venvs/nna
bash scripts/download_data.sh             # IBM AMLworld Small splits and Elliptic (Kaggle credentials needed)
bash scripts/download_benchmark.sh        # SAML-D, PaySim, Ethereum phishing, Tide, TransXion
bash scripts/run.sh scripts/prepare_benchmark.py
```

The paired Tide test (Section V of the paper, Table II, Fig. 1) needs the public Tide generator in `~/ext/Tide` with
its own virtualenv `~/venvs/tide`:

```bash
bash scripts/v4/tide_fresh.sh all                          # stage 3: seed 201, normal and slowed streams
bash scripts/v4/stage4_run.sh all                          # stage 4: seeds 202-204; generate, seal labels, run
bash scripts/run.sh scripts/v4/stage4_pairs.py             # pairing check, no labels read
bash scripts/run.sh scripts/v4/stage4_eval.py              # stage 4 evaluation (reads the sealed labels)
bash scripts/run.sh scripts/v4/stage4_eval.py --reanalysis # the same statistics on stage 3
bash scripts/run.sh scripts/v4/stage4_paired.py            # sensitivity: paired bootstrap, candidate diagnostic
bash scripts/run.sh scripts/v4/stage4_ties.py              # sensitivity: grouped ties
bash scripts/v6/stage6_run.sh all                          # stage 6: seeds 401-403; generate, seal, FaSTMAN-style and MonLAD-W
bash scripts/run.sh scripts/v6/stage6_eval.py              # stage 6 evaluation (reads the sealed labels)
```

The slowed streams multiply the bounds of the generator's four laundering delay ranges by six (see
`scripts/v4/stage4_run.sh`). One run of the detector at 48 h took 15-20 minutes per Tide stream on the laptop, and the FaSTMAN-style ranking
about 35 minutes for both windows (peak memory 12 GB at 288 h).

The tables and the figure of the paper are generated from the summaries in `results/` and `docs/`, so no number is
copied by hand:

```bash
bash scripts/run.sh paper/make_tables.py && bash scripts/run.sh paper/make_figures.py
```

Unit tests: `bash scripts/run.sh -m pytest`.

## License

Code and documents: MIT (see `LICENSE`). The datasets are not part of this repository.

## Data

No data are included. IBM AMLworld, SAML-D, PaySim, TransXion and the Ethereum phishing network are downloaded from
their public sources by the scripts above; Tide and AMLGentex are generated with their public generators. Each dataset
keeps its own license.
