"""Run one arm on the ALFWorld valid_unseen games in the fixed (sorted, task-type blocked) deployment order.
  python run.py --arm evobelief --out runs/evobelief            # sequential: W_t persists across tasks
  python run.py --arm frozen --out runs/frozen --shard 0 --nshards 4   # order-independent: shardable
Resumable: games already in <out>/episodes.jsonl are skipped (EvoBelief replays their ledger from the saved store)."""
import argparse
import json
import os
import pickle
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ.setdefault('ALF_SHARED_DOWNWARD', '1')
import agent  # noqa: E402
from belief import Belief  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--arm', choices=['frozen', 'evobelief'], required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--split', default='valid_unseen')
    ap.add_argument('--limit', type=int, default=0)
    ap.add_argument('--shard', type=int, default=0); ap.add_argument('--nshards', type=int, default=1)
    ap.add_argument('--url', default='http://127.0.0.1:8000')
    ap.add_argument('--K', type=int, default=4)
    ap.add_argument('--max-steps', type=int, default=40)
    a = ap.parse_args()
    from env import game_files
    games = game_files(a.split)
    if a.limit:
        games = games[:a.limit]
    if a.arm == 'evobelief' and a.nshards != 1:
        sys.exit('evobelief is sequential (the belief persists across tasks)')
    os.makedirs(a.out, exist_ok=True)
    epf = os.path.join(a.out, f'episodes{"_s%d" % a.shard if a.nshards > 1 else ""}.jsonl')
    storef = os.path.join(a.out, 'belief.pkl')
    done = set()
    if os.path.exists(epf):
        done = {json.loads(l)['game'] for l in open(epf)}
    belief = None
    if a.arm == 'evobelief':
        belief = pickle.load(open(storef, 'rb')) if os.path.exists(storef) and done else Belief()
    cfg = {'url': a.url, 'policy_model': 'policy', 'wm_model': 'wm', 'K': a.K, 'max_steps': a.max_steps,
           'wm_max_chars': 16000}
    t0 = time.time(); n = s = 0
    with open(epf, 'a') as f:
        for ep, gf in enumerate(games):
            if ep % a.nshards != a.shard or gf in done:
                continue
            t1 = time.time()
            try:
                res = agent.run_episode(cfg, gf, ep, belief, a.arm)
            except Exception as e:  # noqa: BLE001
                import traceback
                res = {'game': gf, 'ep': ep, 'arm': a.arm, 'success': 0, 'error': repr(e),
                       'trace': traceback.format_exc(limit=5)}
            res['wall_s'] = round(time.time() - t1, 1)
            if belief is not None:
                res['rules_validated'] = sorted(h.id for h in belief.H.values() if h.status == 'validated')
            f.write(json.dumps(res) + '\n'); f.flush()
            if belief is not None:
                pickle.dump(belief, open(storef + '.tmp', 'wb')); os.replace(storef + '.tmp', storef)
                json.dump(belief.dump(), open(os.path.join(a.out, 'belief.json'), 'w'), indent=1)
            n += 1; s += res.get('success', 0)
            print(f"[{a.arm}{a.shard}] ep {ep} {res.get('success')} steps {res.get('steps')} "
                  f"ovr {res.get('n_override')} {res['wall_s']}s | {s}/{n} | {time.time() - t0:.0f}s "
                  f"{res.get('error', '')}", flush=True)


if __name__ == '__main__':
    main()
