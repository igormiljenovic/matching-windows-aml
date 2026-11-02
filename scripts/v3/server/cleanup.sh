#!/usr/bin/env bash
# Remove every trace of the run (run only after the results are copied back to the laptop).
tmux kill-session -t nna_v3 2>/dev/null
rm -rf "$HOME/nna_v3"
ls -d "$HOME"/nna_v3 2>/dev/null || echo "clean: ~/nna_v3 removed"
