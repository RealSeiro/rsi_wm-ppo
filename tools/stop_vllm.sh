#!/bin/bash
pkill -f "vllm serve"
for i in $(seq 1 30); do pgrep -f "vllm serve" >/dev/null || break; sleep 1; done
pgrep -f "vllm serve" || echo stopped
nvidia-smi --query-gpu=memory.used --format=csv,noheader
