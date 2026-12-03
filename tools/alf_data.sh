#!/usr/bin/env bash
set -e
export ALFWORLD_DATA=$HOME/rsi/alfdata
if [ ! -d "$ALFWORLD_DATA/json_2.1.1/valid_unseen" ]; then "$HOME/rsi/venv-alf/bin/alfworld-download" -f 2>&1 | tail -3; fi
ls "$ALFWORLD_DATA"; ls "$ALFWORLD_DATA/json_2.1.1/valid_unseen" | wc -l
ls -d "$ALFWORLD_DATA"/json_2.1.1/valid_unseen/*/*/game.tw-pddl | wc -l
