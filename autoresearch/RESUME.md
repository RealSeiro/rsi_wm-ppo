# Search-only EvoBelief research loop: how to resume

Everything is checkpointed, so a shutdown loses at most the round in progress.

1. Finish the model download (resumes where it stopped):
   wsl -d Ubuntu-22.04 -- bash /mnt/c/Users/GCU/Downloads/rsi_wm-ppo/tools/dl_qwen35.sh
2. Start the server (Qwen3.5-4B, text only, port 8000):
   wsl -d Ubuntu-22.04 -- bash /mnt/c/Users/GCU/Downloads/rsi_wm-ppo/tools/serve35.sh
3. Run or resume the loop (30 rounds by default):
   wsl -d Ubuntu-22.04 -- bash /mnt/c/Users/GCU/Downloads/rsi_wm-ppo/tools/run_research.sh 30

Files:
- runs/autoresearch/state.json        checkpoint (rounds, ledger, hypotheses), rewritten after every round
- runs/autoresearch/search_cache.json  every search result, rewritten after every query
- runs/autoresearch_smoke/             2-round smoke test on Qwen3-4B-Instruct-2507 (earlier judge prompt)

Search: Semantic Scholar and arXiv were rate limited (HTTP 429) on 2026-11-24, so OpenAlex is the main source.
