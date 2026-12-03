"""Build results/report.html from results/summary.json (inline SVG charts, theme-aware, no external scripts)."""
import html, json, os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
S = json.load(open(os.path.join(ROOT, 'results', 'summary.json')))
E = html.escape
TYPES = ['pick_and_place_simple', 'look_at_obj_in_light', 'pick_clean_then_place_in_recep',
         'pick_heat_then_place_in_recep', 'pick_cool_then_place_in_recep', 'pick_two_obj_and_place']
SHORT = {'pick_and_place_simple': 'Pick & place', 'look_at_obj_in_light': 'Look in light',
         'pick_clean_then_place_in_recep': 'Clean', 'pick_heat_then_place_in_recep': 'Heat',
         'pick_cool_then_place_in_recep': 'Cool', 'pick_two_obj_and_place': 'Pick two'}
ARMS = [('policy_ref', 'WM-PPO policy (released eval)', 'var(--c-ref)'), ('frozen', 'Frozen WM', 'var(--c-fro)'),
        ('evobelief', 'WM-PPO + EvoBelief', 'var(--c-evo)')]
N = S['n_common']


def pct(x):
    return f"{x:.1f}"


def bars_by_type():
    W, H, L, B = 680, 260, 44, 40
    gw = (W - L - 10) / len(TYPES)
    bw = (gw - 18) / 3
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Success rate by task type">']
    for v in (0, 25, 50, 75, 100):
        y = H - B - (H - B - 14) * v / 100
        out.append(f'<line x1="{L}" x2="{W - 6}" y1="{y:.1f}" y2="{y:.1f}" class="grid"/><text x="{L - 6}" y="{y + 4:.1f}" class="ax" text-anchor="end">{v}</text>')
    for i, t in enumerate(TYPES):
        x0 = L + i * gw + 9
        for j, (k, _, col) in enumerate(ARMS):
            s, n = S['by_type'][k][t]
            r = 100 * s / n if n else 0
            h = (H - B - 14) * r / 100
            x = x0 + j * bw
            out.append(f'<rect x="{x:.1f}" y="{H - B - h:.1f}" width="{bw - 2:.1f}" height="{h:.1f}" fill="{col}" rx="2"><title>{E(SHORT[t])} — {E(_)}: {s}/{n}</title></rect>')
            out.append(f'<text x="{x + bw / 2 - 1:.1f}" y="{H - B - h - 4:.1f}" class="val" text-anchor="middle">{s}</text>')
        n = S['by_type']['frozen'][t][1]
        out.append(f'<text x="{x0 + 1.5 * bw:.1f}" y="{H - B + 16}" class="ax" text-anchor="middle">{E(SHORT[t])}</text>'
                   f'<text x="{x0 + 1.5 * bw:.1f}" y="{H - B + 30}" class="ax dim" text-anchor="middle">n={n}</text>')
    out.append('</svg>')
    return ''.join(out)


def cumulative():
    W, H, L, B, T = 680, 280, 44, 34, 14
    cum = S['cumulative']; blocks = S['type_blocks']; n = len(blocks)
    if not n:
        return ''
    X = lambda i: L + (W - L - 10) * i / max(1, n)
    Y = lambda v: H - B - (H - B - T) * v / n
    out = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="Cumulative tasks solved over the deployment order">']
    start = 0
    for i in range(1, n + 1):
        if i == n or blocks[i] != blocks[start]:
            if (TYPES.index(blocks[start]) if blocks[start] in TYPES else 0) % 2 == 0:
                out.append(f'<rect x="{X(start):.1f}" y="{T}" width="{X(i) - X(start):.1f}" height="{H - B - T}" class="band"/>')
            out.append(f'<text x="{(X(start) + X(i)) / 2:.1f}" y="{H - B + 14}" class="ax dim" text-anchor="middle">{E(SHORT.get(blocks[start], "?"))}</text>')
            start = i
    for v in range(0, n + 1, 25):
        out.append(f'<line x1="{L}" x2="{W - 10}" y1="{Y(v):.1f}" y2="{Y(v):.1f}" class="grid"/><text x="{L - 6}" y="{Y(v) + 4:.1f}" class="ax" text-anchor="end">{v}</text>')
    out.append(f'<line x1="{X(0)}" y1="{Y(0)}" x2="{X(n)}" y2="{Y(n)}" class="diag"/>')
    commits = sorted({ev['pos'] for ev in S.get('rule_events', []) if ev['event'] == 'validated' and ev.get('pos') is not None})
    for p in commits:
        out.append(f'<line x1="{X(p):.1f}" x2="{X(p):.1f}" y1="{T}" y2="{H - B}" class="commit"/>')
    for k, lab, col in ARMS:
        pts = ' '.join(f'{X(i + 1):.1f},{Y(v):.1f}' for i, v in enumerate(cum[k]))
        out.append(f'<polyline points="{X(0)},{Y(0)} {pts}" fill="none" stroke="{col}" stroke-width="2.2"/>')
        out.append(f'<circle cx="{X(n):.1f}" cy="{Y(cum[k][-1]):.1f}" r="3.5" fill="{col}"/>')
    out.append(f'<text x="{W - 12}" y="{H - 4}" class="ax dim" text-anchor="end">deployment order (task index) → dashed: a rule committed</text></svg>')
    return ''.join(out)


