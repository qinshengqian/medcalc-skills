"""SAGE reward function — pairs phase-0 / phase-1 trajectories and adds the
skill-creation / skill-usage bonus on top of the per-phase judge score.

Plumbing relies on:
  - ms-swift's `_compute_rewards_per_func` flattens each row of the local
    inputs batch into reward kwargs (grpo_trainer.py:347:
    `RowPreprocessor.rows_to_batched(reward_inputs)`). So `kwargs['rollout_infos']`
    is a `List[Dict]` aligned 1:1 with `completions`, regardless of vllm_mode.
  - We populated rollout_infos with {pair_id, phase, scenario_name, subtask_id,
    skill_count_used, judge_payload, ...} in the scheduler.

Earlier versions read `kwargs['trajectory_inputs']`. That field is only set in
`enable_server_multi_turn` mode and is `Dict[request_id, List[record]]` —
gathered across ranks for cross-rank metrics, not aligned with the local
completions. Iterating it as a list yielded the dict keys (str request_ids)
and tripped `'str' object has no attribute 'get'`.
"""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from typing import Any, Dict, List, Tuple

import medcalc_sage_config
import medcalc_sage_judge
import medcalc_sage_logging
from swift.rewards import AsyncORM

logger = logging.getLogger(__name__)


class MedcalcSageReward(AsyncORM):
    """Async reward function. Returns one float per completion."""

    def __init__(self, args=None, **kwargs):
        super().__init__(args, **kwargs)
        self.cfg = medcalc_sage_config.get_config()
        self.judge = medcalc_sage_judge.get_judge()
        self.logger = medcalc_sage_logging.get_logger()

    async def __call__(self, completions, **kwargs) -> List[float]:
        n = len(completions)
        rewards: List[float] = [0.0] * n

        # `rollout_infos` is a List[Dict] aligned with `completions` — produced by
        # ms-swift's RowPreprocessor.rows_to_batched on the local inputs batch.
        # Each element is the rollout_infos dict the scheduler attached to the
        # corresponding RolloutOutput.
        rollout_infos = kwargs.get('rollout_infos')
        if not rollout_infos:
            # No multi-turn rollout context (e.g. eval without scheduler) —
            # nothing to score against; return zeros.
            return rewards

        # Group by pair_id so we can apply the SAGE bonus when both phases ran.
        by_pair: Dict[str, Dict[int, Tuple[int, Dict, Dict]]] = defaultdict(dict)
        loose_indices: List[int] = []
        for i, info in enumerate(rollout_infos):
            info = info or {}
            pair_id = info.get('pair_id')
            phase = info.get('phase')
            if pair_id is None or phase is None:
                loose_indices.append(i)
                continue
            by_pair[pair_id][phase] = (i, info, info)

        # Judge each phase concurrently, with per-pair grouping for bonus eval.
        async def judge_one(payload: Dict) -> medcalc_sage_judge.JudgeResult:
            return await self.judge.judge_phase(payload)

        coros: List = []
        coro_keys: List[Tuple[str, int]] = []
        for pid, phases in by_pair.items():
            for ph, (idx, info, t) in phases.items():
                payload = (info.get('judge_payload') or {})
                coros.append(judge_one(payload))
                coro_keys.append((pid, ph))

        results = await asyncio.gather(*coros, return_exceptions=True)
        scores: Dict[Tuple[str, int], medcalc_sage_judge.JudgeResult] = {}
        # failed_indices: completion indices whose judge raised after all
        # outer retries. We mask these (replace with batch-valid mean) at the
        # end so they contribute ~0 advantage instead of a silent 0 score.
        failed_indices: set = set()
        for key, res in zip(coro_keys, results):
            if isinstance(res, Exception):
                pid, ph = key
                t = by_pair.get(pid, {}).get(ph)
                if t is not None:
                    failed_indices.add(t[0])
                logger.warning(
                    f'judge failure pair={pid} phase={ph} '
                    f'(masking idx={t[0] if t else "?"}): '
                    f'{type(res).__name__}: {res}')
                continue
            scores[key] = res

        # Compose final rewards.
        for pid, phases in by_pair.items():
            j0 = scores.get((pid, 0))
            j1 = scores.get((pid, 1))

            t0 = phases.get(0)
            t1 = phases.get(1)

            # Per-phase task reward (judge sub-scores collapsed to one scalar in [0, 1]).
            if t0 is not None:
                idx0, info0, _ = t0
                base0 = j0.task_reward if j0 else 0.0
                rewards[idx0] = base0
            if t1 is not None:
                idx1, info1, _ = t1
                base1 = j1.task_reward if j1 else 0.0
                rewards[idx1] = base1

            # SAGE bonus only when BOTH phases ran for this pair.
            if t0 is not None and t1 is not None and j0 is not None and j1 is not None:
                idx0, info0, _ = t0
                idx1, info1, _ = t1
                used = (info1.get('skill_count_used') or 0) > 0
                # Soft quality multiplier: 0 at/below threshold, linear to 1
                # at task_reward=1. Replaces the previous binary cliff
                # `score >= threshold` which created a +bonus jump (formerly
                # +1.0) on tiny judge-score perturbations near 0.5 — that was
                # the dominant variance source in the reward signal.
                # `denom` guards against threshold == 1.0 misconfiguration.
                denom = max(1e-6, 1.0 - self.cfg.threshold)
                q0 = max(0.0, (j0.task_reward - self.cfg.threshold) / denom)
                q1 = max(0.0, (j1.task_reward - self.cfg.threshold) / denom)
                # phase1: bonus scales with phase1's own quality.
                # phase0: bonus requires BOTH phases to clear the threshold —
                # coupled via min so a single weak phase doesn't earn full
                # credit. Same intent as the old `succ0 and succ1`, smooth.
                bonus1 = self.cfg.bonus * q1 * float(used)
                bonus0 = self.cfg.bonus * min(q0, q1) * float(used)
                rewards[idx0] += bonus0
                rewards[idx1] += bonus1

                self.logger.write(pid, {
                    'kind': 'reward',
                    'phase0': {
                        'task_reward': j0.task_reward,
                        'sub': j0.sub.__dict__,
                        'quality': q0,
                        'bonus': bonus0,
                        'final_reward': rewards[idx0],
                    },
                    'phase1': {
                        'task_reward': j1.task_reward,
                        'sub': j1.sub.__dict__,
                        'quality': q1,
                        'bonus': bonus1,
                        'final_reward': rewards[idx1],
                        'skill_count_used': info1.get('skill_count_used'),
                    },
                })
            else:
                # Half-pair: log so we notice if it happens often.
                missing = []
                if t0 is None: missing.append('phase0')
                if t1 is None: missing.append('phase1')
                self.logger.write(pid, {'kind': 'reward_half_pair', 'missing': missing})

        # Mask judge-failed samples by replacing their reward with the mean of
        # valid (non-failed, non-loose) rewards in this batch. With GRPO's
        # group-mean-centred advantage, a sample sitting at the batch mean
        # gets advantage ~0 → no gradient contribution. This is preferable to
        # the previous behaviour of leaving them at 0.0, which incorrectly
        # treated upstream LLM outages as "answer was wrong".
        if failed_indices:
            valid_idx = [i for i in range(n)
                         if i not in failed_indices and i not in loose_indices]
            if valid_idx:
                fill = sum(rewards[i] for i in valid_idx) / len(valid_idx)
            else:
                # Whole batch failed — nothing meaningful to fill with.
                fill = 0.0
            for i in failed_indices:
                rewards[i] = fill
            # Use a synthetic pair_id so this lands in a stable log file we
            # can grep across runs; never collides with a real pair_id (which
            # is a UUID).
            self.logger.write('_batch_meta', {
                'kind': 'judge_mask',
                'n_total': n,
                'n_failed': len(failed_indices),
                'n_valid_for_fill': len(valid_idx),
                'fill_value': fill,
            })

        return rewards
