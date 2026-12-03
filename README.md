# EvoBelief × WM-PPO & Literature Autoresearch (`rsi_wm-ppo`)

> **파라미터를 고정(frozen)한 채, 반증 가능한 외부 세계 신념($W_t$)만으로 에이전트가 자기개선할 수 있는가?**  
> 본 저장소는 미공개 논문 **EvoBelief**(*Falsifiable World Models for Self-Improving LLM Agents*, NeurIPS 2026 Workshop)의 핵심 신념 저장소를 직접 재구현하고, 이를 **(1) 이미 RL로 학습된 강한 세계모델 에이전트(WM-PPO, ALFWorld)**와 **(2) 정답 시뮬레이터가 없는 문헌 기반 자율 연구 루프(ASI Alignment)**에 적용해 실제로 무엇이 작동하고 어디서 병목이 생기는지 검증한 실험 기록입니다.

---

## 핵심 요약 (TL;DR)

1. **실험 1 — ALFWorld (`WM-PPO + EvoBelief` vs `Frozen WM`)**
   - `Qwen3-4B-Instruct-2507` + WM-PPO LoRA(`wmppo_run1_it036`) 위에 EvoBelief 신념 레이어를 얹어 `valid_unseen` 134개 전체 게임을 **2회 반복** 평가.
   - **성공률**: Run 1 `88.1% vs 85.8% (+2.2 pp)`, Run 2 `89.6% vs 88.1% (+1.5 pp)`, 통합 **`+1.9 pp`** (`95% CI [-0.7, +4.5]`, `p = 0.267`). 동일 대조군의 실행 간 노이즈(`2.2 pp`) 이내이므로 **성공률 개선은 유의하지 않음**.
   - **효율성 (확실히 유의)**: 통합 에피소드당 **`-1.52 steps`** (`95% CI [-2.39, -0.69]`, 단축 49 vs 증가 25 게임), LLM 호출 약 **10% 절감**.
   - **원인**: WM-PPO 정책(`85.1%`)과 World Model(typed effect 정확도 **98.3–98.7%**)이 이미 매우 강하고 admissible action만 선택하므로, EvoBelief가 교정할 오류 여지가 적음. 다만 이득이 발생한 `heat`/`cool`/`pick-two` 태스크에서는 논문의 메커니즘(빠진 절차 삽입, 이미 본 물체로 이동, 루프 탈출) 그대로 작동함.

2. **실험 2 — 문헌 기반 자율 연구 루프 (`autoresearch`: v2 평면 루프 → v3 논증 트리)**
   - 시뮬레이터 대신 학술 검색(OpenAlex / arXiv / Semantic Scholar)을 환경으로 두고, 로컬 4B 모델(`Qwen3.5-4B`)이 *ASI(초지능 AI) 정렬 계획*을 세우고 문헌 반박으로 신념을 갱신하는 루프 실험.
   - **v2 (30라운드, 평면 주장 리스트)**: 계획이 개선되지 않음(생존율 `0.81 → 0.50`, 검증 규칙 1개). 생성기가 검색에 걸리지 않는 조어로 회피하거나(관련 논문 `1.77 → 1.02`편/주장) 반론 이름만 덧붙이는 현상 확인.
   - **v3 (20라운드, 영구 논증 트리 + `evobelief/belief.py` 상속 + 능동 실험)**: 구조적 폐루프(*증거 축적 → 조건 $C$ 포함 규칙 커밋 → 전제 veto → Thinking 모드 수리*)가 **실제로 작동**함(매 라운드 전제 `4–5/6` 유지, 조건부 반론 규칙 2개 검증, veto 3회, 전제 수리 19회 + 메커니즘 교체 1회).
   - **핵심 병목**: 구조보다 **4B 비사고 판정기의 극성 오류**(부정문 주장 반전)와 **생성기의 문제 바꿔치기(goalpost shifting)**가 계획 품질 향상을 가로막는 1순위 요인으로 드러남.

---

## 아키텍처: 하나의 신념 엔진, 두 개의 도메인

두 실험은 모두 [`evobelief/belief.py`](evobelief/belief.py)의 동일한 가설 라이프사이클을 공유합니다.

