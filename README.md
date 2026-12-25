# SCALE: From Skill Creation to a Scalable Skill Ecosystem for Code-Based Clinical Quantification

> **Accepted to AAAI 2027 (Main Technical Track).**
> Official release of code, the MedMCP-Calc+ benchmark, and the transferable medical-calculator skill library.

## Overview

**SCALE** (**S**kill-**C**entric **A**daptive **L**earning and **E**volution) is a reinforcement learning framework that trains clinical-quantification agents to create, retrieve, and evolve reusable skills over a PostgreSQL EHR. Each skill bundles clinical decision logic (`SKILL.md`) with an executable script (`scripts/main.py`) that fuses SQL extraction and Python computation into a single `bash` invocation. Using paired cross-patient sequential rollouts under GRPO, SCALE ties phase-0 skill creation credit to phase-1 reuse, yielding skills that also transfer across off-the-shelf LLMs.

### Headline Results (MedMCP-Calc+, 838 Subtasks)

| Model | Method | Skill Lib. | CS | EA | QP |
|---|---|---|---|---|---|
| Claude Opus 4.7 | ReAct | ✗ | 79.42 | 64.13 | 39.06 |
| Qwen3.5-27B | ReAct | ✗ | 53.91 | 53.58 | 24.89 |
| Qwen3.5-27B | SFT | ✓ | 68.96 | 57.26 | 28.16 |
| **Qwen3.5-27B (Ours)** | **SFT + SCALE RL** | ✓ | **73.42** | **58.11** | **29.01** |

## Repository Structure

```text
.
├── skills/                         # Released medical-calculator skill library (SKILL.md + scripts/main.py)
├── data/
│   └── bench_scenarios.jsonl.gz    # MedMCP-Calc+ benchmark (838 EHR-grounded subtasks)
├── medcalc/
│   ├── run_benchmark.py            # Agent evaluation runner
│   ├── eval_benchmark.py           # CS / EA / QP scoring
│   └── mcp_server_agent/           # ReAct agent loop and 6 MCP servers
└── ms-swift/
    ├── plugins/medcalc_sage/       # SCALE RL plugin (paired env, reward, judge, per-pair isolation)
    └── scripts/medcalc_sage/       # Data preparation, SFT, and GRPO training scripts
```

## Quick Start

1. **Benchmark data**: `data/bench_scenarios.jsonl.gz` contains all 838 MedMCP-Calc+ subtasks (gzipped JSONL). The backing PostgreSQL EHR is built from [MIMIC-IV](https://physionet.org/content/mimiciv/) (credentialed access required; see `ms-swift/scripts/medcalc_sage/populate_postgres.py`).
2. **Run evaluation**:
   ```bash
   python medcalc/run_benchmark.py \
       --model <MODEL_NAME_OR_PATH> \
       --base-url <OPENAI_COMPATIBLE_BASE_URL> \
       --api-key <API_KEY> \
       --skills-path ./skills

   python medcalc/eval_benchmark.py --results-dir <RESULTS_DIR>
   ```
3. **Training pipeline** (see `ms-swift/scripts/medcalc_sage/`):
   - Dataset preparation: `prepare_dataset.py`
   - SFT & GRPO rollout/training: `launch_train_qwen35_{9b,27b}_server.sh`, `launch_rollout_server_qwen35_{9b,27b}.sh`, and `ray_launcher_27b_4worker.py`.

## License

Project-specific code, benchmark metadata, and skills are released under the **Apache License 2.0**. Upstream `ms-swift/` code retains its original Apache-2.0 license (see `ms-swift/LICENSE`). MIMIC-IV data is governed by the PhysioNet Credentialed Health Data License and is not redistributed.

## Citation

```bibtex
@inproceedings{qin2027scale,
  title={SCALE: From Skill Creation to a Scalable Skill Ecosystem for Code-Based Clinical Quantification},
  author={Qin, Shengqian and Mu, Linjie and Zhu, Yakun and Zhang, Shaoting and Zhang, Xiaofan},
  booktitle={Proceedings of the AAAI Conference on Artificial Intelligence},
  year={2027}
}
```
