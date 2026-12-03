"""Build results/autoresearch_tree.html (v3: argument tree + EvoBelief + active experiments)."""
import html, json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T = json.load(open(os.path.join(ROOT, 'results', 'tree_summary.json'), encoding='utf-8'))
V2 = json.load(open(os.path.join(ROOT, 'results', 'autoresearch_summary.json'), encoding='utf-8'))
tpl = open(os.path.join(ROOT, 'autoresearch', 'report_template.html'), encoding='utf-8').read()
STYLE = tpl[tpl.index('<style>'):tpl.index('</style>') + 8]
REVIEW = open(os.path.join(ROOT, 'autoresearch', 'review_tree.html'), encoding='utf-8').read()
e = html.escape
ST_KO = {'survived': '생존', 'refuted': '반박됨', 'unjudged': '미판정', 'retry': '재시도', 'new': '새 전제',
         'vetoed': 'veto됨'}
MECH_KO = {'formal_verification': '형식 검증', 'monitoring_tripwires': '모니터링·트립와이어', 'control_boxing': '통제·격리',
           'value_learning': '가치 학습', 'multi_agent_checks': '다중 에이전트 견제', 'interpretability': '해석가능성',
           'rules_constitution': '규칙·헌법', 'debate_amplification': '토론·증폭', 'corrigibility': '교정가능성',
           'preference_learning': '선호 학습', 'other': '기타'}
pill_cls = {'survived': 'survived', 'refuted': 'refuted', 'vetoed': 'refuted', 'unjudged': 'unjudged',
            'retry': 'unjudged', 'new': 'pending'}


def tree_html(t, final):
    out = []
    for s in t['subs']:
        ps = []
        for p in s['premises']:
            hist = ''
            if final and p['history']:
                hist = ('<details><summary>이전 버전 ' + str(len(p['history'])) + '개</summary><ol class="lineage">' +
                        ''.join(f'<li><span class="pill {pill_cls.get(h["status"], "pending")}">'
                                f'{ST_KO.get(h["status"], h["status"])}</span> R{h["round"]} · {e(h["text"])}</li>'
                                for h in p['history']) + '</ol></details>')
            ev = ''
            if final:
                js = [j for x in p['evals'][-1:] for j in x['judged']]
                if js:
                    ev = '<ul class="ev">' + ''.join(
                        f'<li><span class="pill {"ref" if j["verdict"]=="refutes" else "sup"}">{j["verdict"]}</span> '
                        f'{e(j["title"][:90])}</li>' for j in js) + '</ul>'
            ps.append(f'<div class="claim"><div class="ch"><span class="pill {pill_cls.get(p["status"], "pending")}">'
                      f'{ST_KO.get(p["status"], p["status"])}</span><code>{e(p["id"])}</code>'
                      f'<span class="mech">{e(", ".join(p["feats"]))}</span></div><p>{e(p["text"])}</p>{ev}{hist}</div>')
        old = ''
        if final and s.get('old_mechs'):
            old = '<p class="dim">R' + str(s['old_mechs'][-1]['round']) + '에 메커니즘 교체. 이전 전제: ' + \
                  e(' / '.join(s['old_mechs'][-1]['premises'])) + '</p>'
        out.append(f'<div class="plan"><div class="ph"><span class="eyebrow">{e(s["id"])} · '
                   f'{e(MECH_KO.get(s["mech"], s["mech"]))}</span><h3>{e(s["name"].strip())}</h3>'
                   f'<p class="dim">{e(s["mech_desc"])}</p>{old}</div>' + ''.join(ps) + '</div>')
    return ''.join(out)


def rules_html():
    rows = []
    for h in T['hyps']:
        if h['status'] == 'pending' and not h['evidence']:
            continue
        ev = ''.join(f'<li><span class="pill {"ref" if x["kind"]=="support" else "sup"}">'
                     f'{"지지(실패)" if x["kind"]=="support" else "반례(유지)"}</span> R{x["round"]} · {e(x["paper"])}</li>'
                     for x in h['evidence'])
        rows.append(f'<tr><td><span class="pill {h["status"]}">{h["status"]}</span></td>'
                    f'<td>{e(MECH_KO.get(h["mech"], h["mech"]))} → <code>{e(h["obj"])}</code></td>'
                    f'<td><code>{e(", ".join(h["condition"]) or "-")}</code></td>'
                    f'<td class="num">{h["n_ep"]}</td><td class="num">{h["n_bind"]}</td><td class="num">{h["n_test"]}</td>'
                    f'<td class="num">{h["n_counter"]}</td>'
                    f'<td><details><summary>증거 {len(h["evidence"])}건</summary><p class="dim">형성: R{h["formed"]["round"]} · '
                    f'{e(h["formed"]["paper"])}</p><ul class="ev">{ev}</ul></details></td></tr>')
    return ''.join(rows)


