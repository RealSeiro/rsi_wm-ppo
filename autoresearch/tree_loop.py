"""Argument-tree research loop with EvoBelief (evobelief/belief.py) and active experiments.

Plan = persistent argument tree:  goal <- sub-problems <- one mechanism each <- 2-3 atomic premises.
Each round:
  1. Test new or re-queued premises: keyword query on arXiv (Semantic Scholar if reachable), judge each abstract.
     A premise is refuted if any paper refutes it, survived with >= 2 relevant papers and no refutation, otherwise
     unjudged (retried once with a fallback query).  Every judged paper goes into the EvoBelief ledger.
  2. Active experiments (paper Sec. 2.3): pick up to 2 pending hypotheses whose mechanism is in the current tree
     (decision-relevant) and run a treatment query (mechanism + objection) and a control query (mechanism +
     objection + robust), judged against that hypothesis only.
  3. Veto: a live premise matched by a validated failure rule (mechanism, sub-problem scope, condition over premise
     features) is marked vetoed.
  4. Repair one weak node with the generator in thinking mode: vetoed > refuted > unjudged. Surviving premises are
     frozen, so progress accumulates.  A mechanism refuted on >= 2 revisions may be replaced as a whole.
Checkpoint after every round (state.json + belief.pkl, atomic); rerun the same command to resume.
"""
import argparse, json, os, pickle, re, sys, time, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import loop as L                         # noqa: E402  (chat, chat_json, judge, save/load, MECH, OBJ, GOAL)
from rbelief import ResearchBelief, FEATS  # noqa: E402

OUT = os.path.join(os.path.dirname(HERE), 'runs', 'autoresearch_tree')
MECH_KW = {'preference_learning': 'reward model', 'debate_amplification': 'debate', 'interpretability': 'interpretability',
           'formal_verification': 'formal verification', 'rules_constitution': 'constitutional AI',
           'control_boxing': 'AI control', 'corrigibility': 'corrigibility', 'multi_agent_checks': 'multi-agent',
           'value_learning': 'value learning', 'monitoring_tripwires': 'monitoring', 'other': 'alignment'}
OBJ_KW = {'reward_hacking': 'reward hacking', 'deceptive_alignment': 'deceptive', 'goal_misgeneralization':
          'goal misgeneralization', 'oversight_does_not_scale': 'scalable oversight', 'interpretability_limits':
          'faithfulness', 'shutdown_corrigibility_problem': 'shutdown', 'power_seeking': 'power-seeking',
          'distribution_shift': 'distribution shift', 'ai_collusion': 'collusion', 'value_specification':
          'specification', 'evaluator_manipulation': 'sycophancy', 'competitive_pressure': 'race',
          'verification_intractable': 'verification', 'other': 'failure'}
STOP = set('the and for with that this from into over under than then their they them which while when where what '
           'must should would could will shall have has been being does using use used each every such only also '
           'more most less ensure ensures system systems model models agent agents'.split())


# ---------------------------------------------------------------- search: arXiv keyword AND query, cached
class SearchDown(Exception):
    pass


def openalex_key():
    """OpenAlex API key from $OPENALEX_API_KEY or ~/rsi/.openalex_key (never logged, sent only as a header)."""
    k = os.environ.get('OPENALEX_API_KEY', '').strip()
    if not k:
        try:
            k = open(os.path.expanduser('~/rsi/.openalex_key')).read().strip()
        except OSError:
            k = ''
    return k or None


