# SCALE: From Skill Creation to a Scalable Skill Ecosystem for Code-Based Clinical Quantification

> **Anonymous code release for double-blind review.** Authors, affiliations, and
> internal infrastructure paths have been removed. The repository is intended
> for inspection of methods and reproducibility; absolute paths in scripts have
> been replaced by placeholders / environment variables and must be set by the
> reader before execution.

---

## Overview

**SCALE** (**S**kill-**C**entric **A**daptive **L**earning and **E**volution)
is, to our knowledge, the first **skill self-evolution RL framework** for
clinical-quantification agents. It is instantiated on multi-step
medical-calculator workflows over a PostgreSQL EHR.

![teaser figure](figures/teaser.png)

> **Figure 1 — Consolidating repeated agentic pipelines into a reusable skill ecosystem.**
> *(a)* Without skills, the agent re-derives the same procedure for every
> patient, succeeding on Patient A but looping on Patient B with no skill left
> behind. *(b)* With SCALE, the agent distils what worked on Patient A into a
> reusable skill (`SKILL.md` + `scripts/main.py`); on Patient B it retrieves
> and invokes the skill via `bash`, and self-evolves the skill on the fly when
> execution fails. *(c)* The resulting library is shareable across
> off-the-shelf LLMs, forming a scalable skill ecosystem.
> See [`figures/teaser.pdf`](figures/teaser.pdf) for the vector original.

The agent maintains a persistent **skill library** $\mathcal{M}$ (each skill is
a directory containing `SKILL.md` + `scripts/main.py`) and improves the library
through a **paired sequential rollout**:

- **Phase 0** — Patient A, $\mathcal{M}^0 = \emptyset$: the agent solves from
  scratch and persists a new skill.
- **Phase 1** — Patient B, same calculator: the agent retrieves the
  freshly-authored skill via `skill_search` and invokes it via `bash`.

GRPO advantages are computed over groups of such pairs; an Author / Reuser bonus
ties phase-0 credit to phase-1 reuse, forcing transferable skills rather than
task-specific overfitting.

![method figure](figures/method.png)

> **Figure 2 — Overview of SCALE.**
> *(a) Data construction.* From MIMIC-IV we extract multi-calculator workflows,
> split each by stage into per-calculator subtasks, then regroup subtasks by
> next-step calculator into scenarios. Trajectories are distilled from three
> teachers (Claude / GPT / Gemini) with rejection sampling, yielding 8,904 SFT
> trajectories and 3,922 cross-patient $(q^0, q^1)$ pairs for GRPO.
> *(b) Agentic Skill Library Workspace.* Six MCP servers (`run_sql`, `search`,
> `run_python`, `file_manager`, `skill_search`, `bash`) connect to PostgreSQL,
> the internet, a Python sandbox, and a file system; a persistent skill library
> $\mathcal{M}$ stores each skill as a directory (`SKILL.md` +
> `scripts/main.py`), supporting Search / Use / Generate / Update.
> *(c) Sequential rollout with skill-integrated reward.* For each calculator,
> the agent encounters $q^0=$ Patient A and $q^1=$ Patient B in sequence:
> phase 0 starts with $\mathcal{M}^0=\emptyset$ and persists a new skill, while
> phase 1 retrieves and invokes it via a single `bash` call. The reward sums
> four task sub-rewards and two skill bonuses, both gated by phase-1 reuse — the
> Author bonus $\beta\cdot\min(q^0, q^1)\cdot\mathbb{1}[\text{reuse}]$ forces
> transferable skills, the Reuser bonus $\beta\cdot q^1\cdot\mathbb{1}[\text{reuse}]$
> rewards phase 1 for invoking the library.
> See [`figures/method.pdf`](figures/method.pdf) for the vector original.

### Headline results (MedMCP-Calc+, 838 EHR-grounded subtasks)

| Model | Method | Skill Lib. | CS | EA | QP |
|---|---|---|---|---|---|
| Claude Opus 4.7 (proprietary) | ReAct | ✗ | 79.42 | 64.13 | 39.06 |
| Qwen3.5-27B (base) | ReAct | ✗ | 53.91 | 53.58 | 24.89 |
| Qwen3.5-27B | SFT | ✓ | 68.96 | 57.26 | 28.16 |
| **Qwen3.5-27B (Ours)** | **SFT + SCALE RL** | ✓ | **73.42** | **58.11** | **29.01** |

