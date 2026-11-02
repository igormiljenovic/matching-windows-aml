# Server scripts of the v3 run

How frozen v3 was executed on the author's server: `setup.sh` (isolated environment under `~/nna_v3`), `start.sh` and
`lane.sh` (four parallel lanes in tmux), `status.sh` (progress), `cleanup.sh` (removes everything). `req_*.txt` are the
exact package versions. They call the frozen scripts in `scripts/v3/`; only the order of the datasets differs from
`scripts/v3/start_v3.sh`. The Kaggle token was a separate file on the server and is not part of this repository.
