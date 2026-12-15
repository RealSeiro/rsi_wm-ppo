# Running the experiments yourself

This page covers live runs on a GPU. To recompute the published numbers from the recorded runs, see the [README](../README.md#quick-start-no-gpu).

The original runs used WSL2 (Ubuntu 22.04) and an NVIDIA GPU with 12 GB of memory. One EvoBelief pass over the 134 games took a little under an hour there.

Run every command from the repository root, inside WSL2 or Linux. The scripts keep environments, models, and ALFWorld data in `~/rsi`.

> **Use a new output folder.** Every runner resumes from what it finds in its output folder. Pointing one at `runs/evobelief` or another recorded folder would mix your results into the published ones. The commands below write to `runs/my_*`.

## 1. Set up

```bash
git clone --recursive https://github.com/RealSeiro/rsi_wm-ppo.git
cd rsi_wm-ppo

# Base model and WM-PPO adapters (about 9 GB, into models/ and weights/)
pip install huggingface_hub
python tools/download_weights.py

# Two Python environments, ALFWorld data, and a copy of the models in ~/rsi
bash tools/wsl_setup.sh
```

## 2. Experiment 1: ALFWorld

Start the model server and leave it running:

```bash
bash tools/serve.sh
```

In a second terminal:

```bash
# EvoBelief: one process, because beliefs carry over from game to game
bash tools/run_arm.sh evobelief runs/my_evobelief

# Frozen control: games are independent, so it can run in three parts
bash tools/run_arm.sh frozen runs/my_frozen --shard 0 --nshards 3
bash tools/run_arm.sh frozen runs/my_frozen --shard 1 --nshards 3
bash tools/run_arm.sh frozen runs/my_frozen --shard 2 --nshards 3
```

Add `--limit 5` to try a few games first. If a run stops, repeat the same command to resume.

`evobelief/analyze.py` reads the fixed folders `runs/evobelief`, `runs/frozen`, `runs/evobelief_r2`, and `runs/frozen_r2`. To analyze your own runs, use a second copy of the repository and put your results under those names.

Stop the server before moving on:

```bash
bash tools/stop_vllm.sh
```

## 3. Experiment 2: research loop

```bash
bash tools/dl_qwen35.sh            # download Qwen3.5-4B into ~/rsi/models
bash tools/save_openalex_key.sh    # optional: without a key, v3 does not use OpenAlex
bash tools/serve35.sh              # leave this running
```

In a second terminal:

```bash
bash tools/run_tree.sh 20 --out runs/my_tree          # v3: argument tree, 20 rounds
bash tools/run_research.sh 30 --out runs/my_research  # v2: flat claims, 30 rounds
```

v2 keeps one search cache for all its runs, so it adds new searches to `runs/autoresearch/search_cache.json`.

## What to expect

Results will not match digit for digit. Two runs of the same control differed by 2.2 pp in success rate because batched decoding is not deterministic. Experiment 2 also depends on live search APIs, whose results and rate limits change.