def tests_table():
    names = {'evobelief_vs_frozen': ('WM-PPO + EvoBelief', 'Frozen WM'),
             'evobelief_vs_policy_ref': ('WM-PPO + EvoBelief', 'Policy (released)'),
             'frozen_vs_policy_ref': ('Frozen WM', 'Policy (released)')}
    rows = []
    for k, (a, b) in names.items():
        t = S['tests'].get(k)
        if not t:
            continue
        sig = 'sig' if t['p'] < 0.05 else ''
        rows.append(f"<tr><td>{a}</td><td>{b}</td><td class='num'>{pct(t['a'])}</td><td class='num'>{pct(t['b'])}</td>"
                    f"<td class='num'><b>{t['delta']:+.1f}</b></td><td class='num'>[{t['ci'][0]:+.1f}, {t['ci'][1]:+.1f}]</td>"
                    f"<td class='num'>{t['disc'][0]} / {t['disc'][1]}</td><td class='num {sig}'>{t['p']:.3f}</td></tr>")
    return ("<table><thead><tr><th>Method</th><th>vs</th><th class='num'>Ours %</th><th class='num'>Base %</th><th class='num'>Δ pp</th>"
            "<th class='num'>95% CI</th><th class='num'>Disc.</th><th class='num'>McNemar p</th></tr></thead><tbody>" + ''.join(rows) + "</tbody></table>")


def arms_table():
    rows = []
    for k, lab, col in ARMS:
        a = S['arms'][k]
        extra = (f"<td class='num'>{a.get('mean_steps', 0):.1f}</td><td class='num'>{a.get('mean_calls', 0):.1f}</td><td class='num'>{a.get('overrides', 0)}</td>"
                 if 'mean_steps' in a else "<td class='num dim'>–</td><td class='num dim'>–</td><td class='num dim'>–</td>")
        rows.append(f"<tr><td><span class='sw' style='background:{col}'></span>{E(lab)}</td><td class='num'><b>{pct(a['success'])}</b></td>"
                    f"<td class='num'>{a['solved']}/{a['n']}</td>{extra}</tr>")
    return ("<table><thead><tr><th>Arm</th><th class='num'>Success %</th><th class='num'>Solved</th><th class='num'>Steps / ep</th>"
            "<th class='num'>LLM calls / ep</th><th class='num'>Overrides</th></tr></thead><tbody>" + ''.join(rows) + "</tbody></table>")


def basis_table():
    labels = {'draft': 'Policy draft kept', 'plan': 'Validated-rule plan step', 'rule_veto': 'Veto → alternative (rule or WM-predicted no effect)',
              'loop': 'Loop break (rule-predicted repeat)', 'wm_veto': 'WM veto → alternative'}
    rows = []
    for k in ('frozen', 'evobelief'):
        b = S['arms'][k].get('basis', {}); tot = sum(b.values()) or 1
        for key, v in sorted(b.items(), key=lambda x: -x[1]):
            rows.append(f"<tr><td>{'Frozen WM' if k == 'frozen' else 'EvoBelief'}</td><td>{labels.get(key, key)}</td>"
                        f"<td class='num'>{v}</td><td class='num'>{100 * v / tot:.1f}</td></tr>")
    return ("<table><thead><tr><th>Arm</th><th>Decision source</th><th class='num'>Decisions</th><th class='num'>%</th></tr></thead><tbody>"
            + ''.join(rows) + "</tbody></table>")