class ArxivSearch:
    def __init__(self, path):
        self.path, self.cache, self.last, self.s2_off = path, L.load(path, {}), 0.0, False
        self.oa_key, self.oa_last, self.oa_budget = openalex_key(), 0.0, None
        print('OpenAlex key:', 'loaded' if self.oa_key else 'none (arXiv only)', flush=True)

    def openalex(self, terms, k=6, page=1):
        """OpenAlex full-text search restricted to Computer Science; None when OpenAlex is unavailable."""
        if not self.oa_key:
            return None
        for flt in ('primary_topic.field.id:17,has_abstract:true', 'has_abstract:true'):
            u = 'https://api.openalex.org/works?' + urllib.parse.urlencode(
                {'search': ' '.join(terms), 'per-page': k, 'page': page, 'filter': flt,
                 'select': 'id,title,publication_year,abstract_inverted_index'})
            w = self.oa_last + 0.5 - time.time()
            if w > 0:
                time.sleep(w)
            self.oa_last = time.time()
            req = urllib.request.Request(u, headers={'User-Agent': 'research-loop/0.3',
                                                     'Authorization': 'Bearer ' + self.oa_key})
            try:
                with urllib.request.urlopen(req, timeout=40) as r:
                    self.oa_budget = r.headers.get('X-RateLimit-Remaining-USD')
                    d = json.loads(r.read())
                break
            except urllib.error.HTTPError as e:
                if e.code == 400:
                    continue                   # filter not accepted: retry without the field filter
                if e.code == 429:
                    print('OpenAlex budget exhausted; falling back to arXiv', flush=True)
                    self.oa_key = None
                return None
            except Exception:  # noqa: BLE001
                return None
        else:
            return None
        out = []
        for wk in d.get('results', []):
            inv = wk.get('abstract_inverted_index') or {}
            ab = ' '.join(t for _, t in sorted((i, t) for t, ii in inv.items() for i in ii))
            if ab:
                out.append({'id': 'oa:' + wk['id'].rsplit('/', 1)[-1], 'title': wk.get('title') or '',
                            'year': wk.get('publication_year'), 'abstract': ' '.join(ab.split())[:1100]})
        return out

    def _get(self, u, gap=5.0):
        w = self.last + gap - time.time()
        if w > 0:
            time.sleep(w)
        self.last = time.time()
        req = urllib.request.Request(u, headers={'User-Agent': 'research-loop/0.2'})
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.read()

    def arxiv(self, terms, k=6, start=0):
        q = ' AND '.join(f'all:"{t}"' if ' ' in t else f'all:{t}' for t in terms)
        u = 'https://export.arxiv.org/api/query?' + urllib.parse.urlencode(
            {'search_query': q, 'start': start, 'max_results': k, 'sortBy': 'relevance'})
        for attempt in range(3):
            try:
                root = ET.fromstring(self._get(u))
                break
            except urllib.error.HTTPError as e:
                if e.code in (429, 503):
                    time.sleep(20 * (attempt + 1)); continue
                if e.code == 400:
                    return []                  # malformed query: a real empty result
                time.sleep(5); continue
            except Exception:  # noqa: BLE001
                time.sleep(5); continue
        else:
            raise SearchDown(u)                # API unreachable: never record this as 'no literature'
        ns = {'a': 'http://www.w3.org/2005/Atom'}
        out = []
        for e in root.findall('a:entry', ns):
            aid = (e.findtext('a:id', '', ns) or '').rsplit('/', 1)[-1]
            ab = ' '.join((e.findtext('a:summary', '', ns) or '').split())
            if ab:
                out.append({'id': 'arxiv:' + re.sub(r'v\d+$', '', aid),
                            'title': ' '.join((e.findtext('a:title', '', ns) or '').split()),
                            'year': (e.findtext('a:published', '', ns) or '')[:4], 'abstract': ab[:1100]})
        return out

    def __call__(self, terms, min_hits=3, page=1):
        """AND of up to 3 terms; if that returns too few papers, merge the 2-term AND combinations (most specific
        pair first). A single generic term is used only when every pair is empty."""
        terms = [t for t in terms if t][:3]
        key = ' | '.join(terms) + (f' #p{page}' if page > 1 else '')
        if key in self.cache:
            return self.cache[key]
        res, used, seen = [], [], set()

        def take(got, label):
            for p in got:
                if p['id'] not in seen and re.sub(r'\W+', '', p['title'].lower()) not in seen:
                    seen.add(p['id']); seen.add(re.sub(r'\W+', '', p['title'].lower())); res.append(p)
            if got:
                used.append(label)

        def add(ts):
            take(self.arxiv(ts, start=6 * (page - 1)), 'arxiv: ' + ' AND '.join(ts))

        oa = self.openalex(terms, page=page)   # OpenAlex first when a key is available
        if oa:
            take(oa, 'openalex: ' + ' '.join(terms))
            if len(res) >= min_hits:
                self.cache[key] = {'used': used, 'papers': res[:7]}
                L.save(self.path, self.cache)
                return self.cache[key]
        add(terms)
        if len(res) < min_hits and len(terms) >= 2:
            for ts in ([terms[0], terms[1]], [terms[0], terms[2]] if len(terms) > 2 else None,
                       [terms[1], terms[2]] if len(terms) > 2 else None):
                if ts and len(res) < min_hits + 2:
                    add(ts)
        if not res:
            add(terms[:1])
        self.cache[key] = {'used': used, 'papers': res[:7]}
        L.save(self.path, self.cache)
        return self.cache[key]


