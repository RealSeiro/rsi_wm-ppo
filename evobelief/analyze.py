"""Summarise the runs into results/summary.json: success by arm and task type, paired tests (exact McNemar + paired
bootstrap CI, as in Table 7 of the EvoBelief paper), cumulative successes over the deployment order, decision sources,
the rule lifecycle, discordant games, and world-model effect-prediction accuracy."""
import collections, csv, glob, gzip, json, math, os, random, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TYPES = ['pick_and_place_simple', 'look_at_obj_in_light', 'pick_clean_then_place_in_recep',
         'pick_heat_then_place_in_recep', 'pick_cool_then_place_in_recep', 'pick_two_obj_and_place']


def gid(gf):
    p = gf.replace('\\', '/').split('/')
    return '/'.join(p[-4:-1])          # valid_unseen/<task>/<trial>


def ttype(g):
    name = g.split('/')[1]
    return next((t for t in TYPES if name.startswith(t)), 'other')


def load(pattern):
    eps = {}
    for f in sorted(glob.glob(pattern)):
        for l in open(f):
            e = json.loads(l); eps[gid(e['game'])] = e
    return eps


def mcnemar(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * p)


def paired(a, b, games, B=10000, seed=0):
    x = [a[g] - b[g] for g in games]
    rng = random.Random(seed); n = len(x)
    boots = sorted(sum(x[rng.randrange(n)] for _ in range(n)) / n for _ in range(B))
    only_a = sum(1 for g in games if a[g] > b[g]); only_b = sum(1 for g in games if b[g] > a[g])   # sign test for pooled scores
    return {'n': n, 'a': 100 * sum(a[g] for g in games) / n, 'b': 100 * sum(b[g] for g in games) / n,
            'delta': 100 * sum(x) / n, 'ci': [100 * boots[int(0.025 * B)], 100 * boots[int(0.975 * B) - 1]],
            'disc': [only_a, only_b], 'p': mcnemar(only_a, only_b)}


