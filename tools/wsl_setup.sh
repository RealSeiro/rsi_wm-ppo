#!/usr/bin/env bash
# One-shot WSL2 (Ubuntu 22.04) setup: two Python envs (vLLM server / ALFWorld agent), ALFWorld data, local copies of
# the base model and the WM-PPO adapters on the Linux filesystem (faster loading than /mnt/c).
set -euo pipefail
WIN=$(cd "$(dirname "$0")/.." && pwd)   # repository root
W=$HOME/rsi
mkdir -p "$W"
log() { echo "[$(date +%H:%M:%S)] $*"; }

if ! command -v uv >/dev/null; then
  log "install uv"; curl -LsSf https://astral.sh/uv/install.sh | sh
fi
export PATH="$HOME/.local/bin:$PATH"

log "copy base model + adapters to ext4"
mkdir -p "$W/models" "$W/weights"
rsync -a "$WIN/models/Qwen3-4B-Instruct-2507" "$W/models/"
rsync -a "$WIN/weights/alfworld" "$W/weights/"

log "vLLM env (python 3.12)"
[ -d "$W/venv-vllm" ] || uv venv -q --python 3.12 "$W/venv-vllm"
VIRTUAL_ENV="$W/venv-vllm" uv pip install -q vllm
"$W/venv-vllm/bin/python" -c "import vllm, torch; print('vllm', vllm.__version__, 'torch', torch.__version__, torch.version.cuda, torch.cuda.get_device_name(0), torch.cuda.get_device_capability(0))"

log "ALFWorld env (python 3.10, pins of docker/requirements-alfworld.txt)"
[ -d "$W/venv-alf" ] || uv venv -q --python 3.10 "$W/venv-alf"
VIRTUAL_ENV="$W/venv-alf" uv pip install -q alfworld==0.4.2 textworld==1.7.0 fast_downward_textworld==20.6.4 requests
export ALFWORLD_DATA="$W/alfdata"
if [ ! -d "$ALFWORLD_DATA/json_2.1.1/valid_unseen" ]; then
  log "alfworld-download"; "$W/venv-alf/bin/alfworld-download" -f
fi
ls "$ALFWORLD_DATA/json_2.1.1/valid_unseen" | head -3
log "done"
