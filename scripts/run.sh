#!/usr/bin/env bash
# Run a Python entry point inside the WSL virtualenv with the project on PYTHONPATH.
# Usage (from Windows): wsl -d Debian -- bash scripts/run.sh scripts/prepare_data.py --splits HI-Small
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}" exec "${HOME}/venvs/nna/bin/python" "$@"
