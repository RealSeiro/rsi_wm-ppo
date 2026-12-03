"""Typed public state z_t for ALFWorld, projected by code from observations (EvoBelief paper, Table 4: on ALFWorld the
typed public state is projected by code rather than by a model). Also parses an action into (template, roles) and an
observation into effect atoms, for both realized observations and world-model predictions."""
import re

ENT = r"[a-z]+ \d+"
ENT_RE = re.compile(r"\b(?:a|an) ([a-z]+ \d+)")

ACTION_PATTERNS = [
    ('goto', re.compile(rf"^go to ({ENT})$")),
    ('open', re.compile(rf"^open ({ENT})$")),
    ('close', re.compile(rf"^close ({ENT})$")),
    ('take', re.compile(rf"^take ({ENT}) from ({ENT})$")),
    ('move', re.compile(rf"^(?:move|put) ({ENT}) (?:to|in|on|in/on) ({ENT})$")),
    ('heat', re.compile(rf"^heat ({ENT}) with ({ENT})$")),
    ('cool', re.compile(rf"^cool ({ENT}) with ({ENT})$")),
    ('clean', re.compile(rf"^clean ({ENT}) with ({ENT})$")),
    ('use', re.compile(rf"^use ({ENT})$")),
]
PROC_ATOM = {'heat': 'O_hot', 'cool': 'O_cool', 'clean': 'O_clean'}
PROP_OF_ATOM = {'O_hot': 'hot', 'O_cool': 'cool', 'O_clean': 'clean'}


def etype(name):
    return name.rsplit(' ', 1)[0] if name else None


def parse_action(a):
    """-> (template, {'O': obj, 'R': recep}) or (None, {}) for info actions (look, inventory, examine, help)."""
    a = (a or '').strip().lower()
    for tmpl, rx in ACTION_PATTERNS:
        m = rx.match(a)
        if m:
            g = m.groups()
            if tmpl in ('goto', 'open', 'close', 'use'):
                return tmpl, {'R': g[0]}
            return tmpl, {'O': g[0], 'R': g[1]}
    return None, {}


def entities(text):
    return ENT_RE.findall(text or '')


def effects(template, roles, obs):
    """Effect atoms of an observation after an action (realized or predicted). 'noeffect' for 'Nothing happens.'"""
    o = (obs or '').strip()
    low = o.lower()
    if not o:
        return frozenset({'unscorable'})
    if low.startswith('nothing happens'):
        return frozenset({'noeffect'})
    R, O = roles.get('R'), roles.get('O')
    eff = set()
    if template == 'goto':
        if R and f'arrive at {R}' in low:
            eff.add('at_R')
        if 'is closed' in low:
            eff.add('closed_seen')
        elif 'you see' in low:
            eff.add('contents_seen')
    elif template == 'open':
        if R and f'you open the {R}' in low:
            eff.add('R_open')
            if 'you see' in low:
                eff.add('contents_seen')
    elif template == 'close':
        if R and f'you close the {R}' in low:
            eff.add('R_closed')
    elif template == 'take':
        if O and f'pick up the {O}' in low:
            eff.add('holding_O')
    elif template == 'move':
        if O and f'move the {O}' in low or (O and f'put the {O}' in low):
            eff.add('O_in_R')
    elif template in PROC_ATOM:
        if O and re.search(rf"you {template} the {re.escape(O)}", low):
            eff.add(PROC_ATOM[template])
    elif template == 'use':
        if R and ('turn on' in low or 'switch on' in low):
            eff.add('R_on')
    return frozenset(eff) if eff else frozenset({'other'})


class Z:
    """Episode-local situational state z_t (reset at every episode)."""

    def __init__(self, room):
        self.receptacles = entities(room)
        self.loc = None
        self.holding = None
        self.open = {}          # recep -> True/False (known)
        self.on = set()         # receptacles turned on (lamps)
        self.obj_loc = {}       # obj -> recep (last seen)
        self.props = {}         # obj -> set('hot','cool','clean')
        self.openable = set()   # receptacle types seen closed or opened

    def copy(self):
        z = Z('')
        z.receptacles = list(self.receptacles)
        z.loc, z.holding = self.loc, self.holding
        z.open = dict(self.open); z.on = set(self.on)
        z.obj_loc = dict(self.obj_loc); z.props = {k: set(v) for k, v in self.props.items()}
        z.openable = set(self.openable)
        return z

    def signature(self):
        return (self.loc, self.holding, frozenset(self.open.items()), frozenset(self.on),
                frozenset(self.obj_loc.items()), frozenset((k, frozenset(v)) for k, v in self.props.items()))

    def _see(self, R, obs):
        """Contents listed for receptacle R in obs ('On the R, you see ...' / 'In it, you see ...')."""
        low = obs.lower()
        m = re.search(r"you see (.*?)(?:\.|$)", low)
        if not m:
            return
        seen = set() if 'nothing' in m.group(1) else set(entities(m.group(1)))
        for o, r in list(self.obj_loc.items()):
            if r == R and o not in seen:
                del self.obj_loc[o]
        for o in seen:
            self.obj_loc[o] = R

    def update(self, action, obs):
        """Apply a realized transition (code projection of the public observation)."""
        tmpl, roles = parse_action(action)
        eff = effects(tmpl, roles, obs)
        R, O = roles.get('R'), roles.get('O')
        low = (obs or '').lower()
        if tmpl == 'goto' and 'at_R' in eff:
            self.loc = R
            if 'closed_seen' in eff:
                self.open[R] = False; self.openable.add(etype(R))
            else:
                if 'is open' in low:
                    self.open[R] = True; self.openable.add(etype(R))
                self._see(R, obs)
        elif tmpl == 'open' and 'R_open' in eff:
            self.open[R] = True; self.openable.add(etype(R)); self._see(R, obs)
        elif tmpl == 'close' and 'R_closed' in eff:
            self.open[R] = False
        elif tmpl == 'take' and 'holding_O' in eff:
            self.holding = O; self.obj_loc.pop(O, None)
        elif tmpl == 'move' and 'O_in_R' in eff:
            self.holding = None; self.obj_loc[O] = R
        elif tmpl in PROC_ATOM and PROC_ATOM[tmpl] in eff:
            self.props.setdefault(O, set()).add(PROP_OF_ATOM[PROC_ATOM[tmpl]])
        elif tmpl == 'use' and 'R_on' in eff:
            self.on.add(R)
        if low.startswith('you are carrying:'):
            ents = entities(obs); self.holding = ents[0] if ents else self.holding
        elif low.startswith('you are not carrying anything'):
            self.holding = None
        return tmpl, roles, eff