def rules_table():
    rows = []
    for h in S.get('rules', []):
        st = h['status']
        cond = ', '.join(c for c in h['condition'] if not c.startswith('~')) or '—'
        neg = ', '.join(c for c in h['condition'] if c.startswith('~'))
        scope = '; '.join(f"{r}: {'any' if k == 'any' else '{' + ', '.join(v) + '}'}{(' except ' + ', '.join(v)) if k == 'any' and v else ''}"
                          for r, (k, v) in h['scope'].items()) or '—'
        hist = ' → '.join(f"{b} (ep {ep})" for ep, a, b in h['history']) or 'pending'
        rows.append(f"<tr><td><code>{E(h['template'])} ⇒ {E(h['atom'])}</code></td><td><span class='pill {st}'>{st}</span></td>"
                    f"<td><code>{E(cond)}</code>{('<div class=\"neg\">' + E(neg) + '</div>') if neg else ''}</td><td>{E(scope)}</td>"
                    f"<td class='num'>{h['n_support']}</td><td class='num'>{h['n_counter']}</td><td class='num'>{h['n_ep']}/{h['n_bind']}</td>"
                    f"<td class='num'>{h['uses']}</td><td class='num'>{h['changed']}</td><td class='num'>{h['confirmed']}</td><td class='small'>{E(hist)}</td></tr>")
    return ("<div class='scroll'><table class='rules'><thead><tr><th>Hypothesis (A ⇒ Y)</th><th>Status</th><th>Condition C (positive; negated below)</th><th>Scope</th>"
            "<th class='num'>Sup.</th><th class='num'>Ctr.</th><th class='num'>Ep/Bind</th><th class='num'>Uses</th><th class='num'>Changed</th>"
            "<th class='num'>Confirmed</th><th>Lifecycle</th></tr></thead><tbody>" + ''.join(rows) + "</tbody></table></div>")


def wm_table():
    acc = S.get('wm_accuracy', {})
    tmpls = sorted({k.split('|')[1] for k in acc}, key=lambda t: (t == '_all', t))
    rows = []
    for t in tmpls:
        f = acc.get(f'frozen|{t}'); e = acc.get(f'evobelief|{t}')
        cell = lambda x: f"<td class='num'>{x['acc']:.1f}</td><td class='num dim'>{x['n']}</td>" if x else "<td class='dim'>–</td><td></td>"
        rows.append(f"<tr{' class=tot' if t == '_all' else ''}><td>{'All executed actions' if t == '_all' else E(t)}</td>{cell(f)}{cell(e)}</tr>")
    return ("<table><thead><tr><th>Action</th><th class='num'>Frozen: exact %</th><th class='num'>n</th><th class='num'>EvoBelief: exact %</th><th class='num'>n</th></tr></thead><tbody>"
            + ''.join(rows) + "</tbody></table>")


def discordant():
    cards = []
    for d in S.get('discordant', []):
        win = 'evo' if d['evobelief'] else 'fro'
        ovr = ''.join(f"<li>step {o['t']}: draft <code>{E(o['draft'])}</code> → <code>{E(o['chosen'])}</code> "
                      f"<span class='pill b'>{E(o['basis'])}</span> {('<span class=dim>rules: ' + E(', '.join(o['rules'])) + '</span>') if o['rules'] else ''}"
                      f"<div class='obs'>{E(o['obs_after'])}</div></li>" for o in d['ev_overrides']) or '<li class="dim">EvoBelief never overrode the policy here; the two runs diverged through sampling noise in the policy.</li>'
        acts = lambda xs: ' · '.join(E(x) for x in xs)
        cards.append(f"<article class='case {win}'><header><span class='pill {'validated' if d['evobelief'] else 'retired'}'>"
                     f"{'EvoBelief wins' if d['evobelief'] else 'Frozen wins'}</span> <b>{E(d['task'] or '')}</b> <span class='dim'>{E(SHORT.get(d['type'], ''))} · "
                     f"EvoBelief {d['ev_steps']} steps, Frozen {d['fr_steps']} steps, released policy {'✓' if d['policy_ref'] else '✗'}</span></header>"
                     f"<ul>{ovr}</ul><details><summary>Action traces</summary><p><b>EvoBelief:</b> {acts(d['ev_actions'])}</p>"
                     f"<p><b>Frozen WM:</b> {acts(d['fr_actions'])}</p></details></article>")
    return ''.join(cards) or '<p class="dim">No discordant games.</p>'


