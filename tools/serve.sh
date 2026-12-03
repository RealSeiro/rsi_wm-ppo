#!/usr/bin/env bash
# vLLM server: frozen Qwen3-4B-Instruct-2507 (bf16) + two LoRA adapters of WM-PPO run 1 it036 (policy, world model).
# 12 GB budget: bf16 weights (~8 GB) + FP8 KV cache (Triton attention: FlashInfer would need nvcc), prefix caching,
# small CUDA-graph set so the KV cache keeps enough room.
W=$HOME/rsi
export VLLM_USE_FLASHINFER_SAMPLER=0
exec "$W/venv-vllm/bin/vllm" serve "$W/models/Qwen3-4B-Instruct-2507" \
  --served-model-name qwen --port 8000 --dtype bfloat16 \
  --enable-lora --max-lora-rank 64 --max-loras 2 \
  --lora-modules policy="$W/weights/alfworld/wmppo_run1_it036/policy" wm="$W/weights/alfworld/wmppo_run1_it036/world_model" \
  --max-model-len 6144 --max-num-batched-tokens 2048 --kv-cache-dtype fp8 --attention-backend TRITON_ATTN \
  --enable-prefix-caching --max-num-seqs 16 --disable-log-requests \
  --compilation-config '{"cudagraph_capture_sizes":[1,2,4,8,16],"cudagraph_specialize_lora":false}'