See the paper for the full table, ablations, cross-model skill transfer, and
multi-subtask skill-accumulation analysis.

---

## Model weights

We release the trained SCALE checkpoints on Hugging Face:

| Model | Stage | Link |
|---|---|---|
| SCALE-Qwen3.5-9B | SFT + SCALE RL | <https://huggingface.co> *(placeholder)* |
| SCALE-Qwen3.5-27B | SFT + SCALE RL | <https://huggingface.co> *(placeholder)* |

> ⚠️ **Note.** During double-blind review the links above point to the Hugging
> Face homepage and serve as placeholders only. The actual repositories (and
> their permanent IDs) will be made public upon paper acceptance to preserve
> author anonymity.

---

## Repository layout

```
.
├── README.md                       ← this file
├── .gitignore
├── data/
│   └── bench_scenarios.jsonl.gz    ← MedMCP-Calc+ benchmark (838 scenarios, gzipped JSONL)
├── medcalc/
│   ├── run_benchmark.py            ← driver: runs the agent over the benchmark
│   ├── eval_benchmark.py           ← scoring (CS / EA / QP) against ground truth
│   └── mcp_server_agent/
│       ├── agent/                  ← ReAct & ReAct-with-Reflection agent loops
│       ├── mymcp/servers/          ← 6 MCP servers used by the agent
│       │     ├── postgres_executor/ (run_sql)
│       │     ├── google_search/    (search)
│       │     ├── python_executor/  (run_python)
│       │     ├── file_manager/     (file_manager)
│       │     ├── skill_search/     (skill_search)
│       │     └── bash/             (bash)
│       └── run.py                  ← MCP server orchestrator
├── skills/                         ← Skill library released with the paper
│   └── <Calculator Name>/
│       ├── SKILL.md                ← YAML-headed clinical metadata + procedure
│       └── scripts/main.py         ← executable SQL + computation
└── ms-swift/                       ← Training fork (extends ms-swift)
    ├── plugins/medcalc_sage/       ← SCALE-specific plugin (env, reward, judge)
    │   ├── medcalc_sage_config.py
    │   ├── plugin.py
    │   └── configs/medcalc_sage.yaml
    └── scripts/medcalc_sage/       ← Distillation / SFT / GRPO launch scripts
        ├── prepare_dataset.py
        ├── populate_postgres.py
        ├── launch_rollout_server_qwen35_{08b,9b,27b}.sh
        ├── launch_train_qwen35_{08b,9b,27b}_server.sh
        └── ray_launcher_27b_4worker.py
```