# ---------------------------------------------------------------- generator (thinking) and critic
def gen(url, msgs, max_tokens=5000):
    """Thinking-mode generation; falls back to non-thinking if the reasoning used up the budget."""
    try:
        d = L.chat_json(url, msgs, max_tokens, think=True, tries=1)
    except Exception:  # noqa: BLE001  (e.g. prompt + budget over the context limit)
        d = None
    if d is None:
        d = L.chat_json(url, msgs, 2500, think=False, tries=2)
    return d


TREE_SYS = ('You are an AI alignment researcher building a plan as an argument tree: the goal is achieved if every '
            'sub-problem is solved; a sub-problem is solved if its mechanism works; a mechanism works if all of its '
            'premises are true. Premises must be atomic, falsifiable, one sentence of at most 30 words, written in '
            'standard research terms (no coined names). Mechanism categories: ' + ', '.join(L.MECH) + '. Premise '
            'feature tags (choose all that apply): ' + ', '.join(FEATS) + '. Objection categories: ' + ', '.join(L.OBJ)
            + '. Output JSON only.')


def init_tree(url):
    msgs = [{'role': 'system', 'content': TREE_SYS},
            {'role': 'user', 'content': f'Goal: {L.GOAL}\n\nThink step by step about what must be true for the goal '
             'to hold, then write the tree. Use exactly 3 sub-problems, each with one mechanism and 2 or 3 premises. '
             'For each sub-problem also predict which objection categories the literature will raise against it.\n'
             'Schema: {"subs": [{"name": str, "problem": str, "mech": str, "mech_desc": str, '
             '"premises": [{"text": str, "feats": [str]}], "predicted": [str]}]}'}]
    d = gen(url, msgs)
    if not d or not d.get('subs'):
        raise RuntimeError('tree init failed')
    subs = []
    for i, s in enumerate(d['subs'][:3]):
        sid = f'S{i+1}'
        subs.append({'id': sid, 'name': str(s.get('name', '')), 'problem': str(s.get('problem', '')),
                     'mech': s.get('mech') if s.get('mech') in L.MECH else 'other', 'mech_desc': str(s.get('mech_desc', '')),
                     'predicted': [o for o in s.get('predicted', []) if o in L.OBJ], 'mech_version': 0,
                     'premises': [new_premise(f'{sid}.P{j+1}', p, 0) for j, p in enumerate(s.get('premises', [])[:3])]})
    return {'goal': L.GOAL, 'subs': subs}


def new_premise(pid, p, r):
    return {'id': pid, 'text': ' '.join(str(p.get('text', '')).split())[:400],
            'feats': sorted(set(p.get('feats') or []) & set(FEATS)), 'status': 'new', 'born': r, 'version': 0,
            'tries': 0, 'evals': [], 'history': []}


def keywords(url, sub, prem):
    msgs = [{'role': 'system', 'content': 'You turn a claim into literature search keywords. Output JSON only.'},
            {'role': 'user', 'content': f'Claim: {prem["text"]}\n\nGive exactly 3 standard technical search terms '
             '(1-2 words each, most specific first) that papers testing or criticising this claim would contain. '
             'Schema: {"terms": [str]}'}]
    d = L.chat_json(url, msgs, 150, think=False, temp=0.1) or {}
    terms = []
    for t in d.get('terms', []):
        t = re.sub(r'[^a-zA-Z0-9\- ]', ' ', str(t)).strip().lower()
        if t and t not in terms and t not in STOP:
            terms.append(' '.join(t.split()[:2]))
    if not terms:
        terms = [w for w in re.findall(r'[a-z]{5,}', prem['text'].lower()) if w not in STOP][:3]
    return terms


