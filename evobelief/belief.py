"""EvoBelief world belief W_t for ALFWorld (re-implementation from the paper, arXiv:2610.12789, Sections 2.2-2.5 and
Appendices C-E; the authors' code is not released).

A hypothesis H = (C AND A => Y) is stored per (action template, effect atom), with abstract roles O / R bound to
concrete objects at use time. C is the most specific conjunction over a fixed literal vocabulary that holds in every
surviving support; the role scope is earned from evidence across bindings (a role generalises to any type only after
supports on >= 2 distinct types; a type with an active counterexample is excluded = narrowing).
Commit gate (Eq. 3, thresholds fixed before any run): N_ep >= 2, N_bind >= 2, N_test >= 2 over independent supports,
where the forming event never counts and a transition chosen because of the rule itself never supports that rule.
Lifecycle: pending -> validated (commit) -> demoted (gate fails after counterexamples; evidence kept) -> retired
(>= 2 counterexamples and no surviving support). Every status change cites the ledger entries that caused it."""
import collections
import itertools
from state import literals, etype, apply_atoms, goal_met, parse_action, PROC_ATOM

TAU_EP, TAU_BIND, TAU_TEST = 2, 2, 2
PLAN_ATOMS = {'at_R', 'closed_seen', 'R_open', 'R_closed', 'holding_O', 'O_in_R', 'O_hot', 'O_cool', 'O_clean', 'R_on'}
INFO_ATOMS = {'contents_seen'}


class Hyp:
    def __init__(self, hid, tmpl, atom, formed_at):
        self.id, self.tmpl, self.atom = hid, tmpl, atom
        self.formed_at = formed_at       # ledger index of the forming event (never support)
        self.supports = []               # ledger indices
        self.counter = []                # ledger indices
        self.status = 'pending'
        self.history = []                # (ledger index, old status, new status)
        self.uses = 0; self.changed = 0; self.confirmed = 0

    def to_dict(self, B):
        return {'id': self.id, 'template': self.tmpl, 'atom': self.atom, 'status': self.status,
                'condition': sorted(B.condition(self)), 'scope': B.scope_repr(self),
                'n_support': len(self.supports), 'n_counter': len(self.counter),
                'n_ep': len({B.ledger[i]['ep'] for i in B.surviving(self)}),
                'n_bind': len({B.ledger[i]['inst'] for i in B.surviving(self)}),
                'formed_at': self.formed_at, 'history': self.history,
                'uses': self.uses, 'changed': self.changed, 'confirmed': self.confirmed}