def chart():
    tr = T['traj']
    n = len(tr)
    W, H, L, R, Tp, B = 760, 230, 40, 20, 14, 34
    keys = [('survived', 'var(--good)'), ('refuted', 'var(--bad)'), ('vetoed', 'var(--rule)'),
            ('unjudged', 'var(--muted)'), ('retry', 'color-mix(in srgb, var(--muted) 55%, transparent)'),
            ('new', 'var(--nv)')]
    mx = max(t['n'] for t in tr)
    bw = (W - L - R) / n
    g = []
    for k in range(0, mx + 1, 2):
        y = Tp + (H - Tp - B) * (1 - k / mx)
        g.append(f'<line class="grid" x1="{L}" x2="{W-R}" y1="{y:.1f}" y2="{y:.1f}"/><text class="ax" x="{L-8}" y="{y+4:.1f}" text-anchor="end">{k}</text>')
    for i, t in enumerate(tr):
        x0, acc = L + i * bw + 3, 0
        for k, col in keys:
            v = t['status'].get(k, 0)
            if not v:
                continue
            y1 = Tp + (H - Tp - B) * (1 - (acc + v) / mx)
            hgt = (H - Tp - B) * v / mx
            g.append(f'<rect x="{x0:.1f}" y="{y1:.1f}" width="{bw-6:.1f}" height="{hgt:.1f}" fill="{col}"/>')
            acc += v
        g.append(f'<text class="ax" x="{x0 + (bw-6)/2:.1f}" y="{H-16}" text-anchor="middle">{i}</text>')
    g.append(f'<text class="ax" x="{(L+W-R)/2:.0f}" y="{H-1}" text-anchor="middle">라운드 (막대: 각 라운드 끝 트리의 전제 상태)</text>')
    legend = ''.join(f'<span><span class="sw" style="background:{c};height:10px;width:10px"></span>{ST_KO[k]}</span>' for k, c in keys)
    return f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="라운드별 전제 상태">' + ''.join(g) + '</svg>', legend


svg, legend = chart()
tests = T['tests']
ex = tests['experiment']
kept = [t['kept'] for t in T['traj'][1:]]
n_veto = sum(1 for s in T['final_tree']['subs'] for p in s['premises'] for h in p['history'] if h['status'] == 'vetoed') + \
    sum(1 for s in T['final_tree']['subs'] for p in s['premises'] if p['status'] == 'vetoed')
