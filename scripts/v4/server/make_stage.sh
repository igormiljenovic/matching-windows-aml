#!/usr/bin/env bash
# On the laptop (WSL): collect what the server needs in ~/nna_v4_stage. Nothing here is pushed anywhere; the repository
# travels as a local git bundle. The Kaggle token is a secret: it stays in this folder and on the server until cleanup.
# Usage (from the repository root): bash scripts/v4/server/make_stage.sh
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../../.." && pwd)"
S=~/nna_v4_stage; mkdir -p "$S"; chmod 700 "$S"
git -C "$ROOT" bundle create "$S/repo.bundle" v4 >/dev/null 2>&1
cp "$ROOT/scripts/v3/server/req_nna.txt" "$ROOT/scripts/v3/server/req_amlgentex.txt" "$ROOT/scripts/v4/server/setup.sh" "$S/"
[ -f "$S/AMLGentex.tgz" ] || tar -C ~/ext --exclude='.git' --exclude='AMLGentex/experiments/nna_*' --exclude='AMLGentex/tutorial.ipynb' --exclude='AMLGentex/assets' -czf "$S/AMLGentex.tgz" AMLGentex
[ -f "$S/Tide.tgz" ] || tar -C ~/ext --exclude='.git' --exclude='__pycache__' -czf "$S/Tide.tgz" Tide
install -m 600 ~/.kaggle/access_token "$S/kaggle_token"
LABELS=https://raw.githubusercontent.com/GoodmorningChris/BridgingNodesAndCommunityStructures
SHA=${LABELS_SHA:-9f37e9f8c238d3d6167868ea9e2214170548d13a}  # the commit of the label lists, for provenance
curl -fsS -o "$S/cryptopia_label.csv" "$LABELS/$SHA/Dataset/CryptopiaHacker/label.csv"
wc -l "$S/cryptopia_label.csv"
ls -la "$S" | cut -c30-
echo "stage ready: $S"
