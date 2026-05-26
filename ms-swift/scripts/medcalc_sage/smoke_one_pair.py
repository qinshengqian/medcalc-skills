#!/usr/bin/env python3
"""Single-pair end-to-end smoke for the medcalc_sage plugin.

This does NOT spin up vLLM or any MCP server. It stubs `infer_engine.infer_async`
with a scripted ReAct trajectory so we can exercise:
  - plugin loading + module registration
  - scheduler two-phase orchestration
  - tool dispatch through ToolBroker (only `submit_final_answer` and
    `run_python` are touched; SQL/google calls are not produced by the script)
  - skill extraction from phase-0 python code
  - skill preload + count_skill_uses on phase-1
  - RolloutOutput packing (token / mask / logprob shapes)
  - MedcalcSageReward grouping by pair_id (judge is monkey-patched to a stub
    so we don't hit the deepseek endpoint)

Run:
    cd <repo>/main/src/ms-swift
    PYTHONPATH=$(pwd):$PYTHONPATH python scripts/medcalc_sage/smoke_one_pair.py [--scenarios DIR]

Exits 0 on success; non-zero with an explanation on failure.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, List

DEFAULT_SCENARIOS = '${DATA_ROOT}/scenarios_distilled'


# --- minimal scripted assistant turns ----------------------------------------

PHASE0_TURNS = [
    # turn 1: write a python skill, no terminal yet
    json.dumps({
        'thought': 'Define a reusable scoring function.',
        'action': {
            'server': 'python_executor',
            'tool': 'run_python',
            'arguments': {
                'code': (
                    'def smoke_score(age, sex):\n'
                    '    """Toy skill for smoke test."""\n'
                    '    return age + (1 if sex == "M" else 0)\n'
                    'print(smoke_score(56, "M"))\n'
                )
            }
        }
    }),
    # turn 2: submit final
    json.dumps({
        'thought': 'Submit a placeholder final answer.',
        'action': {
            'server': 'agent',
            'tool': 'submit_final_answer',
            'arguments': {
                'calculator_name': 'PHASE0_SMOKE',
                'calculator_inputs': [{'field': 'Age', 'value': '56'}],
                'calculator_final_answer': '57',
                'rationale': 'demo',
            }
        }
    }),
]

PHASE1_TURNS = [
    # turn 1: invoke skill written in phase 0
    json.dumps({
        'thought': 'Re-use the skill from the library.',
        'action': {
            'server': 'python_executor',
            'tool': 'run_python',
            'arguments': {
                'code': 'print(smoke_score(70, "F"))\n'
            }
        }
    }),
    # turn 2: submit final
    json.dumps({
        'thought': 'Done.',
        'action': {
            'server': 'agent',
            'tool': 'submit_final_answer',
            'arguments': {
                'calculator_name': 'PHASE1_SMOKE',
                'calculator_inputs': [{'field': 'Age', 'value': '70'}],
                'calculator_final_answer': '70',
                'rationale': 'used skill',
            }
        }
    }),
]


# --- stub vllm-like response objects -----------------------------------------

class _StubChoice:
    def __init__(self, text: str):
        self.message = type('M', (), {'content': text})()
        self.token_ids = list(range(len(text) // 4 + 1)) or [0]
        self.logprobs = None


class _StubResponse:
    def __init__(self, text: str):
        self.choices = [_StubChoice(text)]


class _StubEngine:
    def __init__(self, scripts):
        # scripts is a dict mapping system-prompt-prefix -> list[str] of turn outputs.
        self._scripts = scripts
        self._cursor = {k: 0 for k in scripts}

    async def infer_async(self, req, cfg, **kw):
        sys_msg = next((m['content'] for m in req.messages if m['role'] == 'system'), '')
        # phase 0 system prompt mentions "create" and library is empty;
        # phase 1 system prompt mentions retrieved skill source.
        for key in self._scripts:
            if key in sys_msg:
                turns = self._scripts[key]
                idx = self._cursor[key]
                text = turns[min(idx, len(turns) - 1)]
                self._cursor[key] = idx + 1
                return _StubResponse(text)
        return _StubResponse(PHASE0_TURNS[-1])


class _StubTokenizer:
    def encode(self, text, add_special_tokens=False):
        return list(range(len(text) // 8 + 1)) or [0]


# --- main --------------------------------------------------------------------

async def amain(scenarios_root: Path) -> int:
    # Wire plugin paths the same way ms-swift does via --external_plugins.
    plugin_dir = Path(__file__).resolve().parents[2] / 'plugins' / 'medcalc_sage'
    if not plugin_dir.is_dir():
        print(f'ERROR: plugin dir missing: {plugin_dir}', file=sys.stderr)
        return 2
    sys.path.insert(0, str(plugin_dir))

    medmcp_root = os.environ.get(
        'MEDCALC_SAGE_MEDMCP_ROOT',
        '${PROJ_ROOT}/medmcp/codes')
    for sub in ('step02_mcp_server_agent', 'step04_evaluation+experiment'):
        p = os.path.join(medmcp_root, sub)
        if os.path.isdir(p):
            sys.path.insert(0, p)

    # Pick a scenario folder with at least 2 subtasks.
    scenarios = []
    for d in sorted(scenarios_root.iterdir()):
        if d.is_dir() and len(list(d.glob('*.json'))) >= 2:
            scenarios.append(d)
            if len(scenarios) >= 1:
                break
    if not scenarios:
        print(f'ERROR: no scenario with >= 2 subtasks in {scenarios_root}', file=sys.stderr)
        return 2
    scenario = scenarios[0]
    subtask_files = sorted(str(p) for p in scenario.glob('*.json'))[:2]
    print(f'using scenario: {scenario.name}')
    print(f'subtasks: {[Path(p).name for p in subtask_files]}')

    # Build the scheduler + stub its infer engine + tokenizer.
    import medcalc_sage_scheduler
    import medcalc_sage_reward
    import medcalc_sage_judge

    sched = medcalc_sage_scheduler.MedcalcSageScheduler.__new__(
        medcalc_sage_scheduler.MedcalcSageScheduler)
    # Manually wire the attributes the scheduler uses (skip MultiTurnScheduler ctor
    # which expects an infer engine).
    import medcalc_sage_config
    import medcalc_sage_logging
    import medcalc_sage_tools
    sched.cfg = medcalc_sage_config.get_config()
    sched.broker = medcalc_sage_tools.get_broker()
    sched.logger = medcalc_sage_logging.get_logger()
    sched.max_turns_per_phase = 4
    sched.tokenizer = _StubTokenizer()
    sched.infer_engine = _StubEngine({
        'PHASE 0': PHASE0_TURNS,
        'PHASE 1': PHASE1_TURNS,
    })

    # Build the infer_request stub.
    class _Req:
        uuid = 'smoke-uuid'
        messages = [{'role': 'user', 'content': '<placeholder>'}]
        data_dict = {'scenario_name': scenario.name, 'subtask_files': subtask_files}

    t0 = time.time()
    outs = await sched.run(_Req(), request_config=None)
    print(f'scheduler returned {len(outs)} outputs in {time.time()-t0:.2f}s')

    assert len(outs) == 2, f'expected 2 outputs, got {len(outs)}'
    pids = {o.rollout_infos['pair_id'] for o in outs}
    assert len(pids) == 1, f'pair_ids should match: {pids}'
    phases = sorted(o.rollout_infos['phase'] for o in outs)
    assert phases == [0, 1], f'phases must be [0,1], got {phases}'
    n_used = outs[1].rollout_infos['skill_count_used']
    print(f'  pair_id={list(pids)[0]}  phases={phases}  skill_count_used={n_used}')
    assert n_used >= 1, f'expected >= 1 skill use in phase 1, got {n_used}'

    # Stub the judge so we don't hit the deepseek endpoint.
    class _StubJudgeResult:
        sub = type('S', (), {'__dict__': {'process_success': 1.0,
                                          'calc_selection_acc': 1.0,
                                          'calc_value_acc': 1.0,
                                          'sql_extraction_acc': 1.0,
                                          'tool_counts': {}}})()
        task_reward = 1.0

    async def _stub_judge_phase(record):
        return _StubJudgeResult()

    reward = medcalc_sage_reward.MedcalcSageReward()
    reward.judge.judge_phase = _stub_judge_phase  # type: ignore[assignment]

    completions = ['x', 'x']
    traj_inputs = [{'rollout_infos': o.rollout_infos} for o in outs]
    rewards = await reward(completions, trajectory_inputs=traj_inputs)
    print(f'rewards: {rewards}')
    assert len(rewards) == 2
    # task_reward (1.0) + bonus (1.0) = 2.0 for phase 0; phase 1 also 2.0 since used+succ.
    for r in rewards:
        assert 0 <= r <= 2.5, f'reward out of expected range: {r}'

    # Ensure log file appeared.
    log_dir = Path(sched.cfg.log_dir)
    print(f'log dir: {log_dir}')
    if log_dir.is_dir():
        files = list(log_dir.glob('*.jsonl'))
        print(f'  log files: {len(files)}')
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--scenarios', default=DEFAULT_SCENARIOS)
    args = ap.parse_args()
    return asyncio.run(amain(Path(args.scenarios)))


if __name__ == '__main__':
    raise SystemExit(main())
