#!/usr/bin/env bash
# One-time setup of v4 on the server. Everything lives in ~/nna_v4 (its own HOME for all runs), nothing outside.
# Expects ~/nna_v4/stage/: repo.bundle, req_nna.txt, kaggle_token, and for later rounds AMLGentex.tgz, Tide.tgz.
set -euo pipefail
N="$HOME/nna_v4"
UV="$(command -v uv || echo "$HOME/.local/bin/uv")"
export HOME="$N/home" UV_CACHE_DIR="$N/uv-cache" UV_PYTHON_INSTALL_DIR="$N/uv-python"
mkdir -p "$HOME/venvs" "$HOME/ext" "$HOME/.kaggle"
install -m 600 "$N/stage/kaggle_token" "$HOME/.kaggle/access_token"

if [ -d "$N/repo/.git" ]; then git -C "$N/repo" fetch -q "$N/stage/repo.bundle" v4 && git -C "$N/repo" checkout -q -B v4 FETCH_HEAD
else git clone -q --branch v4 "$N/stage/repo.bundle" "$N/repo"; fi
echo "code: $(git -C "$N/repo" log --oneline -1)"

[ -x "$HOME/venvs/nna/bin/python" ] || { "$UV" venv -q --python 3.11 --python-preference only-managed "$HOME/venvs/nna"
  "$UV" pip install -q --python "$HOME/venvs/nna/bin/python" -r "$N/stage/req_nna.txt"; }
cd "$N/repo"
PYTHONPATH=src "$HOME/venvs/nna/bin/python" -m pip --version >/dev/null 2>&1 || true
bash scripts/run.sh -c "import sys, polars, numpy, nna; print('nna env OK', sys.version.split()[0], 'polars', polars.__version__, 'numpy', numpy.__version__)"
"$HOME/venvs/nna/bin/kaggle" datasets files ealtman2019/ibm-transactions-for-anti-money-laundering-aml | grep -E "Large_Trans" && echo "kaggle OK"
echo "SETUP DONE"