val = [h for h in T['hyps'] if h['status'] == 'validated']
ret = [h for h in T['hyps'] if h['status'] == 'retired']
rep = T['repairs']
body = f'''<title>논증 트리 연구 루프</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500&family=IBM+Plex+Sans+KR:wght@400;500;600&family=Space+Grotesk:wght@500;600&display=swap">
{STYLE}
<style>
ol.lineage {{ margin: 6px 0 0; padding-left: 18px; display: grid; gap: 6px; font-size: 13px; }}
.tree {{ display: grid; gap: 14px; }}
.claim p {{ max-width: none; }}
</style>
<div class="wrap">
<header style="display:grid;gap:10px">
  <div class="eyebrow">v3 · Qwen3.5-4B (생각 모드 생성기) · OpenAlex + arXiv · {T["n_rounds"]} rounds</div>
  <h1>논증 트리 위에서 돌린 EvoBelief 연구 루프</h1>
  <p class="lede">계획을 "목표 ← 하위 문제 3개 ← 메커니즘 ← 원자적 전제" 트리로 유지합니다. 매 라운드 새 전제를 문헌으로 시험하고, 검증되지 않은 반론 가설은 능동 실험(처치 검색과 대조 검색)으로 일부러 확인합니다. 검증된 규칙에 걸리는 전제는 veto되고, 약한 전제 하나만 생성기가 생각 모드로 고칩니다. 살아남은 전제는 고정됩니다. 신념 저장소는 ALFWorld 실험의 <code>evobelief/belief.py</code>를 상속해 썼습니다.</p>
</header>

<div class="strip">
  <div><span class="k">라운드마다 유지된 전제</span><span class="v sv">{min(kept)}–{max(kept)} / 6</span><span class="s">v2는 살아남은 주장도 단어 24%만 유지</span></div>
  <div><span class="k">검증된 반론 규칙</span><span class="v rule">{len(val)}</span><span class="s">폐기 {len(ret)} · 조건까지 학습</span></div>
  <div><span class="k">규칙이 전제를 veto한 횟수</span><span class="v">{n_veto}</span><span class="s">veto 후 생성기가 전제 내용을 수정</span></div>
  <div><span class="k">수리</span><span class="v">{sum(r["action"]=="revise_premise" for r in rep)} + {sum(r["action"]=="replace_mechanism" for r in rep)}</span><span class="s">전제 수정 + 메커니즘 교체</span></div>
  <div><span class="k">판정된 증거</span><span class="v">{sum(tests["premise"].values()) + sum(ex.values())}</span><span class="s">전제 시험 {sum(tests["premise"].values())} · 능동 실험 {sum(ex.values())}</span></div>
</div>

<section>
  <h2>판정</h2>
  <div class="review">{REVIEW}</div>
</section>

<section>
  <h2>라운드별 트리 상태</h2>
  <div class="chart">{svg}</div>
  <div class="legend">{legend}</div>
</section>

<section>
  <h2>최종 논증 트리 (R{T["n_rounds"]-1})</h2>
  <p>목표: {e(T["final_tree"]["goal"])}</p>
  <div class="tree">{tree_html(T["final_tree"], True)}</div>
  <details><summary>R0 직후의 트리 보기</summary><div class="tree" style="margin-top:12px">{tree_html(T["first_tree"], False)}</div></details>
</section>

<section>
  <h2>EvoBelief 신념 저장소</h2>
  <p>가설은 "메커니즘 X는 반론 Y 때문에 실패한다, 전제가 조건 C를 가질 때"입니다. 커밋 조건은 ALFWorld와 같습니다: 처음 만든 관찰을 빼고, 서로 다른 라운드 2개 이상(N_ep), 서로 다른 논문 2편 이상(N_bind), 서로 다른 시험 2회 이상(N_test).</p>
  <div class="scroll"><table class="wide">
    <tr><th>상태</th><th>가설</th><th>학습된 조건 C</th><th class="num">N_ep</th><th class="num">N_bind</th><th class="num">N_test</th><th class="num">반례</th><th>증거</th></tr>
    {rules_html()}
  </table></div>
</section>

<section>
  <h2>능동 실험: 처치 vs 대조</h2>
  <table style="max-width:560px"><tr><th>검색</th><th class="num">실패 증거</th><th class="num">유지 증거</th></tr>
    <tr><td>처치 (메커니즘 + 반론)</td><td class="num">{ex.get("treatment:refutes",0)}</td><td class="num">{ex.get("treatment:supports",0)}</td></tr>
    <tr><td>대조 (메커니즘 + 반론 + robust)</td><td class="num">{ex.get("control:refutes",0)}</td><td class="num">{ex.get("control:supports",0)}</td></tr></table>
  <p class="dim">두 검색의 실패:유지 비율이 거의 같습니다. 실험은 증거의 양을 늘려 규칙 커밋과 폐기를 가능하게 했지만, 처치와 대조를 구분하는 신호는 만들지 못했습니다.</p>
</section>

<section>
  <h2>실행 중에 바꾼 것</h2>
  <ul class="notes">
    <li>R0 시작 전: 검색이 실패하면 빈 결과 대신 라운드를 버리고 재시도하도록 변경 (API 장애가 "문헌 없음"으로 기록되지 않게).</li>
    <li>R0 시작 전: 같은 논문은 같은 가설에 한 번만 증거로 세고, 반복 실험은 다음 페이지를 가져오도록 변경. 중복이 섞인 첫 3라운드는 버리고 새로 시작.</li>
    <li>R3부터: 범위 축소 규칙을 문헌용으로 조정. ALFWorld는 반례 1건이 그 범위를 제외하지만, 여기서는 반례 수가 지지 수 이상일 때만 제외. 이 변경 전에는 반례 1편이 9편의 실패 증거를 지웠습니다.</li>
    <li>R9부터: 같은 우선순위의 약한 전제 중 수리 횟수가 적은 것을 먼저 고르고, 미판정 3회면 메커니즘 교체를 허용. 이전에는 S1 전제 둘만 번갈아 고쳐졌습니다.</li>
  </ul>
</section>

<section>
  <h2>주의할 점</h2>
  <ul class="notes">
    <li>판정기는 생각 모드를 끈 4B 모델입니다. 인용문을 요구해 엉뚱한 논문은 줄였지만, 부정문 주장의 방향을 뒤집는 오류가 남아 있습니다.</li>
    <li>전제의 특징 태그를 생성기가 직접 붙입니다. 규칙의 조건이 태그로 정의되므로, 태그를 빼는 것만으로 veto를 피할 수 있습니다.</li>
    <li>단일 실행이고 규칙 없는 대조군이 없습니다.</li>
    <li>이전 버전(v2: 독립 주장 4개를 매 라운드 다시 쓰는 루프, 30라운드)의 결과: 판정된 주장 생존율 0.81 → 0.50, 검증 규칙 1개. <a href="https://claude.ai/artifact/P74fWfKi4LWjvxQdSSxgeT">v2 리포트</a></li>
  </ul>
</section>
</div>
'''
open(os.path.join(ROOT, 'results', 'autoresearch_tree.html'), 'w', encoding='utf-8').write(body)
print('ok', len(body))
