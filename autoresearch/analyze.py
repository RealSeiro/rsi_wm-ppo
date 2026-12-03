"""Summarise runs/autoresearch/state.json into results/autoresearch_summary.json."""
import collections, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, 'runs', 'autoresearch')


def series(S):
    return [{'round': R['round'], 'survival': R['survival'], 'novelty': R['novelty'], 'n_judged': R.get('n_judged'),
             'n_claims': len(R['claims']), 'n_validated': R['n_validated'], 'pred_hit': R['pred_hit'],
             'pred_miss': R['pred_miss'], 'title': R['title'],
             'refuted': sum(any(j['verdict'] == 'refutes' for j in c['judged']) for c in R['claims']),
             'survived': sum(c['survived'] for c in R['claims'])} for R in S['rounds']]


def main():
    S = json.load(open(os.path.join(D, 'state.json'), encoding='utf-8'))
    v1p = os.path.join(D, 'state_v1_selfquery.json')
    V1 = json.load(open(v1p, encoding='utf-8')) if os.path.exists(v1p) else None
    cache = json.load(open(os.path.join(D, 'search_cache.json'), encoding='utf-8'))
    titles = {p['id']: (p['title'], p.get('year')) for res in cache.values() for p in res}
    out = {'n_rounds': len(S['rounds']), 'series': series(S), 'v1_series': series(V1) if V1 else []}
    # pooled claim outcomes
    C = [c for R in S['rounds'] for c in R['claims']]
    out['claims_total'] = len(C)
    out['outcome'] = {'survived': sum(c['survived'] for c in C),
                      'refuted': sum(any(j['verdict'] == 'refutes' for j in c['judged']) for c in C),
                      'unjudged': sum(not c['judged_ok'] for c in C)}
    out['mech_use'] = collections.Counter(c['mech'] for c in C).most_common()
    mech_by_half = {}
    h = len(S['rounds']) // 2
    for name, Rs in (('first', S['rounds'][:h]), ('second', S['rounds'][h:])):
        mech_by_half[name] = dict(collections.Counter(c['mech'] for R in Rs for c in R['claims']))
    out['mech_by_half'] = mech_by_half
    out['objections'] = collections.Counter(j['objection'] for c in C for j in c['judged']
                                            if j['verdict'] == 'refutes').most_common()
    out['verdicts'] = dict(collections.Counter(j['verdict'] for c in C for j in c['judged']))
    # hypotheses
    hy = []
    for k, x in S['hyps'].items():
        ev = [{'round': e['round'], 'verdict': e['verdict'], 'title': titles.get(e['paper'], ('?',))[0][:110],
               'year': titles.get(e['paper'], ('', ''))[1]} for e in x['evidence']]
        hy.append({'key': k, 'mech': x['mech'], 'obj': x['obj'], 'status': x['status'], 'trigger': x['trigger'],
                   'formed_round': x['formed_round'], 'n_refute': x.get('n_refute', 0),
                   'n_support': x.get('n_support', 0), 'n_rounds': x.get('n_rounds', 0), 'history': x['history'],
                   'example': x['example'], 'evidence': ev})
    hy.sort(key=lambda x: (x['status'] != 'validated', -x['n_refute']))
    out['hyps'] = hy
    out['status_counts'] = dict(collections.Counter(x['status'] for x in hy))
    out['trigger_counts'] = dict(collections.Counter(x['trigger'] for x in hy))
    # first and last plans in full
    def plan(R):
        return {'round': R['round'], 'title': R['title'], 'predicted': R['predicted'],
                'claims': [{'mech': c['mech'], 'claim': c['claim'], 'query': c['query'], 'survived': c['survived'],
                            'judged_ok': c['judged_ok'],
                            'refs': [{'v': j['verdict'], 'obj': j['objection'], 'title': j['title'][:100],
                                      'reason': j['reason'][:220]} for j in c['judged'] if j['verdict'] != 'unrelated']}
                           for c in R['claims']]}
    out['plans'] = [plan(R) for R in S['rounds']]
    out['queries'] = [c['query'] for c in C]
    json.dump(out, open(os.path.join(ROOT, 'results', 'autoresearch_summary.json'), 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    for r in out['series']:
        print(r['round'], f"surv={r['survival']:.2f} nov={r['novelty']:.2f} judged={r['n_judged']}/{r['n_claims']} "
              f"val={r['n_validated']} miss={r['pred_miss']} | {r['title'][:60]}")
    print(out['outcome'], out['status_counts'], out['trigger_counts'])
    print('mech', out['mech_by_half'])
    print('obj', out['objections'][:8])


if __name__ == '__main__':
    main()
