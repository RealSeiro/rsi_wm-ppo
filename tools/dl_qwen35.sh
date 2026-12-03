#!/bin/bash
set -e
W=$HOME/rsi
"$W/venv-vllm/bin/python" - <<'PY'
import os
from huggingface_hub import snapshot_download
p = snapshot_download('Qwen/Qwen3.5-4B', local_dir=os.path.expanduser('~/rsi/models/Qwen3.5-4B'), max_workers=8)
print('DONE', p)
PY
ls -la $W/models/Qwen3.5-4B
