#!/usr/bin/env bash
# Progress report: paste the whole output back.
R="$HOME/nna_v4/repo/results/v4"
date '+%F %H:%M'; uptime
tmux list-windows -t nna_v4 2>/dev/null || echo "tmux session nna_v4 not running"
for f in "$R"/lane_*.log; do echo "== $(basename "$f")"; tr '\r' '\n' < "$f" | grep -vE '^\s*$|%\|' | tail -6 | cut -c1-150; done
echo "== failures:"; grep -h "FAILED" "$R"/lane_*.log 2>/dev/null || echo none
free -g | head -2; df -h "$HOME" | tail -1; du -sh "$HOME/nna_v4" 2>/dev/null
