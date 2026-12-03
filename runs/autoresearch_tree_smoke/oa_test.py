import sys, tempfile, os
sys.path.insert(0, '/mnt/c/Users/GCU/Downloads/rsi_wm-ppo/autoresearch')
import tree_loop as T
s = T.ArxivSearch(os.path.join(tempfile.mkdtemp(), 'c.json'))
r = s.openalex(['debate', 'scalable oversight', 'collusion'])
print('results', None if r is None else len(r), 'usd_left', s.oa_budget)
for p in (r or [])[:5]: print(' -', p['year'], p['title'][:90])
