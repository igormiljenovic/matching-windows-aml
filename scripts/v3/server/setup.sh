#!/usr/bin/env bash
# One-time setup on the server. Everything lives in ~/nna_v3 (its own HOME for all runs), nothing outside.
set -euo pipefail
N="$HOME/nna_v3"
UV="$(command -v uv || echo "$HOME/.local/bin/uv")"
export HOME="$N/home" UV_CACHE_DIR="$N/uv-cache" UV_PYTHON_INSTALL_DIR="$N/uv-python"
mkdir -p "$HOME/venvs" "$HOME/ext" "$HOME/.kaggle"
install -m 600 "$N/stage/kaggle_token" "$HOME/.kaggle/access_token"

[ -d "$N/repo/.git" ] || git clone -q --branch v3-evaluation "$N/stage/repo.bundle" "$N/repo"
echo "code: $(git -C "$N/repo" log --oneline -1) ($(git -C "$N/repo" describe --tags))"

tar -C "$HOME/ext" -xzf "$N/stage/AMLGentex.tgz"

"$UV" venv -q --python 3.11 --python-preference only-managed "$HOME/venvs/nna"
"$UV" pip install -q --python "$HOME/venvs/nna/bin/python" -r "$N/stage/req_nna.txt"
"$UV" venv -q --python 3.11 --python-preference only-managed "$HOME/venvs/amlgentex"
"$UV" pip install -q --python "$HOME/venvs/amlgentex/bin/python" -r "$N/stage/req_amlgentex.txt" \
  --extra-index-url https://download.pytorch.org/whl/cpu --index-strategy unsafe-best-match

cd "$N/repo"
bash scripts/run.sh -c "import sys, polars, numpy, nna; print('nna env OK', sys.version.split()[0], 'polars', polars.__version__, 'numpy', numpy.__version__)"
"$HOME/venvs/amlgentex/bin/python" -c "import torch; print('amlgentex env OK, torch', torch.__version__)"
"$HOME/venvs/nna/bin/kaggle" datasets files ealtman2019/ibm-transactions-for-anti-money-laundering-aml | grep -E "Large_Trans" && echo "kaggle OK"
echo "SETUP DONE"
