"""EvoBelief belief store for the literature loop, built on evobelief/belief.py.

The ALFWorld Belief class supplies the evidence ledger, surviving supports, learned condition C (intersection of
premise features over surviving supports), role scope with narrowing, the commit gate (N_ep, N_bind, N_test >= 2)
and the lifecycle (pending -> validated -> demoted -> retired). Only evidence intake is redefined here:

  template  = mechanism category of the premise (e.g. multi_agent_checks)
  atom      = 'fails:<objection>'  (H: mechanism of this type fails because of <objection>, when C holds)
  role R    = the sub-problem the premise serves (scope generalises to any sub-problem after 2 distinct ones)
  instance  = paper id (N_bind = distinct papers), episode = round, step = one test (premise check or experiment)
  literals  = premise feature tags from a fixed vocabulary

A refuting paper supports 'fails:<obj>'; a paper showing the mechanism holds against <obj> is a counterexample when
the rule's condition holds for that premise and the sub-problem is in scope. The forming observation never counts.
"""
import os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'evobelief'))
from belief import Belief, Hyp  # noqa: E402

FEATS = ['learned_component', 'human_judgment', 'same_model_family', 'formal_spec_required', 'post_hoc_detection',
         'hard_constraint', 'assumes_honest_reports', 'large_capability_gap', 'blocks_self_modification',
         'external_enforcement', 'training_time_only', 'runtime_check']


class ResearchBelief(Belief):
    def observe(self, ep, step, mech, sub, feats, paper, verdict, obj, predicted, influenced_by=()):
        """One judged paper on one test. verdict: 'refutes' (mechanism fails because of obj) or 'supports'."""
        if verdict not in ('refutes', 'supports') or obj in (None, 'other'):
            return None
        feats = sorted(set(feats) & set(FEATS))
        seen = self.__dict__.setdefault('seen', set())
        if (mech, obj, paper) in seen:          # the same paper is one piece of evidence, however often it is re-read
            return None
        seen.add((mech, obj, paper))
        bind = (('R', sub),)
        li = len(self.ledger)
        atom = 'fails:' + obj
        self.ledger.append({'ep': ep, 'step': step, 'tmpl': mech, 'roles': {'R': sub, 'P': paper}, 'bind': bind,
                            'inst': paper, 'lits': feats, 'eff': [atom if verdict == 'refutes' else 'holds:' + obj],
                            'anchor': sorted(predicted or []), 'influenced': sorted(influenced_by)})
        key = (mech, atom)
        h = self.H.get(key)
        if verdict == 'refutes':
            if h is None:                     # formation: unpredicted refutation = grounded mismatch, else unknown
                h = Hyp(f'{mech}:{atom}', mech, atom, li)
                self.H[key] = h
                self.events.append({'ledger': li, 'event': 'formed', 'hyp': h.id,
                                    'trigger': 'mismatch' if obj not in (predicted or []) else 'unknown'})
                return h.id
            if h.id not in influenced_by:
                h.supports.append(li)
        elif h is not None:
            if self.condition(h) <= set(feats) and self.in_scope(h, bind) and self.surviving(h):
                h.counter.append(li)
        if h is not None:
            self._lifecycle(h, li)
        return h.id if h is not None else None

    def _excluded(self, h):
        """Narrowing adapted to a contested literature (the only change to the ALFWorld lifecycle): a sub-problem is
        excluded from the rule's scope only when its counterexamples are at least as many as its supports. In
        ALFWorld one counterexample excludes a type, which is right for a deterministic simulator but lets a single
        dissenting paper erase any number of independent refutations here."""
        sup, ctr = {}, {}
        for i in h.supports:
            for kv in self.ledger[i]['bind']:
                sup[kv] = sup.get(kv, 0) + 1
        for i in h.counter:
            for kv in self.ledger[i]['bind']:
                ctr[kv] = ctr.get(kv, 0) + 1
        return {kv for kv, n in ctr.items() if n >= sup.get(kv, 0)}

    def applicable_fail(self, mech, sub, feats):
        """Validated failure rules that apply to a premise (its mechanism, sub-problem scope and features)."""
        bind = (('R', sub),)
        return [h for (t, a), h in self.H.items() if t == mech and h.status == 'validated'
                and self.condition(h) <= set(feats) and self.in_scope(h, bind)]

    def gate_stats(self, h):
        surv = self.surviving(h)
        return {'n_ep': len({self.ledger[i]['ep'] for i in surv}), 'n_bind': len({self.ledger[i]['inst'] for i in surv}),
                'n_test': len({(self.ledger[i]['ep'], self.ledger[i]['step']) for i in surv}),
                'n_counter': len(h.counter)}