def main():
    out = os.path.join(ROOT, 'results'); os.makedirs(out, exist_ok=True)
    runs = os.path.join(ROOT, 'runs')
    arms = {'frozen': load(os.path.join(runs, 'frozen', 'episodes*.jsonl')),
            'evobelief': load(os.path.join(runs, 'evobelief', 'episodes*.jsonl'))}
    ref = {}
    for x in csv.DictReader(gzip.open(os.path.join(ROOT, 'wm-ppo', 'results', 'eval', 'alfworld.csv.gz'), 'rt')):
        if x['run'] == 'wmppo_run1' and x['iteration'] == '36' and x['protocol'] == 'greedy' and x['split'] == 'valid_unseen':
            ref[x['game']] = int(x['success'])
    succ = {k: {g: int(e.get('success', 0)) for g, e in v.items()} for k, v in arms.items()}
    succ['policy_ref'] = ref
    order = sorted(set(arms['evobelief']) | set(arms['frozen']))
    common = [g for g in order if all(g in succ[k] for k in succ)]
    S = {'n_common': len(common), 'arms': {}, 'by_type': {}, 'tests': {}, 'errors': {}}
    for k, s in succ.items():
        S['arms'][k] = {'n': len(common), 'success': 100 * sum(s[g] for g in common) / max(1, len(common)),
                        'solved': sum(s[g] for g in common)}
        S['by_type'][k] = {t: [sum(s[g] for g in common if ttype(g) == t), sum(1 for g in common if ttype(g) == t)] for t in TYPES}
    for k, v in arms.items():
        S['errors'][k] = [g for g, e in v.items() if 'error' in e]
        ok = [v[g] for g in common if 'decisions' in v[g]]
        S['arms'][k].update({'mean_steps': sum(e['steps'] for e in ok) / max(1, len(ok)),
                             'mean_calls': sum(e['n_calls'] for e in ok) / max(1, len(ok)),
                             'overrides': sum(e['n_override'] for e in ok),
                             'basis': dict(collections.Counter(d['basis'] for e in ok for d in e['decisions']))})
    for a, b in (('evobelief', 'frozen'), ('evobelief', 'policy_ref'), ('frozen', 'policy_ref')):
        if common:
            S['tests'][f'{a}_vs_{b}'] = paired(succ[a], succ[b], common)
    # cumulative successes in deployment order (sorted = task types in blocks, as the run used)
    S['cumulative'] = {k: list(itertools_acc([succ[k][g] for g in common])) for k in succ}
    # repeat runs (run-to-run noise: greedy decoding is not bit-exact under batching)
    rep = {k: load(os.path.join(runs, k, 'episodes*.jsonl')) for k in ('frozen_r2', 'evobelief_r2')}
    rep = {k: {g: int(e.get('success', 0)) for g, e in v.items()} for k, v in rep.items() if v}
    S['repeat'] = {}
    if len(rep) == 2:
        rc = [g for g in common if g in rep['frozen_r2'] and g in rep['evobelief_r2']]
        S['repeat'] = {'n': len(rc),
                       'success': {k: 100 * sum(v[g] for g in rc) / max(1, len(rc)) for k, v in
                                   [('frozen', succ['frozen']), ('evobelief', succ['evobelief']),
                                    ('frozen_r2', rep['frozen_r2']), ('evobelief_r2', rep['evobelief_r2'])]},
                       'r2_evobelief_vs_frozen': paired(rep['evobelief_r2'], rep['frozen_r2'], rc) if rc else None,
                       'frozen_r1_vs_r2': paired(succ['frozen'], rep['frozen_r2'], rc) if rc else None,
                       'evobelief_r1_vs_r2': paired(succ['evobelief'], rep['evobelief_r2'], rc) if rc else None}
        if rc:   # pooled: per-game mean success over the two runs, paired bootstrap on the game-level difference
            ev2 = {g: (succ['evobelief'][g] + rep['evobelief_r2'][g]) / 2 for g in rc}
            fr2 = {g: (succ['frozen'][g] + rep['frozen_r2'][g]) / 2 for g in rc}
            S['repeat']['pooled'] = paired(ev2, fr2, rc)
        st = {}
        for k in ('frozen', 'evobelief', 'frozen_r2', 'evobelief_r2'):
            st[k] = {g: e['steps'] for g, e in load(os.path.join(runs, k, 'episodes*.jsonl')).items() if 'steps' in e}
        sg = [g for g in rc if all(g in st[k] for k in st)]
        d = [(st['evobelief'][g] + st['evobelief_r2'][g]) / 2 - (st['frozen'][g] + st['frozen_r2'][g]) / 2 for g in sg]
        rng = random.Random(1); bs = sorted(sum(d[rng.randrange(len(d))] for _ in d) / len(d) for _ in range(10000))
        S['repeat']['steps_pooled'] = {'n': len(d), 'delta': sum(d) / len(d), 'ci': [bs[250], bs[9749]],
                                       'fewer': sum(x < 0 for x in d), 'more': sum(x > 0 for x in d)}
        for k in ('frozen_r2', 'evobelief_r2'):
            eps = [e for e in load(os.path.join(runs, k, 'episodes*.jsonl')).values() if 'decisions' in e]
            S['repeat'][k + '_steps'] = sum(e['steps'] for e in eps) / max(1, len(eps))
            S['repeat'][k + '_calls'] = sum(e['n_calls'] for e in eps) / max(1, len(eps))
    S['type_blocks'] = [ttype(g) for g in common]
    # discordant games (EvoBelief vs Frozen) with the decisions where they diverged
    disc = []
    for g in common:
        if succ['evobelief'][g] != succ['frozen'][g]:
            ev, fr = arms['evobelief'][g], arms['frozen'][g]
            ovr = [{'t': d['t'], 'draft': d['draft'], 'chosen': d['chosen'], 'basis': d['basis'], 'rules': d['rules'],
                    'plan': d['plan'][:6], 'obs_after': d['obs_after'][:160]}
                   for d in ev.get('decisions', []) if d['chosen'] != d['draft']]
            disc.append({'game': g, 'type': ttype(g), 'task': ev.get('task'), 'evobelief': succ['evobelief'][g],
                         'frozen': succ['frozen'][g], 'policy_ref': ref.get(g), 'ev_steps': ev.get('steps'),
                         'fr_steps': fr.get('steps'), 'ev_overrides': ovr[:8],
                         'ev_actions': [d['chosen'] for d in ev.get('decisions', [])][:40],
                         'fr_actions': [d['chosen'] for d in fr.get('decisions', [])][:40]})
    S['discordant'] = disc
    # world-model effect prediction accuracy on executed actions (anchor vs realized effect atoms, both arms)
    acc = collections.defaultdict(lambda: [0, 0])
    for k, v in arms.items():
        for e in v.values():
            for d in e.get('decisions', []):
                a = d['chosen']
                if a not in d['anchor']:
                    continue
                t = a.split(' ')[0] if not a.startswith('go to') else 'go to'
                hit = set(d['anchor'][a]) == set(d['real_eff'])
                acc[(k, t)][0] += hit; acc[(k, t)][1] += 1
                acc[(k, '_all')][0] += hit; acc[(k, '_all')][1] += 1
    S['wm_accuracy'] = {f'{k}|{t}': {'hit': h, 'n': n, 'acc': 100 * h / n} for (k, t), (h, n) in sorted(acc.items())}
    # rules
    bj = os.path.join(runs, 'evobelief', 'belief.json')
    if os.path.exists(bj):
        B = json.load(open(bj))
        S['rules'] = sorted(B['hypotheses'], key=lambda h: (h['status'] != 'validated', h['template'], h['atom']))
        S['rule_events'] = B['events']
        try:                                   # episode of every lifecycle event, from the pickled ledger
            import pickle
            sys.path.insert(0, HERE)
            P = pickle.load(open(os.path.join(runs, 'evobelief', 'belief.pkl'), 'rb'))
            ep_pos = {e['ep']: i for i, e in enumerate(sorted(arms['evobelief'].values(), key=lambda e: e['ep']))}
            for ev in S['rule_events']:
                ev['ep'] = P.ledger[ev['ledger']]['ep']; ev['pos'] = ep_pos.get(ev['ep'])
            for h in S['rules']:
                h['history'] = [[P.ledger[li]['ep'], a, b] for li, a, b in h['history']]
        except Exception as e:  # noqa: BLE001
            print('ledger mapping skipped:', e)
    json.dump(S, open(os.path.join(out, 'summary.json'), 'w'), indent=1)
    for k, v in S['arms'].items():
        print(k, {x: (round(y, 2) if isinstance(y, float) else y) for x, y in v.items()})
    for k, v in S['tests'].items():
        print(k, {x: (round(y, 3) if isinstance(y, float) else y) for x, y in v.items()})


def itertools_acc(xs):
    s = 0
    for x in xs:
        s += x; yield s


if __name__ == '__main__':
    main()