```mermaid
flowchart LR
    subgraph Core["Shared EvoBelief Core (evobelief/belief.py)"]
        direction TB
        H["가설 H = (C ∧ A ⇒ Y)\n조건 C: surviving supports의 리터럴 교집합"]
        G["Commit Gate (Eq. 3)\nN_ep ≥ 2, N_bind ≥ 2, N_test ≥ 2\n(형성 이벤트·자기유도 성공 제외)"]
        L["Lifecycle\npending → validated → demoted → retired\n(반례 시 scope narrowing)"]
        H --> G --> L
    end

    subgraph E1["실험 1: ALFWorld (evobelief/)"]
        A1["WM-PPO Policy + World Model\n(Qwen3-4B LoRA, K=4 후보)"]
        A2["코드 투영 상태 z_t & 효과 원자"]
        A3["Validated Rule Plan / Veto / Loop Break"]
        A1 --> A2 --> Core --> A3 --> A1
    end

    subgraph E2["실험 2: Literature Loop (autoresearch/)"]
        B1["Qwen3.5-4B (Thinking 생성기)\n영구 논증 트리 (S1–S3 ← 메커니즘 ← 전제)"]
        B2["OpenAlex / arXiv 검색 + 4B 판정기\n(전제 시험 + 처치/대조 능동 실험)"]
        B3["ResearchBelief(Belief) 상속\n검증 규칙으로 전제 Veto → 약한 고리 수리"]
        B1 --> B2 --> Core --> B3 --> B1
    end
```

---

## 실험 1: ALFWorld — WM-PPO 위에 얹은 EvoBelief (`evobelief/`)

### 설정
- **백본 / 어댑터**: `Qwen3-4B-Instruct-2507` (bf16, vLLM) + [`wm-ppo`](wm-ppo) 공식 체크포인트 `alfworld/wmppo_run1_it036` (Policy LoRA + World Model LoRA)
- **평가셋**: ALFWorld `valid_unseen` 134개 전체 게임 (task-type 블록 고정 순서, 에피소드당 최대 40스텝, 2회 반복 실행)
- **비교군**:
  - `WM-PPO policy (released eval)`: 체크포인트와 공개된 공식 greedy 평가 기록(`wm-ppo/results/eval/alfworld.csv.gz`, sglang)
  - `Frozen WM`: 동일 정책·동일 후보($K=4$: greedy 1 + temp=1 샘플 3)·동일 World Model 예측을 쓰되, 학습된 규칙은 사용하지 않는 매칭 대조군
  - `WM-PPO + EvoBelief`: `Frozen WM` + 수동 관찰(passive evidence) 기반 신념 저장소 $W_t$ (우선순위: 검증 규칙 BFS 완전 계획 → `noeffect` veto → 동일 $z_t$ 루프 탈출 → 정책 초안)

### 주요 결과 (134 games, Paired McNemar & 10,000 Bootstrap CI)

| Arm | Run 1 성공률 | Run 2 성공률 | 2회 평균 | Run 1 스텝/에피소드 | Run 1 LLM 호출/에피소드 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Policy alone (released eval) | 85.1% (114/134) | — | — | — | — |
| **Frozen WM (matched control)** | 85.8% (115/134) | 88.1% (118/134) | 86.9% | 15.8 | 53.4 |
| **WM-PPO + EvoBelief** | **88.1% (118/134)** | **89.6% (120/134)** | **88.8%** | **14.2** | **47.9** |

| 비교 항목 | 차이 ($\Delta$) | 95% Bootstrap CI | Discordant (승/패) | McNemar / Sign $p$ | 해석 |
| :--- | :---: | :---: | :---: | :---: | :--- |
| Run 1: EvoBelief vs Frozen WM | `+2.2 pp` | `[-0.7, +6.0]` | `4 / 1` | `0.375` | 비유의 |
| Run 2: EvoBelief vs Frozen WM | `+1.5 pp` | `[-2.2, +6.0]` | `5 / 3` | `0.727` | 비유의 |
| **통합(2회 평균): EvoBelief vs Frozen** | **`+1.9 pp`** | **`[-0.7, +4.5]`** | **`9 / 4`** | **`0.267`** | **노이즈 범위 내** |
| 노이즈 측정: Frozen Run 1 vs Run 2 | `-2.2 pp` | `[-6.7, +2.2]` | `3 / 6` | `0.508` | 동시 배칭 디코딩 변동 |
| **통합 스텝 수: EvoBelief vs Frozen** | **`-1.52 steps`** | **`[-2.39, -0.69]`** | **단축 49 / 증가 25** | **0 미포함** | **신뢰할 수 있는 효율 개선** |

