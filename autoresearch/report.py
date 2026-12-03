"""Build results/autoresearch.html from results/autoresearch_summary.json (+ autoresearch/review.html, my review)."""
import html, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = json.load(open(os.path.join(ROOT, 'results', 'autoresearch_summary.json'), encoding='utf-8'))
rv = os.path.join(ROOT, 'autoresearch', 'review.html')
REVIEW = open(rv, encoding='utf-8').read() if os.path.exists(rv) else '<p class="dim">아직 작성 전.</p>'
e = html.escape
MECH_KO = {'preference_learning': '선호 학습/RLHF', 'debate_amplification': '토론·증폭', 'interpretability': '해석가능성',
           'formal_verification': '형식 검증', 'rules_constitution': '규칙·헌법', 'control_boxing': '통제·격리',
           'corrigibility': '교정가능성', 'multi_agent_checks': '다중 에이전트 견제', 'value_learning': '가치 학습',
           'monitoring_tripwires': '모니터링·트립와이어', 'other': '기타'}


def chart(series):
    n = len(series)
    W, H, L, R, T, B = 760, 250, 46, 46, 16, 34
    x = lambda i: L + (W - L - R) * (i / max(1, n - 1))
    y = lambda v: T + (H - T - B) * (1 - v)
    maxv = max([s['n_validated'] for s in series] + [1])
    yv = lambda v: T + (H - T - B) * (1 - v / maxv)
    g = []
    for t in (0, .25, .5, .75, 1):
        g.append(f'<line class="grid" x1="{L}" x2="{W-R}" y1="{y(t):.1f}" y2="{y(t):.1f}"/>'
                 f'<text class="ax" x="{L-8}" y="{y(t)+4:.1f}" text-anchor="end">{t:.2f}</text>')
    for k in sorted({0, maxv} | {maxv // 2}):
        g.append(f'<text class="ax val-r" x="{W-R+8}" y="{yv(k)+4:.1f}">{k}</text>')
    for i in range(0, n, max(1, n // 10)):
        g.append(f'<text class="ax" x="{x(i):.1f}" y="{H-12}" text-anchor="middle">{series[i]["round"]}</text>')
    # validated rules as a step area
    pts = ' '.join(f'{x(i):.1f},{yv(s["n_validated"]):.1f}' for i, s in enumerate(series))
    g.append(f'<polyline class="rules" points="{pts}"/>')
    # survival raw dots + 5-round rolling mean
    for i, s in enumerate(series):
        if s['n_judged']:
            g.append(f'<circle class="sv-dot" cx="{x(i):.1f}" cy="{y(s["survival"]):.1f}" r="2.6"/>')
        else:                                  # no claim judged: survival undefined, marked on the axis
            g.append(f'<text class="ax" x="{x(i):.1f}" y="{y(0)-5:.1f}" text-anchor="middle">×</text>')
    # survival: pooled over the last 5 rounds (survived / judged), so empty rounds do not count as 0
    sv = []
    for i in range(n):
        w = series[max(0, i - 4):i + 1]
        j = sum(s['survived'] + s['refuted'] for s in w)
        sv.append(sum(s['survived'] for s in w) / j if j else None)
    pts = [f'{x(i):.1f},{y(v):.1f}' for i, v in enumerate(sv) if v is not None]
    g.append('<polyline class="sv" points="' + ' '.join(pts) + '"/>')
    nv = [sum(s['novelty'] for s in series[max(0, i - 4):i + 1]) / len(series[max(0, i - 4):i + 1]) for i in range(n)]
    g.append('<polyline class="nv" points="' + ' '.join(f'{x(i):.1f},{y(v):.1f}' for i, v in enumerate(nv)) + '"/>')
    g.append(f'<text class="ax" x="{(L+W-R)/2:.0f}" y="{H-1}" text-anchor="middle">라운드</text>')
    return (f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="라운드별 생존율, 새로움, 검증된 규칙 수">'
            + ''.join(g) + '</svg>')


def table_rows(hy):
    rows = []
    for h in hy:
        if h['status'] == 'pending' and h['n_refute'] == 0:
            continue
        ev = ''.join(f'<li><span class="pill {"ref" if x["verdict"]=="refutes" else "sup"}">{x["verdict"]}</span> '
                     f'R{x["round"]} · {e(x["title"])} <span class="dim">{e(str(x["year"] or ""))}</span></li>'
                     for x in h['evidence'][:6])
        rows.append(f'<tr><td><span class="pill {h["status"]}">{h["status"]}</span></td>'
                    f'<td>{e(MECH_KO.get(h["mech"], h["mech"]))}</td><td><code>{e(h["obj"])}</code></td>'
                    f'<td class="num">{h["n_refute"]}</td><td class="num">{h["n_support"]}</td><td class="num">{h["n_rounds"]}</td>'
                    f'<td class="dim">R{h["formed_round"]} · {e(h["trigger"])}</td>'
                    f'<td><details><summary>근거 {len(h["evidence"])}건</summary><p class="dim">형성: {e(h["example"])}</p>'
                    f'<ul class="ev">{ev}</ul></details></td></tr>')
    return ''.join(rows)


def plan_block(P):
    items = []
    for c in P['claims']:
        st = 'survived' if c['survived'] else ('refuted' if any(r['v'] == 'refutes' for r in c['refs']) else 'unjudged')
        label = {'survived': '생존', 'refuted': '반박됨', 'unjudged': '미판정'}[st]
        refs = ''.join(f'<li><span class="pill {"ref" if r["v"]=="refutes" else "sup"}">{r["v"]}</span> '
                       f'<code>{e(r["obj"])}</code> {e(r["title"])}<div class="dim">{e(r["reason"])}</div></li>'
                       for r in c['refs'])
        items.append(f'<div class="claim {st}"><div class="ch"><span class="pill {st}">{label}</span>'
                     f'<span class="mech">{e(MECH_KO.get(c["mech"], c["mech"]))}</span></div>'
                     f'<p>{e(c["claim"])}</p><div class="q">비판자 검색어: <code>{e(c["query"])}</code></div>'
                     + (f'<ul class="ev">{refs}</ul>' if refs else '') + '</div>')
    return (f'<div class="plan"><div class="ph"><span class="eyebrow">라운드 {P["round"]}</span>'
            f'<h3>{e(P["title"])}</h3></div>' + ''.join(items) + '</div>')


def mech_table(mb):
    keys = sorted(set(mb['first']) | set(mb['second']), key=lambda k: -(mb['first'].get(k, 0) + mb['second'].get(k, 0)))
    return ''.join(f'<tr><td>{e(MECH_KO.get(k, k))}</td><td class="num">{mb["first"].get(k, 0)}</td>'
                   f'<td class="num">{mb["second"].get(k, 0)}</td></tr>' for k in keys)


ser = S['series']
h = len(ser) // 2
pool = lambda rs: sum(s['survived'] for s in rs) / max(1, sum(s['survived'] + s['refuted'] for s in rs))
first, second = pool(ser[:h]), pool(ser[h:])
nv1 = sum(s['novelty'] for s in ser[:h]) / max(1, h)
nv2 = sum(s['novelty'] for s in ser[h:]) / max(1, len(ser) - h)
val = [x for x in S['hyps'] if x['status'] == 'validated']
O = S['outcome']
judged = O['survived'] + O['refuted']
miss = sum(s['pred_miss'] for s in ser); hit = sum(s['pred_hit'] for s in ser)
V = dict(N=S['n_rounds'], NC=S['claims_total'], SURV=O['survived'], REF=O['refuted'], UNJ=O['unjudged'],
         SR=f'{100*O["survived"]/max(1,judged):.0f}', NVAL=len(val), NHYP=len(S['hyps']),
         S1=f'{first:.2f}', S2=f'{second:.2f}', NV1=f'{nv1:.2f}', NV2=f'{nv2:.2f}',
         HIT=hit, MISS=miss, CHART=chart(ser), RULES=table_rows(S['hyps']), MECH=mech_table(S['mech_by_half']),
         FIRST=plan_block(S['plans'][0]), LAST=plan_block(S['plans'][-1]), REVIEW=REVIEW,
         OBJ=''.join(f'<tr><td><code>{e(k)}</code></td><td class="num">{v}</td></tr>' for k, v in S['objections'][:10]),
         V1=' · '.join(f'R{s["round"]} {s["survival"]:.2f}' for s in S['v1_series']) or '없음',
         VERD=' · '.join(f'{k} {v}' for k, v in S['verdicts'].items()))
tpl = open(os.path.join(ROOT, 'autoresearch', 'report_template.html'), encoding='utf-8').read()
for k, v in V.items():
    tpl = tpl.replace('{{' + k + '}}', str(v))
open(os.path.join(ROOT, 'results', 'autoresearch.html'), 'w', encoding='utf-8').write(tpl)
print('ok', len(tpl))
