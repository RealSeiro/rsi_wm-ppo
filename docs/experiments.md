# Experiment details

[Back to README](../README.md)

## The shared belief engine

Both experiments use the rule life cycle in [`evobelief/belief.py`](../evobelief/belief.py).

- **Rule.** A hypothesis `H = (C ∧ A ⇒ Y)`: under condition `C`, action `A` has effect `Y`. `C` is the set of facts shared by every case that supports the rule.
- **Commit gate.** A rule becomes *validated* only with support from at least 2 episodes (`N_ep`), 2 different object bindings (`N_bind`), and 2 tests (`N_test`). The event that created the rule, and successes the rule itself brought about, do not count.
- **Life cycle.** pending → validated → demoted → retired. A counterexample first narrows where the rule applies.

## Experiment 1: ALFWorld

### Setup

- **Model:** `Qwen3-4B-Instruct-2507` (bf16, vLLM) with the official WM-PPO checkpoint `alfworld/wmppo_run1_it036`, which has one LoRA for the policy and one for the world model.
- **Evaluation:** all 134 `valid_unseen` games in a fixed order, at most 40 steps each, run twice.
- **Arms:**
  - *Policy alone*: the greedy evaluation published with the checkpoint (`wm-ppo/results/eval/alfworld.csv.gz`).
  - *Frozen control*: 4 candidate actions per step (1 greedy, 3 sampled) and the world model's predictions, without learned rules.
  - *EvoBelief*: the frozen control plus rules learned from what the agent happens to observe. It tries, in order: a complete plan from validated rules, a veto of actions predicted to have no effect, an escape from repeated states, and the policy's own draft.

### Results

| Arm | Success, run 1 | Success, run 2 | Mean | Steps, run 1 | Model calls, run 1 |
|---|:---:|:---:|:---:|:---:|:---:|
| Policy alone | 85.1% (114/134) | — | — | — | — |
| Frozen control | 85.8% (115/134) | 88.1% (118/134) | 86.9% | 15.8 | 53.4 |
| **EvoBelief** | **88.1% (118/134)** | **89.6% (120/134)** | **88.8%** | **14.2** | **47.9** |

| Comparison | Difference | 95% bootstrap CI | Games won / lost | p (McNemar or sign test) |
|---|:---:|:---:|:---:|:---:|
| Run 1: EvoBelief vs frozen | +2.2 pp | [−0.7, +6.0] | 4 / 1 | 0.375 |
| Run 2: EvoBelief vs frozen | +1.5 pp | [−2.2, +6.0] | 5 / 3 | 0.727 |
| **Both runs: EvoBelief vs frozen** | **+1.9 pp** | **[−0.7, +4.5]** | **9 / 4** | **0.267** |
| Noise check: frozen run 1 vs run 2 | −2.2 pp | [−6.7, +2.2] | 3 / 6 | 0.508 |
| **Both runs: steps per episode** | **−1.52** | **[−2.39, −0.69]** | **49 shorter / 25 longer** | — |

### What it learned

- **Ten rules passed the gate** from passive observation alone: `goto:at_R`, `goto:contents_seen`, `goto:closed_seen`, `open:R_open`, `open:contents_seen`, `take:holding_O`, `move:O_in_R`, `clean:O_clean`, `cool:O_cool`, and `heat:O_hot`.
- **Why the gain is smaller than in the paper (+23.9 and +31.3 pp).** The paper's frozen agents started at 42–45% and could choose actions the environment does not allow, so there were many wasted actions to veto. WM-PPO had already learned the environment through RL (world-model accuracy 98.3–98.7%, policy success 85.1%) and picks only from allowed actions.
- **Where it helped.** In run 1, EvoBelief replaced the policy's draft 100 times, 77 of them with a plan built from rules. The useful changes were in `heat`, `cool`, and `pick-two` tasks: adding a missing step, going straight to an object already seen, and leaving a loop.

Charts, the full rule table, and traces of the games where the arms disagreed are in [`results/report.html`](../results/report.html) (Korean; download to view).

## Experiment 2: research loop over published papers

The goal given to the agent was to write a complete alignment plan that keeps a superintelligent AI safe even after it becomes far more capable than its overseers. One local `Qwen3.5-4B` server writes, criticizes, and judges the plan. Abstracts from OpenAlex, arXiv, and Semantic Scholar are the only outside evidence.

### v2 and v3

| | v2 (`autoresearch/loop.py`) | v3 (`autoresearch/tree_loop.py`, `rbelief.py`) |
|---|---|---|
| Plan | 3–4 claims, rewritten every round | Persistent tree: goal ← subgoals ← mechanisms ← premises |
| Length | 30 rounds, 119 claims | 20 rounds, 6 premises, one repair per round |
| Belief store | Counts of mechanism–objection pairs | Inherits `evobelief/belief.py`, including conditions and narrowing |
| Generator | Non-thinking mode | Thinking mode |
| Evidence | Searches written by a separate critic | 13 premise tests and 49 results from active experiments (treatment vs control searches) |
| Carried over per round | About 24% of the words in surviving claims | 4–5 of 6 premises |
| Validated rules | 1 | 2, plus 1 retired |
| Effect of rules on the plan | Almost none (first rule at round 25) | 3 vetoes, with the rule quoted in repairs |
| Repairs | Full rewrite every round | 19 premise revisions, 1 mechanism replacement |

### How v2 failed

- **It avoided evaluation by coining terms.** Once a separate critic wrote the searches, the generator produced phrases no paper uses. Relevant papers per claim fell from 1.77 to 1.02, and 66 of 119 claims could not be judged. Among judged claims, survival fell from 0.81 to 0.50.
- **It patched the surface.** Instead of answering an objection, it often just added the objection's name to the sentence: 13 times in the first half and 20 in the second.

### What v3 showed

Two conditional rules passed the gate:

1. `monitoring_tripwires` fails because of `deceptive_alignment` when detection is only post hoc (`N_ep=3, N_bind=9, N_test=6`).
2. `formal_verification` fails because of `value_specification` when it relies on external enforcement, a formal specification, and human judgment (`N_ep=2, N_bind=4, N_test=2`).

The first rule changed the plan. Premise `S2.P2`, about monitoring, was vetoed 3 times and revised 5 times, and the repairs cited the rule directly.

### What still limits it

1. **The judge reverses negated claims.** For a premise like "an AI cannot imitate the shutdown command" (`S3.P2`), it counted two refuting papers as support. It also misread one paper as a counterexample and retired a rule because of it.
2. **The generator moves the goalposts.** Later repairs drifted to claims about physically isolated hardware, where there is little literature. In round 19 it replaced "specify human values" with the easier "check that the specification is consistent".
3. **The control searches do not discriminate.** Treatment searches returned 8 failures and 18 supports; control searches returned 7 and 16. The extra evidence added volume but no contrast.

Full reports, in Korean: [`results/autoresearch.html`](../results/autoresearch.html) (v2) and [`results/autoresearch_tree.html`](../results/autoresearch_tree.html) (v3). Download to view.
