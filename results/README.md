# Result summaries

Raw scores (several GB per dataset) are not in the repository; these JSON files hold the summaries computed from them,
which `paper/make_tables.py` and `paper/make_figures.py` read. `results/` is otherwise git-ignored, so the files were
added explicitly.

| Path | Written by | Content |
|---|---|---|
| `v4/tide_fresh/report.json` | `scripts/v4/tide_fresh_eval.py` | stage 3: fresh Tide, seed 201, windows 48, 96 and 288 h |
| `v4/stage4/report.json` | `scripts/v4/stage4_eval.py` | stage 4: seeds 202-204, six pairs, contrast C with intervals |
| `v4/stage4/reanalysis_s201.json` | `scripts/v4/stage4_eval.py --reanalysis` | stage 3 reanalyzed with the stage-4 statistics |
| `v4/stage4/pairs.json` | `scripts/v4/stage4_pairs.py` | pairing check of normal and slowed streams (no labels) |
| `v4/stage4/paired.json` | `scripts/v4/stage4_paired.py` | sensitivity: paired bootstrap, candidate diagnostic |
| `v4/stage4/ties.json` | `scripts/v4/stage4_ties.py` | sensitivity: grouped ties |
| `v4/stage4/seen/*.json` | `scripts/v4/stage4_seen.py` | comparators on seen datasets (exploratory) |
| `v4/mix/*.json` | `scripts/v4/mix_eval.py`, `scripts/v4/mix_controls.py` | Table III: fusion and windows on seen datasets (exploratory) |
| `v5/feasibility/report.json` | `scripts/v5/feasibility.py` | stage 5 feasibility check (NO-GO) |
| `*_dry.json` | the same scripts with `--dry` | code tests on seen data, run before any fresh label was read |