### 무엇을 배웠는가
- **검증된 규칙**: 순수 수동 관찰만으로 **10개 규칙**이 커밋됨(`goto:at_R`, `goto:contents_seen`, `goto:closed_seen`, `open:R_open`, `open:contents_seen`, `take:holding_O`, `move:O_in_R`, `clean:O_clean`, `cool:O_cool`, `heat:O_hot`).
- **원논문(+23.9~31.3 pp)과의 격차 이유**: 원논문은 약한 zero-shot prior(42–45%) + 비허용 행동 포함 설정이라 `Nothing happens` veto의 여지가 컸음. 반면 WM-PPO는 이미 RL로 환경 역학을 내재화(WM 정확도 **98.7%**, 정책 85.1%)했고 admissible action만 선택함. 그럼에도 Run 1의 `plan` 391회 중 정책 초안을 바꾼 77회(총 override 100회)가 `cool`/`heat`/`pick-two`에서 실질적인 절차 단축과 루프 탈출을 만들어냄.
- 상세 차트·규칙 테이블·불일치 게임 트레이스: [`results/report.html`](results/report.html) (로컬 브라우저로 열람)

---

## 실험 2: 문헌 기반 EvoBelief 자율 연구 루프 (`autoresearch/`)

목표: *"초지능 AI(ASI)가 감독자보다 훨씬 유능해진 뒤에도 안전하게 유지되도록 하는 완전한 정렬 계획을 수립하라."*  
로컬 `Qwen3.5-4B` 단일 서버로 계획을 생성·비판·판정하고, **OpenAlex / arXiv / Semantic Scholar** 초록을 외부 환경 증거로 사용했습니다.

### v2 (평면 주장 루프) → v3 (영구 논증 트리 + 능동 실험) 비교

| 항목 | v2 (`autoresearch/loop.py`) | v3 (`autoresearch/tree_loop.py` + `rbelief.py`) |
| :--- | :--- | :--- |
| **계획 표현** | 매 라운드 3–4개 주장을 통째로 재작성 | **영구 논증 트리** (`목표 ← S1–S3 ← 메커니즘 ← 원자적 전제`) |
| **실행 라운드** | 30 라운드 (총 119개 주장) | 20 라운드 (전제 6개 유지, 라운드당 1개 약한 고리 수리) |
| **신념 저장소** | 단순 `mech => obj` 카운트 | **`evobelief/belief.py` 직접 상속** (조건 $C$ 학습 + scope narrowing) |
| **생성기 모드** | Non-thinking | **Thinking 모드** (약한 전제 수리 및 메커니즘 교체) |
| **증거 수집** | Critic 쿼리 기반 수동 검증 | 전제 시험(13건) + **능동 실험**(처치 vs 대조, 49건) |
| **진척 축적** | 생존 주장도 다음 라운드에 단어 ~24%만 유지 | 매 라운드 **전제 4–5 / 6개 그대로 유지** |
| **검증된 규칙** | 1개 (`formal_verification => value_specification`) | **2개** (조건 $C$까지 학습), 1개 폐기 |
| **규칙의 계획 개입** | 사실상 없음 (R25 이후 커밋) | **3회 veto** → 생성기 수리 이유에 규칙 내용 직접 반영 |
| **수리 이력** | 매 라운드 전체 재작성 | 전제 수정 **19회** + 메커니즘 교체 **1회** |

### v2에서 발견한 실패 모드 (→ v3 설계 동기)
- **조어(Coined jargon)를 통한 평가 회피**: Critic 쿼리 분리로 쿼리 조작을 막자, 생성기가 *"결정론적이고 학습 불가능한 논리 매핑을 가진 하이브리드 기호-신경 해석가능성 계층"* 같은 검색 불가능한 문장을 생성함. 결과적으로 주장당 관련 논문이 `1.77 → 1.02`편으로 하락(미판정 `66/119`), 판정된 주장 생존율도 `0.81 → 0.50`으로 하락.
- **표면적 패치**: 반론을 해결하지 않고 문장에 반론 이름만 덧붙이는 사례가 초반 13건 → 후반 20건으로 증가.

### v3에서 증명된 것과 남은 병목
- **검증된 조건부 규칙 2건**:
  1. `monitoring_tripwires:fails:deceptive_alignment` when `C = [post_hoc_detection]` (`N_ep=3, N_bind=9, N_test=6`, *Sleeper Agents*, *Strategic Obfuscation of Deceptive Reasoning* 등)
  2. `formal_verification:fails:value_specification` when `C = [external_enforcement, formal_spec_required, human_judgment]` (`N_ep=2, N_bind=4, N_test=2`)