def repeat_table():
    R = S.get('repeat') or {}
    if not R.get('n'):
        return '<p class="dim">The repeat runs were not finished when this page was built.</p>'
    sc = R['success']
    rows = [f"<tr><td>Frozen WM</td><td class='num'>{sc['frozen']:.1f}</td><td class='num'>{sc['frozen_r2']:.1f}</td><td class='num'>{(sc['frozen'] + sc['frozen_r2']) / 2:.1f}</td></tr>",
            f"<tr><td>WM-PPO + EvoBelief</td><td class='num'>{sc['evobelief']:.1f}</td><td class='num'>{sc['evobelief_r2']:.1f}</td><td class='num'>{(sc['evobelief'] + sc['evobelief_r2']) / 2:.1f}</td></tr>"]
    t1 = ("<table><thead><tr><th>Arm</th><th class='num'>Run 1 %</th><th class='num'>Run 2 %</th><th class='num'>Mean %</th></tr></thead><tbody>"
          + ''.join(rows) + '</tbody></table>')
    lab = {'r2_evobelief_vs_frozen': 'Run 2: EvoBelief vs Frozen', 'pooled': 'Both runs pooled: EvoBelief vs Frozen',
           'frozen_r1_vs_r2': 'Noise: Frozen run 1 vs run 2', 'evobelief_r1_vs_r2': 'Noise: EvoBelief run 1 vs run 2'}
    rr = []
    for k, name in lab.items():
        t = R.get(k)
        if not t:
            continue
        rr.append(f"<tr><td>{name}</td><td class='num'><b>{t['delta']:+.1f}</b></td><td class='num'>[{t['ci'][0]:+.1f}, {t['ci'][1]:+.1f}]</td>"
                  f"<td class='num'>{t['disc'][0]} / {t['disc'][1]}</td><td class='num {'sig' if t['p'] < 0.05 else ''}'>{t['p']:.3f}</td></tr>")
    t2 = ("<table><thead><tr><th>Comparison</th><th class='num'>Δ pp</th><th class='num'>95% CI</th><th class='num'>Disc.</th><th class='num'>McNemar p</th></tr></thead><tbody>"
          + ''.join(rr) + '</tbody></table>')
    sp = R.get('steps_pooled')
    t3 = (f"<p>Steps per episode, both runs pooled: EvoBelief uses <b>{sp['delta']:+.2f}</b> steps per game relative to Frozen WM "
          f"(95% CI [{sp['ci'][0]:+.2f}, {sp['ci'][1]:+.2f}]). It is shorter on {sp['fewer']} games and longer on {sp['more']}. Run 2 means: Frozen "
          f"{R['frozen_r2_steps']:.1f} steps and {R['frozen_r2_calls']:.1f} LLM calls; EvoBelief {R['evobelief_r2_steps']:.1f} steps and {R['evobelief_r2_calls']:.1f} calls.</p>") if sp else ''
    return f"<div class='two'>{t1}{t2}</div>{t3}"


def main():
    t = S['tests'].get('evobelief_vs_frozen', {})
    ev, fr, rf = S['arms']['evobelief'], S['arms']['frozen'], S['arms']['policy_ref']
    n_valid = sum(1 for h in S.get('rules', []) if h['status'] == 'validated')
    tpl = open(os.path.join(HERE, 'report_template.html'), encoding='utf-8').read()
    page = (tpl.replace('{{N}}', str(N)).replace('{{EV}}', pct(ev['success'])).replace('{{FR}}', pct(fr['success']))
            .replace('{{RF}}', pct(rf['success'])).replace('{{DELTA}}', f"{t.get('delta', 0):+.1f}")
            .replace('{{CI}}', f"[{t.get('ci', [0, 0])[0]:+.1f}, {t.get('ci', [0, 0])[1]:+.1f}]")
            .replace('{{P}}', f"{t.get('p', 1):.3f}").replace('{{DISC}}', f"{t.get('disc', [0, 0])[0]} / {t.get('disc', [0, 0])[1]}")
            .replace('{{NRULES}}', str(n_valid)).replace('{{EVSTEPS}}', f"{ev.get('mean_steps', 0):.1f}")
            .replace('{{FRSTEPS}}', f"{fr.get('mean_steps', 0):.1f}").replace('{{EVOVR}}', str(ev.get('overrides', 0)))
            .replace('{{ARMS}}', arms_table()).replace('{{TESTS}}', tests_table()).replace('{{BYTYPE}}', bars_by_type())
            .replace('{{CUM}}', cumulative()).replace('{{BASIS}}', basis_table()).replace('{{RULES}}', rules_table())
            .replace('{{WM}}', wm_table()).replace('{{REPEAT}}', repeat_table()).replace('{{DISCORD}}', discordant())
            .replace('{{ERRORS}}', E(json.dumps({k: len(v) for k, v in S['errors'].items()}))))
    open(os.path.join(ROOT, 'results', 'report.html'), 'w', encoding='utf-8').write(page)
    print('wrote results/report.html')


if __name__ == '__main__':
    main()
