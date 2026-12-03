#!/bin/bash
# Qwen3.5-4B, text only, for the search-based EvoBelief research loop.
W=$HOME/rsi
export VLLM_USE_FLASHINFER_SAMPLER=0
exec "$W/venv-vllm/bin/vllm" serve "$W/models/Qwen3.5-4B" \
  --served-model-name qwen35 --port 8000 --dtype bfloat16 \
  --language-model-only --reasoning-parser qwen3 \
  --max-model-len 8192 --max-num-batched-tokens 2048 --kv-cache-dtype fp8 --attention-backend TRITON_ATTN \
  --enable-prefix-caching --max-num-seqs 4 --disable-log-requests \
  --compilation-config '{"cudagraph_capture_sizes":[1,2,4]}'
