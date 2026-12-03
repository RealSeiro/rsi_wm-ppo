import sys, json
sys.path.insert(0, '/mnt/c/Users/GCU/Downloads/rsi_wm-ppo/autoresearch')
import tree_loop as T
D = '/mnt/c/Users/GCU/Downloads/rsi_wm-ppo/runs/autoresearch_tree_smoke/'
S = json.load(open(D + 'state.json')); C = json.load(open(D + 'search_cache.json'))
for pid, key_hint in (('S3.P1', 'reasoning'), ('S2.P2', 'formal verification'), ('S3.P3', 'alignment failure')):
    p = next(q for s in S['tree']['subs'] for q in s['premises'] if q['id'] == pid)
    k = next(k for k in C if key_hint in k)
    J = T.judge_premise('http://localhost:8000', p['text'], C[k]['papers'])
    print(pid, '|', k, '->', [(j['verdict'], j['title'][:40]) for j in J])