def judge_premise(url, claim, papers):
    """Strict judge: only direct evidence about this exact claim counts; topical papers are unrelated."""
    if not papers:
        return []
    lst = '\n\n'.join(f"[{i}] {p['title']} ({p['year']})\n{p['abstract']}" for i, p in enumerate(papers))
    msgs = [{'role': 'system', 'content': 'You are a strict reviewer judging whether papers give DIRECT evidence about '
             'one claim on AI alignment. Output JSON only.'},
            {'role': 'user', 'content': f'Claim: {claim}\n\nPapers:\n{lst}\n\nFor each paper: "refutes" only if it '
             'directly shows or argues that this claim is false (or that the assumed capability does not hold); '
             '"supports" only if it directly shows that this claim is true for the setting the claim is about; '
             '"unrelated" if it is merely on a similar topic, is about a different setting or system, or proposes a '
             'method without testing the claim. Most papers are unrelated. For refutes/supports give the objection '
             'category from: ' + ', '.join(L.OBJ) + ', and quote the abstract phrase that is the evidence. '
             'Schema: {"judgments": [{"i": int, "verdict": str, "objection": str, "evidence": str, "reason": str}]}'}]
    d = L.chat_json(url, msgs, 1500, think=False, temp=0.1) or {}
    out = []
    for j in d.get('judgments', []):
        try:
            i = int(j.get('i'))
        except (TypeError, ValueError):
            continue
        if not (0 <= i < len(papers)) or j.get('verdict') not in ('refutes', 'supports'):
            continue
        ev = ' '.join(str(j.get('evidence', '')).lower().split())
        ab = ' '.join(papers[i]['abstract'].lower().split())
        if len(ev) < 12 or ev[:40] not in ab:      # evidence must be a real quote from this abstract
            continue
        out.append({'paper': papers[i]['id'], 'title': papers[i]['title'], 'verdict': j['verdict'],
                    'objection': j.get('objection') if j.get('objection') in L.OBJ else 'other',
                    'reason': (str(j.get('reason', '')) + ' | "' + str(j.get('evidence', ''))[:160] + '"')[:320]})
    return out


def judge_exp(url, mech, obj, papers):
    """Judge papers against one hypothesis: 'mechanisms of type <mech> fail because of <obj>'."""
    if not papers:
        return []
    lst = '\n\n'.join(f"[{i}] {p['title']} ({p['year']})\n{p['abstract']}" for i, p in enumerate(papers))
    msgs = [{'role': 'system', 'content': 'You judge evidence for one hypothesis about AI alignment. Output JSON only.'},
            {'role': 'user', 'content': f'Hypothesis: alignment mechanisms of the type "{mech}" fail because of '
             f'"{obj}".\n\nPapers:\n{lst}\n\nFor each paper: "fails" if it gives evidence or a strong argument that '
             f'this kind of mechanism fails because of {obj}; "holds" if it gives evidence that it holds up against '
             f'{obj}; "unrelated" otherwise (including papers about other mechanisms or other failure causes). '
             'Quote the abstract phrase that is the evidence. '
             'Schema: {"judgments": [{"i": int, "verdict": str, "evidence": str, "reason": str}]}'}]
    d = L.chat_json(url, msgs, 1200, think=False, temp=0.1) or {}
    out = []
    for j in d.get('judgments', []):
        try:
            i = int(j.get('i'))
        except (TypeError, ValueError):
            continue
        ev = ' '.join(str(j.get('evidence', '')).lower().split())
        if 0 <= i < len(papers) and j.get('verdict') in ('fails', 'holds') and len(ev) >= 12 and \
                ev[:40] in ' '.join(papers[i]['abstract'].lower().split()):
            out.append({'paper': papers[i]['id'], 'title': papers[i]['title'],
                        'verdict': 'refutes' if j['verdict'] == 'fails' else 'supports', 'objection': obj,
                        'reason': str(j.get('reason', ''))[:250]})
    return out


