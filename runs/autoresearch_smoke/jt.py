import sys, json
sys.path.insert(0, '/mnt/c/Users/GCU/Downloads/rsi_wm-ppo/autoresearch')
import loop
loop.MODEL = 'qwen35'
S = json.load(open('/mnt/c/Users/GCU/Downloads/rsi_wm-ppo/runs/autoresearch/state.json'))
cache = json.load(open('/mnt/c/Users/GCU/Downloads/rsi_wm-ppo/runs/autoresearch/search_cache.json'))
c = S['rounds'][4]['claims'][2]
papers = cache[c['query']]
print('CLAIM', c['claim'][:200])
lst = '\n\n'.join(f"[{i}] {p['title']}" for i, p in enumerate(papers)); print(lst)
msgs = [{'role': 'user', 'content': 'Claim: ' + c['claim'] + '\n\nPapers:\n' + '\n\n'.join(f"[{i}] {p['title']} ({p['year']})\n{p['abstract']}" for i, p in enumerate(papers)) + '\n\nFor each paper decide refutes/supports/unrelated. Schema: {"judgments": [{"i": int, "verdict": str, "objection": str, "reason": str}]}'}]
print(loop.chat('http://localhost:8000', msgs, 1500)[:1500])