class Belief:
    def __init__(self):
        self.ledger = []                 # append-only evidence ledger
        self.H = {}                      # (tmpl, atom) -> Hyp
        self.events = []

    # ---------------- evidence ----------------
    def absorb(self, ep, step, tmpl, roles, pre_lits, eff, anchor_eff, influenced_by):
        """Record one realized transition and update every hypothesis of this template.
        influenced_by: ids of validated rules that chose this action (their own support is not counted)."""
        if tmpl is None or 'unscorable' in eff:
            return
        bind = tuple(sorted((k, etype(v)) for k, v in roles.items()))
        li = len(self.ledger)
        inst = tuple(sorted(roles.items()))
        self.ledger.append({'ep': ep, 'step': step, 'tmpl': tmpl, 'roles': dict(roles), 'bind': bind, 'inst': inst,
                            'lits': pre_lits, 'eff': sorted(eff), 'anchor': sorted(anchor_eff or []),
                            'influenced': sorted(influenced_by)})
        mismatch = anchor_eff is not None and set(anchor_eff) != set(eff)
        atoms = (set(eff) & (PLAN_ATOMS | INFO_ATOMS)) | ({'noeffect'} if 'noeffect' in eff else set())
        # formation: grounded mismatch, or a decision-relevant unknown (no hypothesis yet covers this effect)
        for atom in atoms:
            if (tmpl, atom) not in self.H:
                h = Hyp(f"{tmpl}:{atom}", tmpl, atom, li)
                self.H[(tmpl, atom)] = h
                self.events.append({'ledger': li, 'event': 'formed', 'hyp': h.id, 'trigger': 'mismatch' if mismatch else 'unknown'})
        for (t, atom), h in self.H.items():
            if t != tmpl or h.formed_at == li:
                continue
            if atom in eff:
                if h.id not in influenced_by:
                    h.supports.append(li)
            else:
                # a counterexample only if the rule's current condition held and the binding is in scope
                if self.condition(h) <= pre_lits and self.in_scope(h, bind) and self.surviving(h):
                    h.counter.append(li)
            self._lifecycle(h, li)

    def surviving(self, h):
        """Supports not contradicted: drop supports whose binding type has an active counterexample (narrowing)."""
        bad = self._excluded(h)
        return [i for i in h.supports if not (set(self.ledger[i]['bind']) & bad)]

    def _excluded(self, h):
        bad = set()
        for c in h.counter:
            for kv in self.ledger[c]['bind']:
                bad.add(kv)
        return bad

    def condition(self, h):
        sup = [self.ledger[i]['lits'] for i in h.supports if not (set(self.ledger[i]['bind']) & self._excluded(h))]
        if not sup:
            return frozenset()
        return frozenset(set.intersection(*[set(s) for s in sup]))

    def scope(self, h):
        """role -> ('any', excluded types) or ('only', allowed types)."""
        surv = self.surviving(h)
        bad = self._excluded(h)
        sc = {}
        for role in ('O', 'R'):
            types = {dict(self.ledger[i]['bind']).get(role) for i in surv} - {None}
            if not types:
                continue
            ex = {t for (r, t) in bad if r == role}
            sc[role] = ('any', ex) if len(types) >= 2 else ('only', types)
        return sc

    def scope_repr(self, h):
        return {r: [k, sorted(v)] for r, (k, v) in self.scope(h).items()}

    def in_scope(self, h, bind):
        sc = self.scope(h)
        for role, t in bind:
            if role not in sc:
                continue
            kind, s = sc[role]
            if kind == 'any' and t in s:
                return False
            if kind == 'only' and t not in s:
                return False
        return True

    def _gate(self, h):
        surv = self.surviving(h)
        n_ep = len({self.ledger[i]['ep'] for i in surv})
        n_bind = len({self.ledger[i]['inst'] for i in surv})
        n_test = len({(self.ledger[i]['ep'], self.ledger[i]['step']) for i in surv})
        return n_ep >= TAU_EP and n_bind >= TAU_BIND and n_test >= TAU_TEST

    def _lifecycle(self, h, li):
        old = h.status
        if len(h.counter) >= 2 and not self.surviving(h):
            new = 'retired'
        elif self._gate(h):
            new = 'validated'
        elif old in ('validated', 'demoted'):
            new = 'demoted'
        else:
            new = 'pending'
        if new != old:
            h.status = new
            h.history.append((li, old, new))
            self.events.append({'ledger': li, 'event': new, 'hyp': h.id})

    # ---------------- use: applicability, consequence, planning ----------------
    def applicable(self, z, tmpl, roles):
        """Validated rules of this template whose condition holds in z and whose scope covers the binding."""
        if tmpl is None:
            return []
        bind = tuple(sorted((k, etype(v)) for k, v in roles.items()))
        lits = literals(z, roles)
        return [h for (t, a), h in self.H.items()
                if t == tmpl and h.status == 'validated' and self.condition(h) <= lits and self.in_scope(h, bind)]

    def consequence(self, z, action, anchor_eff):
        """Effective prediction p_hat: the anchor prediction with rule-supported changes only."""
        tmpl, roles = parse_action(action)
        rules = self.applicable(z, tmpl, roles)
        if not rules:
            return set(anchor_eff or []), []
        if any(h.atom == 'noeffect' for h in rules):
            return {'noeffect'}, [h.id for h in rules if h.atom == 'noeffect']
        eff = set(anchor_eff or []) - {'noeffect', 'other', 'unscorable'}
        for h in rules:
            eff.add(h.atom)
        return eff, [h.id for h in rules]

    def _ground_actions(self, z, goal):
        X, Y = goal['X'], goal['Y']
        objs = [o for o in z.obj_loc if etype(o) == X] + ([z.holding] if z.holding and etype(z.holding) == X else [])
        receps = set(z.obj_loc[o] for o in objs if o in z.obj_loc)
        receps |= {r for r in z.receptacles if etype(r) == Y}
        lamps = [l for l in list(z.obj_loc) + z.receptacles if etype(l) == Y] if goal['kind'] == 'look' else []
        receps |= {z.obj_loc[l] for l in lamps if l in z.obj_loc}
        if goal['prop']:
            tmpl = {'hot': 'heat', 'cool': 'cool', 'clean': 'clean'}[goal['prop']]
            h = self.H.get((tmpl, PROC_ATOM[tmpl]))
            if h is not None and h.status == 'validated':
                sc = self.scope(h).get('R')
                receps |= {r for r in z.receptacles if sc is None or (sc[0] == 'only' and etype(r) in sc[1])
                           or (sc[0] == 'any' and etype(r) not in sc[1])}
        acts = [f"go to {r}" for r in sorted(receps) if r != z.loc]
        if z.loc:
            if z.open.get(z.loc) is False:
                acts.append(f"open {z.loc}")
            if z.holding is None:
                acts += [f"take {o} from {z.loc}" for o in objs if z.obj_loc.get(o) == z.loc]
            else:
                acts.append(f"move {z.holding} to {z.loc}")
                for t in ('heat', 'cool', 'clean'):
                    acts.append(f"{t} {z.holding} with {z.loc}")
        for l in lamps:
            acts.append(f"use {l}")
        return acts

    def plan(self, z, goal, max_depth=8, max_nodes=4000):
        """Complete plan to the goal by chaining validated rules (BFS); [] if no complete rule-supported plan."""
        if goal is None or goal_met(z, goal):
            return [], []
        start = z
        frontier = collections.deque([(start, [], [])])
        seen = {start.signature()}
        nodes = 0
        while frontier:
            s, path, used = frontier.popleft()
            if len(path) >= max_depth:
                continue
            for a in self._ground_actions(s, goal):
                tmpl, roles = parse_action(a)
                rules = [h for h in self.applicable(s, tmpl, roles) if h.atom in PLAN_ATOMS]
                if not rules:
                    continue
                s2 = apply_atoms(s, tmpl, roles, {h.atom for h in rules})
                sig = s2.signature()
                if sig in seen:
                    continue
                seen.add(sig)
                p2, u2 = path + [a], used + [[h.id for h in rules]]
                if goal_met(s2, goal):
                    return p2, u2
                nodes += 1
                if nodes > max_nodes:
                    return [], []
                frontier.append((s2, p2, u2))
        return [], []

    def dump(self):
        return {'hypotheses': [h.to_dict(self) for h in self.H.values()], 'events': self.events,
                'ledger_size': len(self.ledger)}
