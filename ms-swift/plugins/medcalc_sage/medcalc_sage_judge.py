"""LLM-as-judge wrapper, aligned 1:1 with medmcp/.../evaluation.py Prompts.

Imports `Prompts` and `MyOpenAILLM` directly from medmcp so the prompts cannot
drift. Adds:
  - asyncio Semaphore for concurrency control
  - LRU cache keyed on a hash of the judge input (since GRPO rolls out
    `num_generations` × `num_iterations` requests that may judge the same
    rollout repeatedly within a step).
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import medcalc_sage_config

logger = logging.getLogger(__name__)


@dataclass
class JudgeSubScores:
    process_success: float = 0.0
    calc_selection_acc: float = 0.0
    calc_value_acc: float = 0.0
    sql_extraction_acc: float = 0.0
    tool_counts: Dict[str, int] = field(default_factory=dict)

    def task_reward(
        self,
        w_calc_value: float,
        w_calc_selection: float,
        w_sql: float,
        w_process: float,
    ) -> float:
        return (
            w_calc_value * self.calc_value_acc
            + w_calc_selection * self.calc_selection_acc
            + w_sql * self.sql_extraction_acc
            + w_process * self.process_success
        )


@dataclass
class JudgeResult:
    sub: JudgeSubScores
    task_reward: float
    raw: Dict[str, Any] = field(default_factory=dict)


class JudgeUnavailable(Exception):
    """The judge LLM exhausted retries and produced no usable response.

    Raised when an LLM sub-call returns ``None`` (unexpected upstream error) or
    ``''`` (LLM responded but JSON-parse retries exhausted). Reward function
    catches this and masks the corresponding sample by replacing its reward
    with the batch mean of valid samples — yielding ~0 advantage so the failed
    sample contributes no gradient instead of being silently scored 0.

    Distinct from "the LLM returned valid JSON but content was wrong / partial":
    those still produce a (possibly low) score, not a mask.
    """
    pass


class _LRU(OrderedDict):
    def __init__(self, maxsize: int):
        super().__init__()
        self.maxsize = maxsize

    def get(self, key, default=None):
        if key in self:
            self.move_to_end(key)
            return self[key]
        return default

    def put(self, key, value):
        if key in self:
            self.move_to_end(key)
        self[key] = value
        while len(self) > self.maxsize:
            self.popitem(last=False)


class JudgeClient:
    """Async judge using deepseek-v3 (or any OpenAI-compatible chat endpoint).

    Public method: `judge_phase(phase_record) -> JudgeResult`.

    `phase_record` must contain:
      - 'final_answer': str | None     (the model's `answer` string from
                                        the terminal `{thought, answer}` JSON)
      - 'patient_id': str
      - 'gt_calculators': List[{name, final_answer}]
      - 'gt_calculator_inputs': List[{field, value}]   (concatenated for SQL judge)
      - 'sql_steps': List[{action: {tool, arguments}, observation: str}]
      - 'tool_counts': Dict[str, int]
      - 'process_success': bool
    """

    def __init__(self):
        cfg = medcalc_sage_config.get_config()
        self.cfg = cfg
        self._sem = asyncio.Semaphore(cfg.judge_concurrency)
        self._cache = _LRU(cfg.judge_cache_size)
        self._llm = None
        self._llm_lock = asyncio.Lock()
        self._prompts = None

    async def _get_llm(self):
        if self._llm is not None:
            return self._llm
        async with self._llm_lock:
            if self._llm is None:
                from agent.llm import MyOpenAILLM
                # think_switch picks Qwen3.x chat template behavior:
                #   -1 force enable_thinking=false (default — keeps `content`
                #      non-null even on small max_tokens budgets)
                #    0 server default
                #    1 force enable_thinking=true (verbose; needs enough
                #      max_tokens for thinking + JSON or `content` is None)
                # Override via MEDCALC_SAGE_JUDGE_THINK_SWITCH.
                self._llm = MyOpenAILLM(
                    self.cfg.judge_model, self.cfg.judge_url,
                    self.cfg.judge_api_key,
                    think_switch=int(self.cfg.judge_think_switch))
        return self._llm

    def _get_prompts(self):
        if self._prompts is None:
            # evaluation.py runs `Args()` at module import time which calls
            # argparse.parse_args() and would consume swift's CLI. Suppress
            # by stashing sys.argv around the import.
            import sys as _sys
            saved_argv = _sys.argv
            _sys.argv = [saved_argv[0]] if saved_argv else ['']
            try:
                from evaluation import Prompts  # noqa
            finally:
                _sys.argv = saved_argv
            self._prompts = Prompts()
        return self._prompts

    async def close(self):
        if self._llm is not None:
            try:
                await self._llm.close()
            except Exception:
                pass
            self._llm = None

    @staticmethod
    def _record_hash(record: Dict[str, Any]) -> str:
        try:
            blob = json.dumps(record, sort_keys=True, ensure_ascii=False, default=str)
        except Exception:
            blob = repr(record)
        return hashlib.sha256(blob.encode('utf-8')).hexdigest()

    async def judge_phase(self, record: Dict[str, Any]) -> JudgeResult:
        key = self._record_hash(record)
        cached = self._cache.get(key)
        if cached is not None:
            return cached

        # Outer retry loop. _compute raises JudgeUnavailable when an LLM
        # sub-call exhausted its inner retries without producing a parsable
        # response. Other exceptions (e.g. transient network errors not caught
        # by the LLM client) also trigger a retry. Successes are cached;
        # failures are not (a future retry might succeed).
        last_exc: Optional[BaseException] = None
        for attempt in range(self.cfg.judge_retries):
            try:
                async with self._sem:
                    cached = self._cache.get(key)
                    if cached is not None:
                        return cached
                    sub = await self._compute(record)
                sql_weight = self.cfg.weight_sql if not record.get('skip_sql') else 0.0
                tr = sub.task_reward(
                    self.cfg.weight_calc_value,
                    self.cfg.weight_calc_selection,
                    sql_weight,
                    self.cfg.weight_process,
                )
                res = JudgeResult(sub=sub, task_reward=float(tr))
                self._cache.put(key, res)
                return res
            except JudgeUnavailable as e:
                last_exc = e
                logger.warning(
                    f'judge_phase attempt {attempt + 1}/{self.cfg.judge_retries} '
                    f'failed (JudgeUnavailable): {e}')
            except Exception as e:
                last_exc = e
                logger.warning(
                    f'judge_phase attempt {attempt + 1}/{self.cfg.judge_retries} '
                    f'failed ({type(e).__name__}): {e}')
            if attempt < self.cfg.judge_retries - 1:
                # Exponential backoff: 0.5s, 1.0s, 2.0s, ...
                await asyncio.sleep(0.5 * (2 ** attempt))

        # Re-raise as JudgeUnavailable so the reward function uniformly knows
        # to mask. Preserve the underlying cause for debugging.
        raise JudgeUnavailable(
            f'exhausted {self.cfg.judge_retries} attempts; last error: '
            f'{type(last_exc).__name__}: {last_exc}') from last_exc

    async def _compute(self, record: Dict[str, Any]) -> JudgeSubScores:
        sub = JudgeSubScores(
            process_success=1.0 if record.get('process_success') else 0.0,
            tool_counts=dict(record.get('tool_counts') or {}),
        )

        prompts = self._get_prompts()
        llm = await self._get_llm()

        # ---------- 1+2. Calculator selection / value accuracy ----------
        try:
            final_answer_text = self._render_final_answer_for_extraction(record.get('final_answer'))
            extracted_raw = await llm.generate_json(
                prompts.extract_calcs_from_final_answer.replace('INSERT_CASE_HERE', final_answer_text))
            extracted = self._safe_load(extracted_raw, default=[])

            gt_calc = [
                {'name': c.get('name', ''), 'final_answer': c.get('final_answer') or ''}
                for c in (record.get('gt_calculators') or [])
            ]
            doc_result = [
                {
                    'name': c.get('name', ''),
                    'full_name': c.get('full_name', ''),
                    'value': c.get('value', ''),
                    'unit': c.get('unit', ''),
                }
                for c in (extracted if isinstance(extracted, list) else [])
            ]
            cmp_raw = await llm.generate_json(
                prompts.compare_clacs_list
                .replace('INSERT_GT_HERE', json.dumps(gt_calc, ensure_ascii=False))
                .replace('INSERT_RESULT_HERE', json.dumps(doc_result, ensure_ascii=False)))
            cmp = self._safe_load(cmp_raw, default={})
            details = (cmp or {}).get('comparison_details', []) or []
            n_gt = len(gt_calc) or 1
            # Clamp: comparator LLM may emit multiple matched rows pointing to
            # the same GT calc (one per doctor entry) despite the prompt asking
            # for one-per-GT. Cap so per-phase task_reward stays in [0, 1] and
            # the SAGE bonus signal is not dwarfed by inflated calc-acc.
            correct_id = min(n_gt, sum(1 for r in details if r.get('name_matched')))
            correct_val = min(n_gt, sum(1 for r in details if r.get('result_matched')))
            sub.calc_selection_acc = correct_id / n_gt
            sub.calc_value_acc = correct_val / n_gt
        except JudgeUnavailable:
            # Hard LLM failure — propagate so judge_phase retries the whole
            # pipeline. Do NOT swallow as a partial-zero score.
            raise
        except Exception as e:
            logger.warning(f'judge: calc-comparison failed: {e}')

        # ---------- 3+4. SQL extraction accuracy (skip for phase 1, which reuses skill) ----------
        if not record.get('skip_sql'):
            try:
                sql_steps = record.get('sql_steps') or []
                cal_field_data = self._render_field_list(record.get('gt_calculator_inputs') or [])
                extracted_sql_blobs: List[str] = []
                for i, step in enumerate(sql_steps):
                    if 'sql' not in (step.get('action', {}).get('tool') or ''):
                        continue
                    ans_raw = await llm.generate_json(
                        prompts.extract_data_from_sql_action
                        .replace('INSERT_ID_HERE', str(record.get('patient_id') or ''))
                        .replace('INSERT_CONTENT_HERE', json.dumps(step, ensure_ascii=False, default=str))
                        .replace('INSERT_FIELD_HERE', cal_field_data))
                    ans = self._safe_load(ans_raw, default={})
                    qr = (ans or {}).get('query_result', {})
                    success = qr.get('success', {}) or {}
                    extracted_sql_blobs.append(json.dumps(success, ensure_ascii=False))

                sql_data = '\n'.join(extracted_sql_blobs)
                gt_data = '\n'.join(
                    f'{{"field": {json.dumps(c.get("field", ""), ensure_ascii=False)}, '
                    f'"value": {json.dumps(c.get("value", ""), ensure_ascii=False)}}}'
                    for c in (record.get('gt_calculator_inputs') or [])
                )
                cmp_raw = await llm.generate_json(
                    prompts.sql_data_compare
                    .replace('INSERT_GT_HERE', json.dumps(gt_data, ensure_ascii=False))
                    .replace('INSERT_RESULT_HERE', json.dumps(sql_data, ensure_ascii=False)))
                cmp = self._safe_load(cmp_raw, default={})
                summary = (cmp or {}).get('summary', {}) or {}
                gt_total = summary.get('gt_total') or len(record.get('gt_calculator_inputs') or [])
                correct = summary.get('correct', 0)
                if gt_total:
                    sub.sql_extraction_acc = correct / gt_total
            except JudgeUnavailable:
                # Hard LLM failure — propagate (see calc-comparison comment).
                raise
            except Exception as e:
                logger.warning(f'judge: sql-comparison failed: {e}')

        return sub

    @staticmethod
    def _render_final_answer_for_extraction(final_answer) -> str:
        if not final_answer:
            return '(no final answer submitted)'
        if isinstance(final_answer, str):
            return final_answer
        try:
            return json.dumps(final_answer, ensure_ascii=False, indent=2)
        except Exception:
            return str(final_answer)

    @staticmethod
    def _render_field_list(inputs: List[Dict]) -> str:
        chunks = []
        for c in inputs:
            chunks.append(f"'field': {c.get('field', '')};  ")
        return '\n' + ''.join(chunks)

    @staticmethod
    def _safe_load(raw: Optional[str], default):
        # raw is None or '' means the LLM client exhausted its own retries
        # (transient HTTP failure or 10x JSON-decode retries). That's a hard
        # failure — propagate as JudgeUnavailable so judge_phase retries the
        # whole pipeline and the reward function masks if all retries fail.
        # A non-empty raw that fails json.loads here is unusual (the LLM client
        # already validated parseability) — treat as soft failure and use the
        # default so calc/sql sections degrade independently.
        if raw is None or raw == '':
            raise JudgeUnavailable('LLM sub-call returned empty response after inner retries')
        try:
            return json.loads(raw)
        except Exception:
            return default


_CLIENT: Optional[JudgeClient] = None


def get_judge() -> JudgeClient:
    global _CLIENT
    if _CLIENT is None:
        _CLIENT = JudgeClient()
    return _CLIENT
