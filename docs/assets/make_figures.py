"""Draw the README figure (light and dark SVG) from the recorded runs. No dependencies.
  python docs/assets/make_figures.py"""
import glob, json, os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))


def load(arm):
    eps = [json.loads(l) for f in sorted(glob.glob(os.path.join(ROOT, 'runs', arm, 'episodes*.jsonl'))) for l in open(f, encoding='utf-8')]
    return 100 * sum(e['success'] for e in eps) / len(eps), sum(e['steps'] for e in eps) / len(eps)


R = {a: load(a) for a in ('frozen', 'evobelief', 'frozen_r2', 'evobelief_r2')}
THEMES = {'light': dict(bg='#ffffff', ink='#191919', sub='#666666', grid='#e7e7e7', base='#8a8a8a', evo='#257de0'),
          'dark': dict(bg='#191919', ink='#efefef', sub='#9c9c9c', grid='#303030', base='#8f8f8f', evo='#338ced')}
PANELS = [(0, 'Steps per episode (lower is better)', 'Faster: −1.52 steps', '95% CI −2.39 to −0.69, excludes 0', 1, 13, 17, 1, '{:.1f}', '{:.0f}'),
          (430, 'Success rate (higher is better)', 'No clear gain: +1.9 pp', '95% CI −0.7 to +4.5, includes 0', 0, 80, 95, 5, '{:.1f}%', '{:.0f}%')]


def draw(c):
    o = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 860 290" font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif">',
         '<title>EvoBelief takes fewer steps per episode than the frozen control in both runs; the success-rate difference is within noise.</title>',
         f'<rect width="860" height="290" rx="8" fill="{c["bg"]}"/>']
    t = lambda x, y, s, size=13, fill='sub', anchor='start', w=400: o.append(
        f'<text x="{x:.1f}" y="{y}" font-size="{size}" font-weight="{w}" fill="{c[fill]}" text-anchor="{anchor}">{s}</text>')
    for dx, axis, head, ci, idx, lo, hi, step, fmt, tick in PANELS:
        x0, x1 = dx + 78, dx + 400
        X = lambda v: x0 + (v - lo) / (hi - lo) * (x1 - x0)
        t(dx + 24, 36, head, 19, 'ink', w=600); t(dx + 24, 58, ci)
        v = lo
        while v <= hi:
            o.append(f'<line x1="{X(v):.1f}" x2="{X(v):.1f}" y1="80" y2="200" stroke="{c["grid"]}"/>')
            t(X(v), 218, tick.format(v), 12, anchor='middle'); v += step
        t((x0 + x1) / 2, 240, axis, 12, anchor='middle')
        for y, name, sfx in ((115, 'Run 1', ''), (170, 'Run 2', '_r2')):
            f, e = R['frozen' + sfx][idx], R['evobelief' + sfx][idx]
            t(dx + 24, y + 5, name, 13, 'ink')
            o.append(f'<line x1="{X(f):.1f}" x2="{X(e):.1f}" y1="{y}" y2="{y}" stroke="{c["base"]}" stroke-width="2"/>')
            for val, col in ((f, 'base'), (e, 'evo')):
                o.append(f'<circle cx="{X(val):.1f}" cy="{y}" r="7" fill="{c[col]}" stroke="{c["bg"]}" stroke-width="2"/>')
                left = val == min(f, e)
                t(X(val) + (-12 if left else 12), y + 5, fmt.format(val), 13, 'ink', 'end' if left else 'start')
    for x, col, s in ((24, 'base', 'Frozen control (same model, no learned rules)'), (340, 'evo', 'With EvoBelief')):
        o.append(f'<circle cx="{x + 6}" cy="266" r="6" fill="{c[col]}"/>'); t(x + 20, 271, s)
    t(836, 271, 'ALFWorld valid_unseen, 134 games per run', 12, anchor='end')
    return '\n'.join(o + ['</svg>\n'])


for name, c in THEMES.items():
    open(os.path.join(HERE, f'results-{name}.svg'), 'w', encoding='utf-8', newline='\n').write(draw(c))
print({k: tuple(round(x, 2) for x in v) for k, v in R.items()})
