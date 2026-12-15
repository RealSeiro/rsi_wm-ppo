#!/bin/bash
# Resumable: rerun after a reboot (start tools/serve35.sh first).
cd "$(dirname "$0")/.."
exec $HOME/rsi/venv-alf/bin/python -u autoresearch/tree_loop.py --rounds "${1:-20}" "${@:2}"
