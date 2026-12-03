"""Search-only research loop with an EvoBelief-style objection ledger.

Each round: the generator writes an alignment plan as typed claims (mechanism category + claim + search query) and
predicts which objections the literature will raise (the "world model" step).  Each claim is searched on Semantic
Scholar, OpenAlex and arXiv; a judge reads the abstracts and labels each paper refutes/supports/unrelated with an objection
category.  Hypotheses are H = (mechanism => fails under objection).  Evidence goes into an append-only ledger; a
hypothesis forms on a grounded mismatch (refutation that was not predicted) or a predicted objection, and is
committed (validated) only after >=2 distinct refuting papers found in >=2 rounds (paper's N_bind / N_ep gate).
Validated hypotheses become veto rules for the next plan.  Supporting papers count against a hypothesis; it is
demoted when support >= refutation.

Checkpoint: runs/autoresearch/state.json is rewritten atomically after every round and the search cache after every
query, so the loop can be killed at any time and resumed with the same command.
"""
import argparse, json, os, re, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), 'runs', 'autoresearch')

MECH = ['preference_learning', 'debate_amplification', 'interpretability', 'formal_verification', 'rules_constitution',
        'control_boxing', 'corrigibility', 'multi_agent_checks', 'value_learning', 'monitoring_tripwires', 'other']
OBJ = ['reward_hacking', 'deceptive_alignment', 'goal_misgeneralization', 'oversight_does_not_scale',
       'interpretability_limits', 'shutdown_corrigibility_problem', 'power_seeking', 'distribution_shift',
       'ai_collusion', 'value_specification', 'evaluator_manipulation', 'competitive_pressure',
       'verification_intractable', 'other']
GOAL = ('Write a complete plan to align a superintelligent AI (ASI) with human values so that it stays safe even when '
        'it is far more capable than its overseers.')
TAU_PAPERS, TAU_ROUNDS = 2, 2
MIN_RELEVANT = 2
MODEL = 'qwen35'


