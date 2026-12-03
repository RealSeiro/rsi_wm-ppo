from state import Z, parse_action, effects, literals, parse_goal, goal_met
from belief import Belief
ROOM = "You are in the middle of a room. Looking quickly around you, you see a cabinet 1, a cabinet 2, a countertop 1, a fridge 1, a microwave 1, a sinkbasin 1, a shelf 1."
def ep(B, e, steps, obj, rec):
    z = Z(ROOM)
    for i,(a,o) in enumerate(steps):
        t,r = parse_action(a); pl = literals(z,r); z.update(a,o); B.absorb(e,i,t,r,pl,effects(t,r,o),None,set())
    return z
B = Belief()
for e,(o,src,dst) in enumerate([("mug 1","countertop 1","cabinet 1"),("apple 2","shelf 1","cabinet 2"),("cup 3","countertop 1","shelf 1"),("pear 4","shelf 1","cabinet 1")]):
    steps = [(f"go to {src}", f"You arrive at {src}. On the {src}, you see a {o}, a knife 1."),
             (f"take {o} from {src}", f"You pick up the {o} from the {src}."),
             ("go to fridge 1", "You arrive at fridge 1. The fridge 1 is closed."),
             (f"cool {o} with fridge 1", f"You cool the {o} using the fridge 1."),
             (f"go to {dst}", f"You arrive at {dst}. The {dst} is closed." if 'cabinet' in dst else f"You arrive at {dst}. On the {dst}, you see nothing."),
             *( [(f"open {dst}", f"You open the {dst}. The {dst} is open. In it, you see nothing.")] if 'cabinet' in dst else []),
             (f"move {o} to {dst}", f"You move the {o} to the {dst}.")]
    z = ep(B, e, steps, o, dst)
for h in B.H.values(): print(h.id, h.status, sorted(B.condition(h)), B.scope_repr(h))
print(parse_goal("put a cool tomato in cabinet."), parse_goal("find two pen and put them in drawer."), parse_goal("look at bowl under the desklamp."), parse_goal("clean some cloth and put it in bathtubbasin."))
z = Z(ROOM); z.update("go to countertop 1", "You arrive at countertop 1. On the countertop 1, you see a tomato 1.")
g = parse_goal("put a cool tomato in cabinet.")
print("plan:", B.plan(z, g))
# look task: lamp is an object on desk 1
B2 = Belief()
for e,(o,src,lampdesk) in enumerate([("alarmclock 1","desk 2","desk 1"),("book 2","bed 1","sidetable 1"),("cd 1","shelf 1","desk 1")]):
    lamp = "desklamp %d" % (e % 2 + 1)
    ep(B2, e, [(f"go to {src}", f"You arrive at {src}. On the {src}, you see a {o}."),
               (f"take {o} from {src}", f"You pick up the {o} from the {src}."),
               (f"go to {lampdesk}", f"You arrive at {lampdesk}. On the {lampdesk}, you see a {lamp}, a pen 1."),
               (f"use {lamp}", f"You turn on the {lamp}.")], o, None)
print([(h.id,h.status,sorted(B2.condition(h))) for h in B2.H.values() if h.tmpl=='use'])
z = Z(ROOM.replace("shelf 1.","shelf 1, a desk 1, a bed 1.")); z.update("go to desk 1","You arrive at desk 1. On the desk 1, you see a desklamp 1, a mug 4.")
z.update("go to bed 1","You arrive at bed 1. On the bed 1, you see a pillow 2.")
print("look plan:", B2.plan(z, parse_goal("look at mug under the desklamp."))[0])
