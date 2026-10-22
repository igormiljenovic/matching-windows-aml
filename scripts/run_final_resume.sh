#!/usr/bin/env bash
# Resume the frozen-v2 benchmark: only the runs that did not complete.
set -uo pipefail
cd "$(dirname "$0")/.."
LOG=results/final
ens() { bash scripts/run.sh scripts/exp_ensemble.py --dataset "$1" --final --regions "$2" --members 20 > "$LOG/$1_ensemble_$2.log" 2>&1 || echo "FAILED ensemble $2 $1"; }
nst() { bash scripts/run.sh scripts/exp_nested.py --dataset "$1" --final --lean > "$LOG/$1_nested.log" 2>&1 || echo "FAILED nested $1"; }
fsc() { bash scripts/run.sh scripts/exp_flowscope.py --dataset "$1" --final > "$LOG/$1_flowscope.log" 2>&1 || echo "FAILED flowscope $1"; }
echo "[$(date +%H:%M)] ETH-Phishing"; for r in metis flat hash; do ens ETH-Phishing $r; done
echo "[$(date +%H:%M)] SAML-D"; ens SAML-D flat; ens SAML-D hash; fsc SAML-D
for D in Tide-HI Tide-LI; do echo "[$(date +%H:%M)] $D"; nst $D; for r in metis flat hash; do ens $D $r; done; fsc $D; done
echo "[$(date +%H:%M)] all done"
