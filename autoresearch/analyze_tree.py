"""Summarise runs/autoresearch_tree into results/tree_summary.json and print a digest."""
import collections, json, os, pickle, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import rbelief  # noqa: E402,F401  (needed to unpickle the belief)

D = os.path.join(ROOT, 'runs', 'autoresearch_tree')


def main():
    S = json.load(open(os.path.join(D, 'state.json'), encoding='utf-8'))
    B = pickle.load(open(os.path.join(D, 'belief.pkl'), 'rb'))
    titles = {}
    for v in json.load(open(os.path.join(D, 'search_cache.json'), encoding='utf-8')).values():
        for p in v['papers']:
            titles[p['id']] = p['title']
    rounds = S['rounds']
    out = {'n_rounds': len(rounds), 'rounds': rounds}
    # tree status trajectory and stability (premise text unchanged from previous round)
    snaps = S.get('tree_snapshots', [])
    traj = []
    for i, t in enumerate(snaps):
        ps = [(p['id'], p['text'], p['status']) for s in t['subs'] for p in s['premises']]
        prev = {pid: txt for s in (snaps[i - 1]['subs'] if i else []) for pid, txt in
                [(p['id'], p['text']) for p in s['premises']]}
        traj.append({'round': i, 'status': dict(collections.Counter(st for _, _, st in ps)), 'n': len(ps),
                     'kept': sum(1 for pid, txt, _ in ps if prev.get(pid) == txt), 'mechs': [s['mech'] for s in t['subs']]})
    out['traj'] = traj
    # tests
    T = S['tests']
    out['tests'] = {'premise': dict(collections.Counter(t['verdict'] for t in T if t['kind'] == 'premise')),
                    'experiment': dict(collections.Counter((t['arm'], t['verdict']) and f"{t['arm']}:{t['verdict']}"
                                                           for t in T if t['kind'] == 'experiment'))}
    # hypotheses with full evidence
    hy = []
    for h in B.H.values():
        def row(i, kind):
            e = B.ledger[i]
            return {'kind': kind, 'round': e['ep'], 'paper': titles.get(e['inst'], e['inst'])[:110],
                    'sub': dict(e['bind']).get('R')}
        hy.append({'id': h.id, 'mech': h.tmpl, 'obj': h.atom.split(':', 1)[1], 'status': h.status,
                   'condition': sorted(B.condition(h)), 'scope': B.scope_repr(h), **B.gate_stats(h),
                   'formed': row(h.formed_at, 'formed'), 'history': [[B.ledger[li]['ep'], a, b] for li, a, b in h.history],
                   'evidence': [row(i, 'support') for i in h.supports] + [row(i, 'counter') for i in h.counter]})
    order = {'validated': 0, 'demoted': 1, 'retired': 2, 'pending': 3}
    hy.sort(key=lambda x: (order[x['status']], -x['n_bind']))
    out['hyps'] = hy
    out['events'] = B.events
    out['final_tree'] = S['tree']
    out['first_tree'] = snaps[0] if snaps else None
    out['repairs'] = [r['repair'] for r in rounds if r.get('repair')]
    json.dump(out, open(os.path.join(ROOT, 'results', 'tree_summary.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    for t in traj:
        print(t['round'], t['status'], 'kept', t['kept'], '/', t['n'], t['mechs'])
    print('tests', out['tests'])
    for h in hy:
        if h['status'] != 'pending' or h['n_bind']:
            print(h['status'], h['id'], 'C=', h['condition'], h['scope'], 'ep/bind/test/ctr', h['n_ep'], h['n_bind'],
                  h['n_test'], h['n_counter'])
    print('repairs', collections.Counter(r['action'] for r in out['repairs']))


if __name__ == '__main__':
    main()
