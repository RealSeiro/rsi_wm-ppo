"""WM-PPO actor + WM-PPO world model + (optional) EvoBelief belief layer on ALFWorld.

Per decision (Algorithm 1 of the EvoBelief paper, ALFWorld instantiation):
  candidates A_t (W-blind): the WM-PPO policy's greedy draft + K-1 temperature-1 samples (distinct, at most K)
  anchor p0_t(a): the WM-PPO world model's greedy next-observation prediction for every candidate, typed by code
  arm 'frozen'   : SELECT uses anchor predictions only (draft unless the WM predicts 'Nothing happens' for it and an
                   alternative is predicted to have an effect); no learned rule may change a prediction or a plan
  arm 'evobelief': effective predictions p_hat_t(a) keep only rule-supported changes; SELECT order is
                   (1) a complete plan to the goal built only from validated rules (first step must be admissible),
                   (2) veto: draft predicted 'noeffect' -> first non-vetoed alternative,
                   (3) loop: draft already executed in this exact z-state and its outcome is rule-predicted ->
                       first alternative not executed in this state, else (4) the draft.
  ABSORB: every executed transition enters the evidence ledger (passive evidence only, as in the paper's ALFWorld).
The actor is never told that its draft was overridden; the executed action enters its history as usual."""
import concurrent.futures as cf
import json
import os
import re
import sys
import time

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
WMPPO = os.path.join(os.path.dirname(HERE), 'wm-ppo')
sys.path.insert(0, os.path.join(WMPPO, 'alfworld'))
sys.path.insert(0, WMPPO)
from prompts import messages, parse_action as policy_parse, split_task  # noqa: E402  (WM-PPO's own prompts)
from wm_prompt import SYSTEM as WM_SYSTEM, wm_user  # noqa: E402

from state import Z, parse_action, effects, literals, parse_goal  # noqa: E402
from belief import Belief  # noqa: E402

_S = requests.Session()
_POOL = cf.ThreadPoolExecutor(8)


def chat(url, model, msgs, temperature, max_tokens, n=1, seed=None, retries=5):
    payload = {'model': model, 'messages': msgs, 'temperature': temperature, 'top_p': 1.0, 'max_tokens': max_tokens,
               'n': n}
    if seed is not None:
        payload['seed'] = seed
    last = None
    for a in range(retries):
        try:
            r = _S.post(url.rstrip('/') + '/v1/chat/completions', json=payload, timeout=600)
            r.raise_for_status()
            j = r.json()
            return [c['message']['content'] or '' for c in j['choices']], j.get('usage', {})
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (a + 1))
    raise RuntimeError(f'chat failed: {last}')


def wm_predict(cfg, task, room, hist, cur, adm, action):
    r = {'task': task, 'room': room, 'hist': [list(x) for x in hist], 'obs': cur, 'adm': adm, 'action': action}
    hm = 40
    msg = wm_user(r, hist_max=hm)
    while len(msg) > cfg['wm_max_chars'] and hm > 4:       # keep the WM prompt inside the server context
        hm -= 4
        msg = wm_user(r, hist_max=hm)
    out, _ = chat(cfg['url'], cfg['wm_model'], [{'role': 'system', 'content': WM_SYSTEM}, {'role': 'user', 'content': msg}],
                  0.0, 300)
    m = re.search(r"<obs>(.*?)</obs>", out[0], re.S)
    return (m.group(1) if m else out[0]).strip()