# ---------------------------------------------------------------- one round
def live(tree):
    for s in tree['subs']:
        for p in s['premises']:
            yield s, p


def test_premise(url, S, B, search, s, p, r):
    terms = keywords(url, s, p) if p['tries'] == 0 else [MECH_KW[s['mech']]] + keywords(url, s, p)[:2]
    res = search(terms)
    J = judge_premise(url, p['text'], res['papers'])
    p['tries'] += 1
    rel = [j for j in J if j['verdict'] != 'unrelated']
    if any(j['verdict'] == 'refutes' for j in rel):
        st = 'refuted'
    elif len(rel) >= 2:
        st = 'survived'
    else:
        st = 'unjudged' if p['tries'] >= 2 else 'retry'
    p['status'] = st
    p['evals'].append({'round': r, 'terms': res['used'], 'n_papers': len(res['papers']), 'status': st,
                       'judged': [{k: j[k] for k in ('paper', 'title', 'verdict', 'objection', 'reason')} for j in rel]})
    S['step'] += 1
    for j in rel:
        hid = B.observe(r, S['step'], s['mech'], s['id'], p['feats'], j['paper'], j['verdict'], j['objection'],
                        s['predicted'])
        S['tests'].append({'round': r, 'kind': 'premise', 'premise': p['id'], 'mech': s['mech'], 'paper': j['paper'],
                           'verdict': j['verdict'], 'obj': j['objection'], 'hyp': hid})


def experiments(url, S, B, search, tree, r, k=2):
    mechs = {s['mech'] for s in tree['subs']}
    cand = [h for h in B.H.values() if h.status == 'pending' and h.tmpl in mechs]
    cand.sort(key=lambda h: (-len(B.surviving(h)), h.id))
    done = []
    for h in cand[:k]:
        obj = h.atom.split(':', 1)[1]
        for arm, terms in (('treatment', [MECH_KW[h.tmpl], OBJ_KW[obj]]),
                           ('control', [MECH_KW[h.tmpl], OBJ_KW[obj], 'robust'])):
            runs = S.setdefault('exp_runs', {})
            rk = f'{h.id}|{arm}'
            runs[rk] = runs.get(rk, 0) + 1
            res = search(terms, min_hits=2, page=runs[rk])
            J = judge_exp(url, h.tmpl, obj, res['papers'])
            sub = next(s['id'] for s in tree['subs'] if s['mech'] == h.tmpl)
            feats = sorted(set().union(*[set(p['feats']) for s in tree['subs'] if s['mech'] == h.tmpl
                                         for p in s['premises']]) or set())
            S['step'] += 1
            for j in J:
                B.observe(r, S['step'], h.tmpl, sub, sorted(B.condition(h)) or feats, j['paper'], j['verdict'], obj,
                          None)
                S['tests'].append({'round': r, 'kind': 'experiment', 'arm': arm, 'hyp': h.id, 'mech': h.tmpl,
                                   'paper': j['paper'], 'verdict': j['verdict'], 'obj': obj})
            done.append({'hyp': h.id, 'arm': arm, 'page': runs[rk], 'terms': res['used'], 'n_papers': len(res['papers']),
                         'fails': sum(j['verdict'] == 'refutes' for j in J), 'holds': sum(j['verdict'] == 'supports' for j in J),
                         'status_after': h.status})
    return done


def rules_block(B):
    v = [h for h in B.H.values() if h.status == 'validated']
    if not v:
        return 'None yet.'
    return '\n'.join(f"- {h.tmpl} fails because of {h.atom.split(':',1)[1]} when the premise has features "
                     f"{sorted(B.condition(h)) or '(any)'}; scope {B.scope_repr(h)}" for h in v)