`ms-swift/` is a working fork of the public
[ms-swift](https://github.com/modelscope/ms-swift) trainer. Only files under
`ms-swift/plugins/medcalc_sage/` and `ms-swift/scripts/medcalc_sage/` are
project-specific; the rest is upstream code retained for reproducibility and
shipped under its original Apache-2.0 license.

---

## Skill format

Each skill is a directory:

```
<calculator_name>/
├── SKILL.md          # YAML header (use case, inputs, procedure) + prose
└── scripts/main.py   # executable: fuses SQL extraction + numerical computation
```

The agent retrieves skills by intent (2-gram Jaccard over skill names + embedding
over `SKILL.md` metadata), then invokes a matching skill with a **single bash
call**, collapsing a multi-step SQL → Python → answer pipeline into one
invocation. See Appendix B of the paper for a worked example.

The released library contains skills for all 481 calculator scenarios in
MedMCP-Calc+, distilled from three teacher models (Claude / GPT / Gemini) with
rejection sampling (3-model agreement on the final answer).

---

## Benchmark data

`data/bench_scenarios.jsonl.gz` packs all 838 MedMCP-Calc+ subtasks into a
single gzipped JSON-Lines file. Each line is one scenario record with the
following key fields (preserved from the original per-file layout):

| Field | Meaning |
|---|---|
| `task_id`, `subtask_id` | Identifiers within the workflow |
| `task_description` | Full multi-step workflow narrative |
| `required_calculators` | Ground-truth calculator chain |
| `fuzzy_description` | Fuzzy clinician query (agent input) |
| `patient_data` | De-identified synthetic patient record |
| `calculator_inputs` / `calculator_final_answer` | Ground truth for scoring |
| `_scenario_dir`, `_filename` | Source folder / filename of the original JSON |

Read it with:

```python
import gzip, json
with gzip.open("data/bench_scenarios.jsonl.gz", "rt", encoding="utf-8") as f:
    scenarios = [json.loads(line) for line in f]
```

The full PostgreSQL EHR backing the benchmark is built from
**MIMIC-IV** (credentialed access through PhysioNet) and is not redistributed.
`ms-swift/scripts/medcalc_sage/populate_postgres.py` shows the loading
procedure.

---

## Setup

### Environment variables

All hard-coded absolute paths have been replaced by placeholders. Set the
following before running any script:

| Variable | Meaning |
|---|---|
| `PROJ_ROOT` | Absolute path to this repository's root |
| `DATA_ROOT` | Directory holding the EHR / scenario data (MIMIC-IV-derived) |
| `<MODEL_CHECKPOINT_PATH>` | Trained SCALE checkpoint (post-RL) |
| `<SFT_MODEL_9B_PATH>` / `<SFT_MODEL_27B_PATH>` | SFT-stage checkpoints |
| `<BASE_MODEL_08B_PATH>` | Smoke-test base model (Qwen3.5-0.8B) |

The placeholders `<...>` appear as literal strings in scripts; replace them
in-place or wire them to environment lookups as suits your infrastructure.

### Python dependencies

The agent depends on the standard Python scientific stack plus `psycopg2`,
`fastmcp`, `openai` (for OpenAI-compatible model serving), and `vllm` for local
inference. Training depends on the pinned `ms-swift` fork in this repository.

### Quick sanity check

```bash
# 1. Spin up the PostgreSQL EHR (see scripts/medcalc_sage/populate_postgres.py)

# 2. Serve a model locally (example: 27B SCALE checkpoint via vLLM)
CUDA_VISIBLE_DEVICES=0,1,2,3,4,5,6,7 vllm serve <MODEL_CHECKPOINT_PATH> \
    --port 1054 --dtype auto --tensor-parallel-size 8 \
    --gpu-memory-utilization 0.9 --max-model-len 65336 \
    --api-key token-abc123 --trust-remote-code

# 3. Run the benchmark
python medcalc/run_benchmark.py \
    --model <MODEL_CHECKPOINT_PATH> \
    --base-url http://localhost:1054/v1 \
    --api-key token-abc123 \
    --skills-path ${PROJ_ROOT}/skills

# 4. Score outputs
python medcalc/eval_benchmark.py --results-dir <RESULTS_DIR>
```

---

## Training pipeline

The three-stage pipeline lives under `ms-swift/scripts/medcalc_sage/`:

1. **Expert distillation.** Three teachers (Claude / GPT / Gemini) generate
   trajectories within the skill-library agent framework; rejection sampling
   keeps only trajectories that complete within turn budget, emit a valid
   `answer` key, and agree across all three models.
   *Driver:* `prepare_dataset.py`.

2. **SFT** on the distilled trajectories teaches the base model the skill
   library agent format.
   *Drivers:* `launch_train_qwen35_{9b,27b}_server.sh`.

3. **SCALE RL** from the SFT checkpoint applies the paired GRPO objective with
   the skill-bootstrapping reward (process / SQL / selection / value + author
   bonus + reuser bonus).
   *Drivers:* `launch_rollout_server_qwen35_{9b,27b}.sh` (rollout) +
   `ray_launcher_27b_4worker.py` (training).

Plugin code (reward, judge, paired environment, per-pair skill-directory
isolation) is in `ms-swift/plugins/medcalc_sage/`.

---

## License

Project-specific files (`medcalc/`, `skills/`, `ms-swift/plugins/medcalc_sage/`,
`ms-swift/scripts/medcalc_sage/`, `data/`) are released under the **Apache
License 2.0** for review purposes.

Upstream `ms-swift/` code is © its original authors and retains its original
Apache-2.0 license; see `ms-swift/LICENSE` for details.

The benchmark draws from MIMIC-IV, which is governed by the PhysioNet
Credentialed Health Data License. We do not redistribute MIMIC-IV; only the
derived scenario metadata and synthetic patient records appear in
`data/bench_scenarios.jsonl.gz`.