def run_episode(cfg, gamefile, ep, belief, arm):
    from env import AlfEnv
    env = AlfEnv(gamefile, max_steps=cfg['max_steps'])
    obs, adm = env.reset()
    task, room = split_task(obs)
    goal = parse_goal(task)
    z = Z(room)
    hist, cur, r, done = [], room, 0.0, False
    seen_sa = set()
    decisions = []
    n_calls = 0
    while not done:
        msgs = messages(task, room, hist, cur, adm)
        f_greedy = _POOL.submit(chat, cfg['url'], cfg['policy_model'], msgs, 0.0, 256)
        f_samp = _POOL.submit(chat, cfg['url'], cfg['policy_model'], msgs, 1.0, 256, cfg['K'] - 1) if cfg['K'] > 1 else None
        draft_text = f_greedy.result()[0][0]
        draft, draft_valid = policy_parse(draft_text, adm)
        cands = [draft]
        if f_samp is not None:
            for t in f_samp.result()[0]:
                a, v = policy_parse(t, adm)
                if v and a not in cands:
                    cands.append(a)
        cands = cands[:cfg['K']]
        n_calls += 1 + (1 if f_samp is not None else 0)
        # anchor predictions of every candidate (batched on the server)
        futs = {a: _POOL.submit(wm_predict, cfg, task, room, hist, cur, adm, a) for a in cands}
        pred = {a: f.result() for a, f in futs.items()}
        n_calls += len(cands)
        anchor = {a: effects(*parse_action(a), pred[a]) for a in cands}
        sig = z.signature()
        basis, chosen, rule_ids, plan = 'draft', draft, [], []
        eff_pred = dict(anchor)
        if arm == 'evobelief':
            for a in cands:
                eff_pred[a], _ = belief.consequence(z, a, anchor[a])
            plan, used = belief.plan(z, goal)
            if plan and plan[0] in adm:
                chosen, basis, rule_ids = plan[0], 'plan', used[0]
            elif 'noeffect' in eff_pred[draft]:
                alt = [a for a in cands[1:] if 'noeffect' not in eff_pred[a]]
                if alt:
                    chosen, basis = alt[0], 'rule_veto'
                    rule_ids = belief.consequence(z, draft, anchor[draft])[1]
            elif (sig, draft) in seen_sa and belief.applicable(z, *parse_action(draft)):
                alt = [a for a in cands[1:] if (sig, a) not in seen_sa and 'noeffect' not in eff_pred[a]]
                if alt:
                    chosen, basis = alt[0], 'loop'
                    rule_ids = [h.id for h in belief.applicable(z, *parse_action(draft))]
        else:
            if 'noeffect' in anchor[draft]:
                alt = [a for a in cands[1:] if 'noeffect' not in anchor[a]]
                if alt:
                    chosen, basis = alt[0], 'wm_veto'
        # execute
        tmpl, roles = parse_action(chosen)
        pre_lits = literals(z, roles)
        prev_obs = cur
        hist.append((cur, chosen))
        cur, adm, r, done = env.step(chosen)
        z.update(chosen, cur)
        real_eff = effects(tmpl, roles, cur)
        seen_sa.add((sig, chosen))
        if belief is not None:
            # rules that chose this action do not gain support from it (Section 2.5)
            influenced = set(rule_ids) if basis in ('plan', 'rule_veto', 'loop') else set()
            belief.absorb(ep, len(hist) - 1, tmpl, roles, pre_lits, real_eff,
                          anchor.get(chosen), influenced)
            if basis in ('plan', 'rule_veto', 'loop'):
                for hid in rule_ids:
                    for h in belief.H.values():
                        if h.id == hid:
                            h.uses += 1
                            h.changed += int(chosen != draft)
                            h.confirmed += int(h.atom in real_eff or (h.atom == 'noeffect'))
        decisions.append({'t': len(hist) - 1, 'draft': draft, 'draft_valid': draft_valid, 'cands': cands,
                          'pred': {a: pred[a][:200] for a in cands}, 'anchor': {a: sorted(anchor[a]) for a in cands},
                          'eff_pred': {a: sorted(eff_pred[a]) for a in cands}, 'chosen': chosen, 'basis': basis,
                          'rules': rule_ids, 'plan': plan, 'obs_before': prev_obs[:300], 'obs_after': cur[:300],
                          'real_eff': sorted(real_eff)})
    try:
        env.env.close()
    except Exception:  # noqa: BLE001
        pass
    return {'game': gamefile, 'ep': ep, 'arm': arm, 'task': task, 'goal': goal, 'success': int(r > 0),
            'steps': len(hist), 'n_calls': n_calls, 'n_override': sum(d['chosen'] != d['draft'] for d in decisions),
            'decisions': decisions}
