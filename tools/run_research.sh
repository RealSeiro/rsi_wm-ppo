#!/bin/bash
# Resumable: rerun the same command after a reboot (start tools/serve35.sh first).
cd "$(dirname "$0")/.."
exec $HOME/rsi/venv-alf/bin/python -u autoresearch/loop.py --rounds "${1:-30}" "${@:2}"