def literals(z, roles):
    """Truth values of the fixed condition vocabulary for an action's role binding. Unknown counts as False for a
    positive literal; '~L' is its complement (so '~R_open' means 'not known to be open')."""
    R, O = roles.get('R'), roles.get('O')
    L = {'handempty': z.holding is None}
    if R:
        L['at_R'] = z.loc == R
        L['R_open'] = z.open.get(R) is True
        L['R_closed'] = z.open.get(R) is False
        L['R_on'] = R in z.on
        L['R_here'] = z.loc is not None and (z.loc == R or z.obj_loc.get(R) == z.loc)   # entity co-located with agent
    if O:
        L['holding_O'] = z.holding == O
        L['O_hot'] = 'hot' in z.props.get(O, ())
        L['O_cool'] = 'cool' in z.props.get(O, ())
        L['O_clean'] = 'clean' in z.props.get(O, ())
        if R:
            L['O_in_R'] = z.obj_loc.get(O) == R
    out = set()
    for k, v in L.items():
        out.add(k if v else '~' + k)
    return frozenset(out)


def apply_atoms(z, tmpl, roles, atoms):
    """Symbolic successor used by the planner: the public meaning of each effect atom (schema, not a learned rule)."""
    z = z.copy()
    R, O = roles.get('R'), roles.get('O')
    if 'at_R' in atoms:
        z.loc = R
    if 'closed_seen' in atoms:
        z.open[R] = False
    if 'R_open' in atoms:
        z.open[R] = True
    if 'R_closed' in atoms:
        z.open[R] = False
    if 'holding_O' in atoms:
        z.holding = O; z.obj_loc.pop(O, None)
    if 'O_in_R' in atoms:
        z.holding = None; z.obj_loc[O] = R
    for a, p in PROP_OF_ATOM.items():
        if a in atoms:
            z.props.setdefault(O, set()).add(p)
    if 'R_on' in atoms:
        z.on.add(R)
    return z


# ---------------- goal parsing (public task text) ----------------
GOAL_PATTERNS = [
    ('two', re.compile(r"^(?:put two|find two) (\w+) (?:and put them )?(?:in|on|in/on) (?:a |an |the )?(\w+)")),
    ('look', re.compile(r"^look at (?:a |an |the |some )?(\w+) under (?:a |an |the )?(\w+)")),
    ('look', re.compile(r"^examine (?:a |an |the |some )?(\w+) with (?:a |an |the )?(\w+)")),
    ('proc', re.compile(r"^(clean|heat|cool) (?:a |an |the |some )?(\w+) and put it (?:in|on|in/on) (?:a |an |the )?(\w+)")),
    ('place', re.compile(r"^put (?:a |an |the |some )?(?:(clean|hot|cool) )?(\w+) (?:in|on|in/on) (?:a |an |the )?(\w+)")),
]
PROP_WORD = {'clean': 'clean', 'heat': 'hot', 'hot': 'hot', 'cool': 'cool'}


def parse_goal(task):
    t = task.strip().lower().rstrip('.')
    for kind, rx in GOAL_PATTERNS:
        m = rx.match(t)
        if not m:
            continue
        g = m.groups()
        if kind == 'two':
            return {'kind': 'place', 'X': g[0], 'Y': g[1], 'n': 2, 'prop': None}
        if kind == 'look':
            return {'kind': 'look', 'X': g[0], 'Y': g[1], 'n': 1, 'prop': None}
        if kind == 'proc':
            return {'kind': 'place', 'X': g[1], 'Y': g[2], 'n': 1, 'prop': PROP_WORD[g[0]]}
        return {'kind': 'place', 'X': g[1], 'Y': g[2], 'n': 1, 'prop': PROP_WORD.get(g[0]) if g[0] else None}
    return None


def goal_met(z, goal):
    if goal['kind'] == 'look':
        return bool(z.holding and etype(z.holding) == goal['X'] and z.loc and any(
            etype(l) == goal['Y'] and (l == z.loc or z.obj_loc.get(l) == z.loc) for l in z.on))
    cnt = {}
    for o, r in z.obj_loc.items():
        if etype(o) == goal['X'] and etype(r) == goal['Y'] and (goal['prop'] is None or goal['prop'] in z.props.get(o, ())):
            cnt[r] = cnt.get(r, 0) + 1
    return any(v >= goal['n'] for v in cnt.values())
