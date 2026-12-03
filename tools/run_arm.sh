#!/usr/bin/env bash
# usage: run_arm.sh <arm> <outdir> [extra args...]
export ALFWORLD_DATA=$HOME/rsi/alfdata
export PYTHONUNBUFFERED=1
cd /mnt/c/Users/GCU/Downloads/rsi_wm-ppo
arm=$1; out=$2; shift 2
exec "$HOME/rsi/venv-alf/bin/python" evobelief/run.py --arm "$arm" --out "$out" "$@"