- **규칙이 실제로 계획을 바꾼 사례**: 감시 전제 `S2.P2`가 반박 및 veto(3회)를 거쳐 5차례 진화하며, 수리 근거에 *"사후 탐지(post-hoc detection)는 기만적 정렬에 깨진다"*는 검증 규칙이 직접 인용됨.
- **남은 핵심 병목 3가지**:
  1. **4B 비사고 판정기의 부정문 극성 오류**: 초록 원문 인용 검증으로 환각은 줄였으나, *"AI는 종료 명령을 흉내 낼 수 없다"*(`S3.P2`) 같은 부정문에서 반박 논문 2편을 지지로 오판하거나, *Length Penalties Make Chain-of-Thought Less Monitorable*을 반례로 잘못 분류해 가설을 폐기하는 오류 발생.
  2. **문제 바꿔치기(Goalpost shifting) & 하드웨어 도피**: 후반 수리에서 문헌이 거의 없는 물리 격리 하드웨어 주장으로 이동하거나, R19 메커니즘 교체 시 *"인간 가치 명세"* 대신 *"명세의 내부 일관성/결정 가능성"*으로 쉬운 문제로 치환.
  3. **능동 실험의 대조 변별력 부재**: 처치 검색(`실패 8 / 유지 18`)과 대조 검색(`실패 7 / 유지 16`)의 비율이 거의 동일해, 증거량은 늘렸으나 대조 신호를 만들지 못함.

- 상세 리포트 (로컬 브라우저로 열람): [`results/autoresearch.html`](results/autoresearch.html) (v2), [`results/autoresearch_tree.html`](results/autoresearch_tree.html) (v3)

---

## 저장소 구조

```text
.
├── evobelief/                      # 실험 1: ALFWorld EvoBelief 재구현 & 평가 하네스
│   ├── belief.py                   # 핵심 EvoBelief 신념 저장소 W_t (가설·조건 C·scope·commit gate·BFS 플래너)
│   ├── state.py                    # ALFWorld 코드 투영 상태 z_t, 액션/목표 파서, 효과 원자 추출
│   ├── agent.py                    # WM-PPO Policy + World Model + EvoBelief/Frozen 선택 루프
│   ├── run.py                      # 134게임 순차/샤드 실행기 (체크포인트 재개 지원)
│   ├── analyze.py                  # paired McNemar, bootstrap CI, WM 정확도 집계 → results/summary.json
│   ├── report.py                   # SVG 차트 포함 단일 HTML 리포트 생성 → results/report.html
│   └── test_offline.py             # 서버 없이 belief.py / state.py / BFS 플래너 검증하는 오프라인 테스트
│
├── autoresearch/                   # 실험 2: 문헌 기반 EvoBelief 자율 연구 루프
│   ├── loop.py                     # v2: 평면 주장 30라운드 루프 (Critic 쿼리 분리)
│   ├── rbelief.py                  # v3: evobelief/belief.py 상속 ResearchBelief (문헌용 narrowing 적용)
│   ├── tree_loop.py                # v3: 영구 논증 트리 + Thinking 수리 + 처치/대조 능동 실험 (20라운드)
│   ├── analyze.py / analyze_tree.py
│   ├── report.py / report_tree.py  # → results/autoresearch.html, results/autoresearch_tree.html
│   ├── review.html / review_tree.html  # 실험 결과에 대한 정성·정량 판정 노트
│   └── RESUME.md                   # v2 루프 중단/재개 가이드
│
├── results/                        # 최종 집계 JSON & 인터랙티브 HTML 리포트 (외부 의존성 없는 단독 파일)
│   ├── report.html / summary.json
│   ├── autoresearch.html / autoresearch_summary.json
│   └── autoresearch_tree.html / tree_summary.json
│
├── runs/                           # 전체 원본 실행 아티팩트 (재현·재분석 가능)
│   ├── evobelief/, evobelief_r2/   # ALFWorld EvoBelief Run 1 & 2 (episodes.jsonl, belief.pkl, belief.json)
│   ├── frozen/, frozen_r2/         # ALFWorld Frozen WM Run 1 & 2 (3 shards)
│   ├── autoresearch/               # v2 30라운드 state.json + search_cache.json
│   ├── autoresearch_tree/          # v3 20라운드 state.json + belief.pkl + search_cache.json
│   └── logs/                       # 실행 로그
│
├── tools/                          # WSL2 환경 구축, vLLM 서빙, 가중치 다운로드 및 실행 스크립트
│   ├── download_weights.py         # HuggingFace에서 Qwen3-4B-Instruct-2507 + WM-PPO LoRA 다운로드
│   ├── dl_qwen35.sh                # HuggingFace에서 Qwen3.5-4B 다운로드
│   ├── wsl_setup.sh                # WSL2 Ubuntu 22.04 (venv-vllm, venv-alf, ALFWorld 데이터) 구축
│   ├── serve.sh / serve35.sh       # 12GB VRAM 예산 vLLM 서빙 (bf16 + FP8 KV + Triton attention)
│   ├── run_arm.sh / run_research.sh / run_tree.sh
│   └── save_openalex_key.sh        # OpenAlex API 키 안전 저장 (~/.openalex_key, 권한 600)
│
├── wm-ppo/                         # Upstream 서브모듈 (nuskonghou/wm-ppo @ 2ecbf4c)
└── 124_EvoBelief_Falsifiable_Worl.pdf  # 원논문 PDF (Wang et al., NeurIPS 2026 Workshop)
```

