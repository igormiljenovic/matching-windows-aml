#!/usr/bin/env bash
# Remove every trace of the v4 runs (run only after the results are copied back and verified).
tmux kill-session -t nna_v4 2>/dev/null
rm -rf "$HOME/nna_v4"
ls -d "$HOME"/nna_v4 2>/dev/null || echo "clean: ~/nna_v4 removed"