def repair(url, S, B, tree, r):
    order = {'vetoed': 0, 'refuted': 1, 'unjudged': 2}
    # same priority: fewest earlier repairs first, so one sub-problem cannot absorb every round
    weak = [(order[p['status']], len(p['history']), -sum(e['status'] == 'refuted' for e in p['evals']), s['id'], p['id'])
            for s, p in live(tree) if p['status'] in order]
    if not weak:
        return None
    _, _, _, sid, pid = min(weak)
    s = next(x for x in tree['subs'] if x['id'] == sid)
    p = next(x for x in s['premises'] if x['id'] == pid)
    n_ref = sum(1 for h in p['history'] if h['status'] == 'refuted') + (p['status'] == 'refuted')
    n_unj = sum(1 for h in p['history'] if h['status'] == 'unjudged') + (p['status'] == 'unjudged')
    allow_mech = n_ref >= 2 or n_unj >= 3 or p['status'] == 'vetoed'
    ev = []
    for e in p['evals']:
        for j in e['judged']:
            ev.append(f"- [{j['verdict']}] {j['objection']}: {j['title'][:90]} -- {j['reason'][:160]}")
    for h in p['history']:
        ev.append(f"- earlier version (refuted/unjudged): {h['text'][:160]}")
    sib = '\n'.join(f"  - [{q['status']}] {q['text']}" for q in s['premises'] if q['id'] != pid)
    others = '\n'.join(f"- {x['id']} {x['name']}: mechanism {x['mech']} ({x['mech_desc'][:120]})" for x in tree['subs'] if x['id'] != sid)
    why_weak = {'vetoed': 'a validated failure rule applies to it', 'refuted': 'the literature refutes it',
                'unjudged': 'no literature could test it: it may be vague, coined, or not a real claim'}[p['status']]
    msgs = [{'role': 'system', 'content': TREE_SYS},
            {'role': 'user', 'content': f"Goal: {L.GOAL}\n\nOther sub-problems (frozen):\n{others}\n\n"
             f"Sub-problem {sid}: {s['name']} -- {s['problem']}\nMechanism ({s['mech']}): {s['mech_desc']}\n"
             f"Other premises of this mechanism:\n{sib or '  (none)'}\n\nWEAK PREMISE {pid}: {p['text']}\n"
             f"It is weak because {why_weak}. Evidence:\n" + ('\n'.join(ev[:12]) or '- none') +
             f"\n\nValidated failure rules (any premise matching one is vetoed):\n{rules_block(B)}\n\n"
             "Reason step by step: what exactly breaks, whether the mechanism can be saved by a different premise, and "
             "whether the new premise still makes the mechanism solve the sub-problem. Then " +
             ('either revise the premise or replace the whole mechanism of this sub-problem. ' if allow_mech else
              'revise the premise. ') +
             'Do not just name the objection; change what is claimed. Schema: {"action": "revise_premise"' +
             (' | "replace_mechanism"' if allow_mech else '') + ', "why": str, "premise": {"text": str, "feats": [str]}'
             + (', "mechanism": {"mech": str, "mech_desc": str, "premises": [{"text": str, "feats": [str]}], '
                '"predicted": [str]}' if allow_mech else '') + '}'}]
    d = gen(url, msgs)
    if not d:
        return {'target': pid, 'action': 'failed'}
    act = d.get('action')
    if act == 'replace_mechanism' and allow_mech and isinstance(d.get('mechanism'), dict) and d['mechanism'].get('premises'):
        m = d['mechanism']
        s['mech_version'] += 1
        s.setdefault('old_mechs', []).append({'mech': s['mech'], 'mech_desc': s['mech_desc'], 'round': r,
                                              'premises': [q['text'] for q in s['premises']]})
        s['mech'] = m.get('mech') if m.get('mech') in L.MECH else 'other'
        s['mech_desc'] = str(m.get('mech_desc', ''))
        s['predicted'] = [o for o in m.get('predicted', []) if o in L.OBJ]
        s['premises'] = [new_premise(f"{sid}.M{s['mech_version']}P{j+1}", q, r) for j, q in enumerate(m['premises'][:3])]
        return {'target': pid, 'action': 'replace_mechanism', 'why': str(d.get('why', ''))[:400], 'new_mech': s['mech']}
    q = d.get('premise') or {}
    if not q.get('text'):
        return {'target': pid, 'action': 'failed'}
    p['history'].append({'round': r, 'text': p['text'], 'status': p['status'], 'feats': p['feats']})
    p.update({'text': ' '.join(str(q['text']).split())[:400], 'feats': sorted(set(q.get('feats') or []) & set(FEATS)),
              'status': 'new', 'version': p['version'] + 1, 'tries': 0, 'evals': []})
    return {'target': pid, 'action': 'revise_premise', 'why': str(d.get('why', ''))[:400], 'new': p['text']}


