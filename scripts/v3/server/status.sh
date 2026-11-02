#!/usr/bin/env bash
# Progress report: paste the whole output back.
R="$HOME/nna_v3/repo/results/v3"
date '+%F %H:%M'; uptime
tmux list-windows -t nna_v3 2>/dev/null || echo "tmux session nna_v3 not running"
for f in "$R"/lane_*.log; do echo "== $(basename "$f")"; tr '\r' '\n' < "$f" | grep -vE '^\s*$|%\|' | tail -8; done
echo "== failures:"; grep -h "FAILED" "$R"/lane_*.log 2>/dev/null || echo none
echo "== evaluated: $(ls "$R/eval" 2>/dev/null | tr '\n' ' ')"
ls -la "$HOME/nna_v3/repo/data/raw/ibm" 2>/dev/null | grep -i large
free -g | head -2; df -h "$HOME" | tail -1; du -sh "$HOME/nna_v3" 2>/dev/null