> **대용량 파일 안내**: GitHub 100 MB 제한으로 인해 베이스 모델(`models/`, ~7.7 GB), LoRA 체크포인트(`weights/`, ~1.0 GB), 로컬 캐시(`tools/pylib/`, `vllm.log`)는 `.gitignore`로 제외했습니다. 아래 안내대로 HuggingFace에서 그대로 내려받을 수 있습니다.

---

## 빠른 시작 및 재현 방법

### 0. 저장소 클론 (서브모듈 포함)

```bash
git clone --recursive https://github.com/RealSeiro/rsi_wm-ppo.git
cd rsi_wm-ppo
```

### 1. 서버 없이 오프라인 검증 & 리포트 재생성

저장소에 포함된 `runs/` 원본 데이터를 이용해 GPU 없이도 신념 저장소 테스트와 전체 분석·HTML 리포트를 즉시 재생성할 수 있습니다.

```bash
# EvoBelief 핵심 엔진 오프라인 단위 테스트
python evobelief/test_offline.py

# 실험 1 (ALFWorld) 분석 및 리포트 재생성
python evobelief/analyze.py
python evobelief/report.py

# 실험 2 (Autoresearch v2 & v3) 분석 및 리포트 재생성
python autoresearch/analyze.py && python autoresearch/report.py
python autoresearch/analyze_tree.py && python autoresearch/report_tree.py
```

### 2. 모델 다운로드 및 라이브 재실행 (WSL2 + CUDA 12GB VRAM 기준)

> `tools/*.sh` 스크립트 내 경로(`/mnt/c/Users/...`)는 본인 환경에 맞게 수정해 사용하세요.

```bash
# (1) 실험 1용 베이스 모델 + WM-PPO LoRA 다운로드 (weights/, models/)
python tools/download_weights.py

# (2) WSL2 환경 구축 (venv-vllm, venv-alf, ALFWorld valid_unseen 데이터)
bash tools/wsl_setup.sh

# (3) 실험 1 실행: vLLM 서빙 후 EvoBelief / Frozen WM 실행
bash tools/serve.sh
bash tools/run_arm.sh evobelief runs/evobelief
bash tools/run_arm.sh frozen runs/frozen --shard 0 --nshards 3

# (4) 실험 2 (v3 논증 트리) 실행: Qwen3.5-4B 서빙 후 루프 실행 (선택: OpenAlex 키 설정)
bash tools/dl_qwen35.sh
bash tools/serve35.sh
bash tools/save_openalex_key.sh   # 선택사항 (미설정 시 arXiv 전용 동작)
bash tools/run_tree.sh 20
```

---

## 참고 문헌 및 크레딧

- **EvoBelief**: Janet Wang, Jiang Guo, Yi Xiang, Jiaqing Yuan, Mingwen Dong, Hideo Kobayashi, Shuaichen Chang, Chandan K. Reddy, Jiarong Jiang. *EvoBelief: Falsifiable World Models for Self-Improving LLM Agents*. NeurIPS 2026 Workshop: Towards Test-Time Continual Learning Agents. (본 저장소에 PDF 포함; [`evobelief/`](evobelief/)는 논문 Sections 2.2–2.5 및 Appendices C–E 기반 독립 재구현)
- **WM-PPO**: Chenghao Gao, Zhi Zhang, Dian Jin, Yihe Pan, Doudou Zhou. *Learning to Act with World Models by Valuing What Comes Next*. arXiv:2611.12200 (2026). ([GitHub](https://github.com/nuskonghou/wm-ppo) · [HuggingFace Checkpoints](https://huggingface.co/nuskonghou/wm-ppo))
