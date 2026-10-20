# Nested Multiscale Null Models for AML Detection in Transaction Graph Streams

Research code for an unsupervised, statistically calibrated detector of money-laundering
structures in transaction streams. Inspired by nested numerical weather prediction
(a global model supplies boundary conditions to a regional model, which drives a local one)
and by ensemble forecasting: the observed graph is compared against an ensemble of graphs
drawn from a nested null model, and structures that are "least random" are flagged with
false-discovery-rate control.

## Layout

```
src/nna/
  data/       dataset loaders and normalisation (IBM AMLworld, Elliptic)
  stream/     time-ordered event stream, windows, incremental state
  partition/  regions of the graph (METIS, Leiden, temporal-aware) = scales' spatial units
  models/     null models per scale: global (inter-region flows), regional, local
  scoring/    surprise (-log p), flow conservation, motif/ensemble tests, FDR
  baselines/  MIDAS-R, FlowScope, isolation forest, ...
  eval/       metrics (AUPRC, precision@k, per-typology recall), protocols
scripts/      entry points (setup, download, prepare, experiments)
configs/      experiment configurations
paper/        IEEE LaTeX source
data/         raw + processed data (git-ignored)
results/      experiment outputs (git-ignored)
```

## Environment (WSL, Debian)

```bash
bash scripts/setup_env.sh        # creates ~/venvs/nna
bash scripts/download_data.sh    # HI-Small, LI-Small, Elliptic (~1.9 GB); SPLITS="HI-Medium" for more
bash scripts/run.sh scripts/prepare_data.py --splits HI-Small LI-Small
```

Large IBM splits (17 GB per file) and Elliptic2 (26 GB) are intentionally not downloaded.

## Data notes

- IBM AMLworld HI-Small: 5.08M transactions, 515k accounts, 17.7 days, 0.102% laundering.
- Days 0-9 contain >99.9% of transactions; days 10-17 are a generator tail where ~60% of the
  few remaining transactions are laundering. Any evaluation must account for this artifact
  (we evaluate on the active period and report the tail separately).
- 38% of HI-Small laundering transactions are not attributed to a typology in the patterns file;
  label-level metrics use all labels, typology-level analysis uses attributed ones.
- Amounts are converted to USD with exchange rates estimated from cross-currency transactions.