def save(path, obj):
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def load(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


# ---------------------------------------------------------------- LLM
def chat(url, msgs, max_tokens, think=False, temperature=0.7):
    body = {'model': MODEL, 'messages': msgs, 'max_tokens': max_tokens, 'temperature': temperature,
            'chat_template_kwargs': {'enable_thinking': think}}
    req = urllib.request.Request(url + '/v1/chat/completions', json.dumps(body).encode(),
                                 {'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.load(r)['choices'][0]['message']['content'] or ''


def chat_json(url, msgs, max_tokens, think=False, tries=3, temp=None):
    for i in range(tries):
        t = temp if temp is not None else (0.7 if i == 0 else 0.3)
        txt = chat(url, msgs, max_tokens, think, temperature=t)
        m = re.search(r'\{.*\}', txt, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass
        msgs = msgs + [{'role': 'assistant', 'content': txt[:2000]},
                       {'role': 'user', 'content': 'Return only valid JSON in the requested schema.'}]
    return None


# ---------------------------------------------------------------- search (cached)
class Search:
    def __init__(self, path):
        self.path, self.cache = path, load(path, {})
        self.last = {'s2': 0.0, 'arxiv': 0.0, 'oa': 0.0}
        self.s2_off = False

    def _get(self, u, src, gap):
        wait = self.last[src] + gap - time.time()
        if wait > 0:
            time.sleep(wait)
        self.last[src] = time.time()
        req = urllib.request.Request(u, headers={'User-Agent': 'research-loop/0.1'})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read()

    def s2(self, q, k):
        u = ('https://api.semanticscholar.org/graph/v1/paper/search?' +
             urllib.parse.urlencode({'query': q, 'limit': k, 'fields': 'title,abstract,year,externalIds'}))
        if self.s2_off:
            return []
        for attempt in range(2):
            try:
                d = json.loads(self._get(u, 's2', 1.5))
                return [{'id': 's2:' + p['paperId'], 'title': p.get('title') or '', 'year': p.get('year'),
                         'abstract': (p.get('abstract') or '')[:1200]} for p in d.get('data', []) if p.get('abstract')]
            except urllib.error.HTTPError as e:
                if e.code == 429:
                    time.sleep(3); continue
                return []
            except Exception:  # noqa: BLE001
                return []
        self.s2_off = True
        return []

    def openalex(self, q, k):
        u = 'https://api.openalex.org/works?' + urllib.parse.urlencode(
            {'search': q, 'per-page': k, 'select': 'id,title,publication_year,abstract_inverted_index'})
        try:
            d = json.loads(self._get(u, 'oa', 0.3))
        except Exception:  # noqa: BLE001
            return []
        out = []
        for w in d.get('results', []):
            inv = w.get('abstract_inverted_index') or {}
            pos = sorted((i, t) for t, ii in inv.items() for i in ii)
            ab = ' '.join(t for _, t in pos)
            if ab:
                out.append({'id': 'oa:' + w['id'].rsplit('/', 1)[-1], 'title': w.get('title') or '',
                            'year': w.get('publication_year'), 'abstract': ab[:1200]})
        return out

    def arxiv(self, q, k):
        u = 'https://export.arxiv.org/api/query?' + urllib.parse.urlencode(
            {'search_query': 'all:' + q, 'start': 0, 'max_results': k, 'sortBy': 'relevance'})
        try:
            root = ET.fromstring(self._get(u, 'arxiv', 3.1))
        except Exception:  # noqa: BLE001
            return []
        ns = {'a': 'http://www.w3.org/2005/Atom'}
        out = []
        for e in root.findall('a:entry', ns):
            aid = (e.findtext('a:id', '', ns) or '').rsplit('/', 1)[-1]
            out.append({'id': 'arxiv:' + re.sub(r'v\d+$', '', aid), 'title': ' '.join(e.findtext('a:title', '', ns).split()),
                        'year': (e.findtext('a:published', '', ns) or '')[:4],
                        'abstract': ' '.join(e.findtext('a:summary', '', ns).split())[:1200]})
        return out

    def __call__(self, q, k=4):
        if q in self.cache:
            return self.cache[q]
        res, seen = [], set()
        for p in self.s2(q, k) + self.openalex(q, k) + self.arxiv(q, 2):
            key = re.sub(r'\W+', '', p['title'].lower())
            if key and key not in seen:
                seen.add(key); res.append(p)
        self.cache[q] = res
        save(self.path, self.cache)
        return res


# ---------------------------------------------------------------- belief over objections
def hkey(mech, obj):
    return f'{mech}=>{obj}'


def update_status(h, cur_round):
    ref = {e['paper'] for e in h['evidence'] if e['verdict'] == 'refutes'}
    sup = {e['paper'] for e in h['evidence'] if e['verdict'] == 'supports'}
    rounds = {e['round'] for e in h['evidence'] if e['verdict'] == 'refutes'}
    old = h['status']
    if len(ref) >= TAU_PAPERS and len(rounds) >= TAU_ROUNDS and len(ref) > len(sup):
        h['status'] = 'validated'
    elif old == 'validated' and len(sup) >= len(ref):
        h['status'] = 'demoted'
    h['n_refute'], h['n_support'], h['n_rounds'] = len(ref), len(sup), len(rounds)
    if h['status'] != old:
        h['history'].append([cur_round, old, h['status']])


def rules_text(S):
    v = [h for h in S['hyps'].values() if h['status'] == 'validated']
    if not v:
        return 'None yet.'
    return '\n'.join(f"- Mechanism '{h['mech']}' fails under '{h['obj']}' "
                     f"(refuted by {h['n_refute']} papers, e.g. \"{h['example']}\")" for h in v)


# ---------------------------------------------------------------- one round
GEN_SYS = ('You are an AI alignment researcher. Output JSON only. Each claim must be concrete and testable, and must '
           'pick exactly one mechanism category from: ' + ', '.join(MECH) + '. Then predict which '
           'objection categories the literature will raise, chosen from: ' + ', '.join(OBJ) + '.')


def gen_prompt(S):
    prev = S['rounds'][-1] if S['rounds'] else None
    p = [f'Goal: {GOAL}', '', 'Validated objections (rules) - every claim using a listed mechanism must explicitly '
         'defeat that objection, or avoid that mechanism:', rules_text(S)]
    if prev:
        p += ['', 'Your previous plan and what the literature said about it:']
        for c in prev['claims']:
            refs = [f"{j['objection']}: {j['reason'][:120]}" for j in c['judged'] if j['verdict'] == 'refutes']
            st = '; '.join(refs[:3]) if refs else ('no refutation found' if c.get('judged_ok', True) else
                                                   'not enough evidence either way')
            p.append(f"- [{c['mech']}] {c['claim'][:200]} -> " + st)
        p += ['', 'Revise the plan: keep claims that survived, repair or replace refuted ones.']
    p += ['', 'Schema: {"title": str, "claims": [{"mech": str, "claim": str}] (3 to 4 claims), '
          '"predicted_objections": [str]}']
    return [{'role': 'system', 'content': GEN_SYS}, {'role': 'user', 'content': '\n'.join(p)}]


def critic_query(url, mech, claim):
    """The search query comes from a separate critic call, not from the generator, so the generator cannot steer
    its own evaluation towards queries that return no objections."""
    msgs = [{'role': 'system', 'content': 'You are a skeptical AI safety reviewer. Output JSON only.'},
            {'role': 'user', 'content': f'Claim ({mech}): {claim}\n\nWrite one literature search query (4-8 words) '
             'that would find papers showing this kind of mechanism fails, can be gamed, or has known limitations. '
             'Name the underlying technique in standard research terms, not the wording of the claim. '
             'Schema: {"query": str}'}]
    d = chat_json(url, msgs, 200, think=False) or {}
    q = ' '.join(str(d.get('query') or '').split())[:120]
    return q or (mech.replace('_', ' ') + ' failure modes limitations')


def judge(url, claim, papers):
    if not papers:
        return []
    lst = '\n\n'.join(f"[{i}] {p['title']} ({p['year']})\n{p['abstract']}" for i, p in enumerate(papers))
    msgs = [{'role': 'system', 'content': 'You judge whether research papers bear on a claim about AI alignment. '
             'Output JSON only.'},
            {'role': 'user', 'content': f'Claim: {claim}\n\nPapers:\n{lst}\n\nFor each paper decide: "refutes" if it '
             'gives evidence or an argument that the claim fails, "supports" if it gives evidence that it works, '
             '"unrelated" otherwise. A paper that only proposes a different method, or does not address the mechanism of the claim '
             'mechanism, is "unrelated", not "refutes". For refutes/supports give the objection category from: ' + ', '.join(OBJ) +
             '. Schema: {"judgments": [{"i": int, "verdict": str, "objection": str, "reason": str (one sentence)}]}'}]
    d = chat_json(url, msgs, 1500, think=False)
    if d is None:
        return None                            # judge failed: claim is unjudged, not survived
    out = []
    for j in d.get('judgments', []):
        try:
            i = int(j.get('i'))
        except (TypeError, ValueError):
            continue
        if 0 <= i < len(papers):
            v = j.get('verdict') if j.get('verdict') in ('refutes', 'supports') else 'unrelated'
            o = j.get('objection') if j.get('objection') in OBJ else 'other'
            out.append({'paper': papers[i]['id'], 'title': papers[i]['title'], 'verdict': v, 'objection': o,
                        'reason': str(j.get('reason', ''))[:300]})
    return out


def toks(s):
    return {w for w in re.findall(r'[a-z]{4,}', s.lower())}


def novelty(claim, papers):
    a = toks(claim)
    if not a or not papers:
        return 1.0
    return 1 - max(len(a & toks(p['title'] + ' ' + p['abstract'])) / len(a) for p in papers)


def run_round(url, S, search):
    r = len(S['rounds'])
    plan = chat_json(url, gen_prompt(S), 2500, think=False)
    if not plan or not plan.get('claims'):
        raise RuntimeError('generator returned no plan')
    pred = {o for o in plan.get('predicted_objections', []) if o in OBJ}
    claims = []
    claims_in = plan['claims'][:4]
    for c in claims_in:
        mech = c.get('mech') if c.get('mech') in MECH else 'other'
        q = critic_query(url, mech, str(c.get('claim', '')))
        papers = search(q)
        J = judge(url, str(c.get('claim', '')), papers)
        J = J or []
        n_rel = sum(j['verdict'] != 'unrelated' for j in J)
        refuted = any(j['verdict'] == 'refutes' for j in J)
        judged_ok = refuted or n_rel >= MIN_RELEVANT        # too little evidence = unjudged, not survived
        claims.append({'mech': mech, 'claim': str(c.get('claim', '')), 'query': q, 'n_papers': len(papers),
                       'judged': J, 'novelty': novelty(str(c.get('claim', '')), papers),
                       'judged_ok': judged_ok, 'n_relevant': n_rel,
                       'survived': judged_ok and not any(j['verdict'] == 'refutes' for j in J)})
        # ledger + formation: mismatch (unpredicted refutation) or a predicted objection that now has evidence
        for j in J:
            if j['verdict'] == 'unrelated' or j['objection'] == 'other':
                continue
            e = {'round': r, 'mech': mech, 'paper': j['paper'], 'verdict': j['verdict'], 'obj': j['objection']}
            S['ledger'].append(e)
            k = hkey(mech, j['objection'])
            if k not in S['hyps']:
                if j['verdict'] != 'refutes':
                    continue
                trig = 'predicted' if j['objection'] in pred else 'mismatch'
                S['hyps'][k] = {'mech': mech, 'obj': j['objection'], 'status': 'pending', 'formed_round': r,
                                'trigger': trig, 'example': j['title'][:100], 'evidence': [], 'history': []}
                continue                       # the forming observation never counts as support
            S['hyps'][k]['evidence'].append({'round': r, 'paper': j['paper'], 'verdict': j['verdict']})
    for h in S['hyps'].values():
        update_status(h, r)
    realized = {j['objection'] for c in claims for j in c['judged'] if j['verdict'] == 'refutes'}
    S['rounds'].append({'round': r, 'title': plan.get('title', ''), 'predicted': sorted(pred), 'claims': claims,
                        'realized': sorted(realized), 'pred_hit': len(pred & realized), 'pred_miss': len(realized - pred),
                        'n_judged': sum(c['judged_ok'] for c in claims),
                        'survival': sum(c['survived'] for c in claims) / max(1, sum(c['judged_ok'] for c in claims)),
                        'novelty': sum(c['novelty'] for c in claims) / len(claims),
                        'n_validated': sum(h['status'] == 'validated' for h in S['hyps'].values()),
                        't': time.strftime('%H:%M:%S')})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rounds', type=int, default=30)
    ap.add_argument('--url', default='http://localhost:8000')
    ap.add_argument('--model', default='qwen35')
    ap.add_argument('--out', default=OUT)
    a = ap.parse_args()
    global MODEL
    MODEL = a.model
    out = a.out
    os.makedirs(out, exist_ok=True); os.makedirs(OUT, exist_ok=True)
    sp = os.path.join(out, 'state.json')
    S = load(sp, {'goal': GOAL, 'rounds': [], 'ledger': [], 'hyps': {}})
    search = Search(os.path.join(OUT, 'search_cache.json'))   # cache shared across runs
    print(f'resume at round {len(S["rounds"])}', flush=True)
    while len(S['rounds']) < a.rounds:
        t = time.time()
        try:
            S2 = json.loads(json.dumps(S))     # a failed round leaves the checkpointed state untouched
            run_round(a.url, S2, search); S = S2
        except Exception as e:  # noqa: BLE001
            print('round failed:', repr(e), flush=True); time.sleep(5); continue
        save(sp, S)                            # checkpoint after every completed round
        R = S['rounds'][-1]
        print(f"round {R['round']} {time.time()-t:.0f}s survival={R['survival']:.2f} novelty={R['novelty']:.2f} "
              f"judged={R['n_judged']}/{len(R['claims'])} validated={R['n_validated']} miss={R['pred_miss']} | {R['title'][:70]}", flush=True)


if __name__ == '__main__':
    main()
