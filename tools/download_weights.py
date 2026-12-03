from huggingface_hub import snapshot_download
snapshot_download("nuskonghou/wm-ppo", local_dir="weights",
    allow_patterns=["alfworld/wmppo_run1_it036/policy/*", "alfworld/wmppo_run1_it036/world_model/*",
                    "alfworld/README.md", "SHA256SUMS", "MANIFEST.tsv", "README.md"])
print("adapters done", flush=True)
snapshot_download("Qwen/Qwen3-4B-Instruct-2507", local_dir="models/Qwen3-4B-Instruct-2507")
print("base done", flush=True)