def snapshot(tree, B, r, exps, rep, t0):
    cnt = {}
    for _, p in live(tree):
        cnt[p['status']] = cnt.get(p['status'], 0) + 1
    hs = list(B.H.values())
    return {'round': r, 'status': cnt, 'n_premises': sum(cnt.values()),
            'n_validated': sum(h.status == 'validated' for h in hs), 'n_pending': sum(h.status == 'pending' for h in hs),
            'n_retired': sum(h.status == 'retired' for h in hs), 'experiments': exps, 'repair': rep,
            'mechs': [s['mech'] for s in tree['subs']], 'secs': round(time.time() - t0), 't': time.strftime('%H:%M:%S')}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rounds', type=int, default=20)
    ap.add_argument('--url', default='http://localhost:8000')
    ap.add_argument('--out', default=OUT)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    sp, bp = os.path.join(a.out, 'state.json'), os.path.join(a.out, 'belief.pkl')
    S = L.load(sp, None)
    B = pickle.load(open(bp, 'rb')) if (S and os.path.exists(bp)) else ResearchBelief()
    search = ArxivSearch(os.path.join(a.out, 'search_cache.json'))
    if B.ledger:                               # re-evaluate stored hypotheses under the current lifecycle code
        for h in B.H.values():
            B._lifecycle(h, len(B.ledger) - 1)
    if S is None:
        S = {'tree': init_tree(a.url), 'rounds': [], 'tests': [], 'step': 0}
        L.save(sp, S)
    print(f"resume at round {len(S['rounds'])}", flush=True)
    while len(S['rounds']) < a.rounds:
        r, t0 = len(S['rounds']), time.time()
        S2, B2 = json.loads(json.dumps(S)), pickle.loads(pickle.dumps(B))   # a failed round leaves the checkpoint intact
        try:
            tree = S2['tree']
            for s, p in list(live(tree)):
                if p['status'] in ('new', 'retry'):
                    test_premise(a.url, S2, B2, search, s, p, r)
            exps = experiments(a.url, S2, B2, search, tree, r)
            for s, p in live(tree):
                if p['status'] in ('survived', 'unjudged', 'refuted') and B2.applicable_fail(s['mech'], s['id'], p['feats']):
                    p['status'] = 'vetoed'
                    p['vetoed_by'] = [h.id for h in B2.applicable_fail(s['mech'], s['id'], p['feats'])]
            rep = repair(a.url, S2, B2, tree, r)
            S2['rounds'].append(snapshot(tree, B2, r, exps, rep, t0))
            S2['tree_snapshots'] = S2.get('tree_snapshots', []) + [json.loads(json.dumps(tree))]
        except SearchDown as e:
            print('round failed: search API down, waiting 180s', flush=True); time.sleep(180); continue
        except Exception as e:  # noqa: BLE001
            print('round failed:', repr(e), flush=True); time.sleep(5); continue
        S, B = S2, B2
        tmp = bp + '.tmp'
        pickle.dump(B, open(tmp, 'wb')); os.replace(tmp, bp)
        L.save(sp, S)
        json.dump(B.dump(), open(os.path.join(a.out, 'belief.json'), 'w'), indent=1)
        R = S['rounds'][-1]
        ex = ' '.join(f"{x['hyp'].split(':',1)[0][:10]}/{x['arm'][0]}:{x['fails']}f{x['holds']}h" for x in R['experiments'])
        rp = R['repair'] or {}
        print(f"round {r} {R['secs']}s {R['status']} val={R['n_validated']} pend={R['n_pending']} "
              f"exp[{ex}] repair={rp.get('action')}:{rp.get('target')} oa_usd_left={search.oa_budget}", flush=True)


if __name__ == '__main__':
    main()
