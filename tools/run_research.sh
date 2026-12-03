#!/bin/bash
# Resumable: rerun the same command after a reboot (start tools/serve35.sh first).
cd /mnt/c/Users/GCU/Downloads/rsi_wm-ppo
exec $HOME/rsi/venv-alf/bin/python -u autoresearch/loop.py --rounds "${1:-30}"
