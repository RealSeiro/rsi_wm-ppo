#!/usr/bin/env bash
# start the Frozen WM repeat (3 shards) once the main Frozen shards have exited
cd "$(dirname "$0")/.."
while pgrep -f "arm frozen --out runs/frozen " >/dev/null; do sleep 10; done
for s in 0 1 2; do
  bash tools/run_arm.sh frozen runs/frozen_r2 --shard $s --nshards 3 > runs/logs/frozen_r2_$s.log 2>&1 &
done
wait
