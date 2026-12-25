# medcalc_sage — SAGE for Medical Calculator scenarios on ms-swift

External plugin that ports SAGE (Skill Augmented GRPO) onto ms-swift for the
medcalc dataset. Implemented entirely as `--external_plugins`; **no edits to
ms-swift core**.

## Layout

```
plugins/medcalc_sage/
├── plugin.py                       # entry point: registers scheduler + reward
├── medcalc_sage_config.py          # env-driven config (see configs/medcalc_sage.yaml for defaults)
├── medcalc_sage_logging.py         # per-pair JSONL logger
├── medcalc_sage_prompts.py         # phase-0 / phase-1 prompts + tool catalog
├── medcalc_sage_skills.py          # PairLibrary, PairState, AST skill extraction, count_skill_uses
├── medcalc_sage_python_pool.py     # persistent Python REPL pool (one per pair)
├── medcalc_sage_tools.py           # ToolBroker - dispatches in-proc + MCP tools
├── medcalc_sage_judge.py           # async LLM-as-judge wrapper (4 prompts from medmcp/evaluation.py)
├── medcalc_sage_reward.py          # AsyncORM reward: pair phases by pair_id, add SAGE bonus
├── medcalc_sage_scheduler.py       # MultiTurnScheduler: 2-phase rollout, returns 2 RolloutOutputs
├── medcalc_sage_dataset.py         # placeholder (no registration required)
├── configs/
│   ├── medcalc_sage.yaml           # checklist of every env knob + defaults
│   └── servers_config.json         # MCP launch config for postgres/google/python
└── README.md (this file)

scripts/medcalc_sage/
├── prepare_dataset.py              # scan scenarios_distilled/, write {train,dev}.jsonl
├── populate_postgres.py            # bulk-load sql_insert from every subtask
├── smoke_one_pair.py               # in-process scheduler+reward smoke (no vLLM, no MCP)
└── launch_train.sh                 # `swift rlhf` GRPO trainer (colocate vLLM, single process)
```

## Quickstart

1. Build the dataset:

   ```bash
   python scripts/medcalc_sage/prepare_dataset.py
   ```

2. Populate Postgres (one-time):

   ```bash
   MEDCALC_SAGE_PG_WRITE_DSN=postgresql://writer:pw@host/db \
       python scripts/medcalc_sage/populate_postgres.py
   ```

3. Smoke-test the plugin (no GPUs, no MCP, stubs the judge):

   ```bash
   PYTHONPATH=$(pwd) python scripts/medcalc_sage/smoke_one_pair.py
   ```

4. Launch training (single process, vLLM colocated with the trainer):

   ```bash
   bash scripts/medcalc_sage/launch_train.sh     # GPUs 0-7
   ```

   The scheduler runs inside the same process as the trainer; rollout and
   backward share the same GPUs. vLLM weights get offloaded between
   train/infer phases via `--sleep_level 1`.

## How SAGE pairing works here

For each scenario row in the dataset, the scheduler:

1. Samples 2 subtasks from the same calculator (`scenario_name`).
2. Runs phase-0: empty skill library, model writes Python utility functions
   inside `run_python` calls. AST extracts top-level `def`s into the pair's
   `PairLibrary`.
3. Pre-loads those `def`s into the per-pair Python REPL.
4. Runs phase-1 on the second subtask. The model's prompt now includes the
   library source. We count how many times each library symbol is referenced
   in the model's `run_python` code — call this `skill_count_used`.
5. Returns 2 `RolloutOutput`s sharing the same `pair_id` via `rollout_infos`.

The reward function groups completions by `pair_id`, judges each phase
independently with the 4-prompt LLM judge from `medmcp/evaluation.py`, and
adds the SAGE bonus:

- `reward[phase 0] = j0.task_reward + bonus * (used and j0.success and j1.success)`
- `reward[phase 1] = j1.task_reward + bonus * (used and j1.success)`

`used = skill_count_used > 0` and `success = task_reward >= threshold`.

## Env vars

See `configs/medcalc_sage.yaml` — every knob is also documented inline at
its declaration in `medcalc_sage_config.py`.

## Dependencies on medmcp

We import (don't copy) from `medmcp/codes/`:

- `step02_mcp_server_agent/mymcp/manager.py` → `MCPManager`
- `step04_evaluation+experiment/evaluation.py` → `Prompts` (4 judge prompts)
- `step04_evaluation+experiment/agent/llm.py` → `MyOpenAILLM`

`plugin.py` adds these dirs to `sys.path` at import time. `evaluation.py`
runs `argparse` at module load — we monkey-patch `sys.argv` around the
import in `medcalc_sage_judge.py` so it doesn't eat `swift`'s CLI flags.
