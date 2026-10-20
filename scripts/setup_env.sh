#!/usr/bin/env bash
# Create/refresh the WSL virtualenv used for all experiments.
set -euo pipefail
VENV="${HOME}/venvs/nna"
[ -d "$VENV" ] || python3 -m venv "$VENV"
"$VENV/bin/pip" install -q --upgrade pip
"$VENV/bin/pip" install -q numpy pandas pyarrow polars scipy scikit-learn networkx \
  python-igraph leidenalg pymetis numba matplotlib pytest tqdm pyyaml kaggle
"$VENV/bin/python" - <<'PY'
import numpy, pandas, polars, scipy, sklearn, networkx, igraph, leidenalg, pymetis, numba
print("env ok | numpy", numpy.__version__, "| polars", polars.__version__, "| numba", numba.__version__)
PY
du -sh "$VENV"
