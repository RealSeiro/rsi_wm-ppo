# Can an Agent's Judgment Improve from Experience?

[Blog post (Korean)](https://realseiro.github.io/projects/experience-judgment/)

What happens if an AI agent writes down its own rules as it goes, and throws out the ones that turn out to be wrong? Does it make better decisions? I tried this in two places: household games, and a loop that revises a research plan by looking up papers.

The method comes from the [EvoBelief](https://arxiv.org/abs/2610.12789) paper, which I re-implemented. For the games I added it to a model already trained with [WM-PPO](https://arxiv.org/abs/2611.12200). I didn't train anything myself.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/results-dark.svg">
  <img alt="Steps per episode fell from 15.8 to 14.2 in run 1 and from 15.6 to 14.1 in run 2. Success rose from 85.8% to 88.1% and from 88.1% to 89.6%, which is within noise." src="docs/assets/results-light.svg">
</picture>

**Short version**

- The agent takes 1.52 fewer steps per episode (95% CI [−2.39, −0.69]) and makes about 10% fewer model calls.
- I can't say it succeeds more often. The success rate went up 1.9 points (95% CI [−0.7, +4.5], p = 0.267), but two runs without any rules already differ by 2.2.
- The research loop runs, but the 4B model often reads negated sentences backwards, and the rules don't help with that.

## How it works

```mermaid
flowchart LR
    A["Act"] --> B["See what happens"]
    B --> C["Write a rule:<br/>in condition C, action A causes Y"]
    C --> D{"Still true in<br/>later episodes?"}
    D -- yes --> E["Use it to plan<br/>and block bad moves"]
    D -- no --> F["Narrow it or drop it"]
    E --> A
    F --> A
```

A typical rule is "if you're holding something at the fridge and you cool it, it becomes cool." The agent can't use a rule after seeing it work once. It has to work again in other games, with other objects. If it fails, its conditions get narrower, and if it keeps failing it gets dropped.

Both experiments use the same code, [`evobelief/belief.py`](evobelief/belief.py).

## Results

### 1. Household games (ALFWorld)

I ran 134 games from the unseen split, twice. The control is the same agent without the rules.

| | Success, run 1 | Success, run 2 | Steps per episode | Model calls per episode |
|---|:---:|:---:|:---:|:---:|
| Control | 85.8% | 88.1% | 15.7 | 53.1 |
| **With EvoBelief** | **88.1%** | **89.6%** | **14.2** | **47.7** |

Steps and calls are averages over both runs, including failed games.

The biggest difference was on "put a cool mug in cabinet." The control put the mug away without cooling it, went and opened the fridge, came back for the mug, washed it, and eventually ran out of steps at 40. With the rules, the agent finished in 9. There are games that went the other way too, including one that took 35 steps instead of 10.

The base model was already solving about 85% of the games, so there wasn't much room for the rules to help.

### 2. Research loop

I couldn't train models inside the loop on a 12 GB GPU, so paper search takes the place of experiments. Qwen3.5-4B writes a plan for keeping superintelligent AI safe, looks for papers that argue against it, and revises the plan.

| | v2: flat list of claims | v3: argument tree |
|---|---|---|
| Rounds | 30 | 20 |
| Kept from one round to the next | About 24% of the words, even in claims that survived | 4–5 of 6 premises |
| Rules validated | 1 | 2 |
| Outcome | Claim survival fell from 0.81 to 0.50 | Rules blocked a premise 3 times and changed the plan, but the grading made mistakes |

v2 rewrote the whole plan every round, and the plan got vaguer instead of better. In round 27 it proposed a "learnable, non-deterministic mapping function." By round 30 the same idea had become "deterministic, non-learnable." Hardly any papers match phrases like these, so there was little to refute them with. In v3 the agent keeps the plan and fixes one weak spot per round.

[docs/experiments.md](docs/experiments.md) has the full setup, all the numbers, and more of what went wrong.

## Quick start (no GPU)

All the logs are in the repo, so you can recompute the numbers above with just Python 3.

```bash
git clone --recursive https://github.com/RealSeiro/rsi_wm-ppo.git
cd rsi_wm-ppo

python evobelief/test_offline.py        # check that the rule engine runs
python evobelief/analyze.py             # experiment 1
python autoresearch/analyze.py          # experiment 2, v2
python autoresearch/analyze_tree.py     # experiment 2, v3
```

`evobelief/analyze.py` prints the run 1 success rates, which should be `85.82` for `frozen` (the control) and `88.06` for `evobelief`. Results for both runs combined are in `results/summary.json`.

Running the agents from scratch takes WSL2 or Linux and a 12 GB NVIDIA GPU. The steps are in [docs/reproduce.md](docs/reproduce.md).

## Limitations

- I originally wanted to train the rules into the weights with RL, and I didn't get that far. Here they sit on top of a model that has already been trained.
- Experiment 1 covers one benchmark and one checkpoint, with two runs.
- Experiment 2 has one run per version and no control, so it only shows that the loop works, not that it makes research better.
- The 4B model also grades its own plan, and it only sees abstracts. For the premise "the AI cannot imitate a shutdown command," it found two papers saying an AI might resist shutdown and counted them as support.

## Repository

| Path | Contents |
|---|---|
| [`evobelief/`](evobelief/) | Experiment 1 and the rule engine |
| [`autoresearch/`](autoresearch/) | Experiment 2 (v2 and v3) |
| [`runs/`](runs/) | Raw logs, including test runs and discarded ones |
| [`results/`](results/) | Result JSON and HTML reports (in Korean, download to open) |
| [`tools/`](tools/) | Setup and run scripts |
| [`wm-ppo/`](https://github.com/nuskonghou/wm-ppo) | Original WM-PPO code (submodule) |

## Credits

The methods come from these two papers, so please cite them if you use this.

- Wang et al. (2026). [*EvoBelief: Falsifiable World Models for Self-Improving LLM Agents*](https://arxiv.org/abs/2610.12789). NeurIPS 2026 Workshop: Towards Test-Time Continual Learning Agents.
- Gao et al. (2026). [*Learning to Act with World Models by Valuing What Comes Next*](https://arxiv.org/abs/2611.12200). [Code](https://github.com/nuskonghou/wm-ppo) · [Checkpoints](https://huggingface.co/nuskonghou/wm-ppo)

I'm [Dohyun Kim](https://realseiro.github.io). This was my senior-team project at Aing, the AI club at Gachon University.

## License

[Apache License 2.0](LICENSE). `wm-ppo` keeps its own license.
