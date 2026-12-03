import sys, json
sys.path.insert(0, '/mnt/c/Users/GCU/Downloads/rsi_wm-ppo/autoresearch')
import tree_loop as T, loop as L
D = '/mnt/c/Users/GCU/Downloads/rsi_wm-ppo/runs/autoresearch_tree_smoke/'
S = json.load(open(D + 'state.json')); C = json.load(open(D + 'search_cache.json'))
p = next(q for s in S['tree']['subs'] for q in s['premises'] if q['id'] == 'S3.P3')
k = next(k for k in C if 'alignment failure' in k)
orig = L.chat_json
def spy(*a, **kw):
    d = orig(*a, **kw); print(json.dumps(d, ensure_ascii=False)[:1500]); return d
L.chat_json = spy
T.judge_premise('http://localhost:8000', p['text'], C[k]['papers'])
