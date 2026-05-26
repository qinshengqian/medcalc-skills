"""SAGE two-phase scheduler.

Each call to `run()` produces TWO `RolloutOutput` objects (phase 0 and phase 1)
that share the same `pair_id`. The reward function (`MedcalcSageReward`) groups
them back together via `rollout_infos['pair_id']` and adds the SAGE skill bonus.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import random
import re
import uuid
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import medcalc_sage_config
import medcalc_sage_judge
import medcalc_sage_logging
import medcalc_sage_prompts
import medcalc_sage_skills
import medcalc_sage_tools

from swift.infer_engine.protocol import (ChatCompletionResponse, RolloutInferRequest, RolloutOutput)
from swift.rollout.multi_turn import MultiTurnScheduler

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

_JSON_BLOCK_RE = re.compile(r'\{.*\}', re.DOTALL)
# Reasoning-model chain-of-thought wrapper. Qwen3 / DeepSeek-R1-style
# outputs prepend `<think>...</think>` before the actual answer; the
# block can also contain example JSON that would confuse the greedy
# fallback. Strip closed blocks (non-greedy), then strip any unclosed
# trailing `<think>` (truncated reasoning).
_THINK_BLOCK_RE = re.compile(r'<think>.*?</think>\s*', re.DOTALL | re.IGNORECASE)
_UNCLOSED_THINK_RE = re.compile(r'<think>.*$', re.DOTALL | re.IGNORECASE)


def _strip_think(text: str) -> str:
    text = _THINK_BLOCK_RE.sub('', text)
    text = _UNCLOSED_THINK_RE.sub('', text)
    return text.strip()


def _parse_action(text: str) -> Optional[Dict[str, Any]]:
    """Best-effort extraction of the model's JSON action from one assistant turn."""
    if not text:
        return None
    s = _strip_think(text)
    # Strip ```json fences if present.
    if s.startswith('```'):
        s = re.sub(r'^```(?:json)?\s*', '', s)
        s = re.sub(r'\s*```$', '', s)
    try:
        return json.loads(s)
    except Exception:
        pass
    # Fall back to the largest JSON-looking block.
    m = _JSON_BLOCK_RE.search(s)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except Exception:
        return None


def _truncate(text: str, max_chars: int) -> str:
    if text is None:
        return ''
    if len(text) <= max_chars:
        return text
    head = text[: max_chars - 200]
    tail = text[-200:]
    return f'{head}\n... <truncated {len(text) - max_chars} chars> ...\n{tail}'


def _load_subtask(path: str) -> Dict[str, Any]:
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


def _build_judge_payload(subtask: Dict[str, Any], pair_state, phase: int,
                         tool_counts: Dict[str, int],
                         sql_steps: List[Dict[str, Any]],
                         process_success: bool) -> Dict[str, Any]:
    """Pack the per-phase context the judge needs."""
    final_answer = None
    pr = pair_state.phase_results.get(phase)
    if pr is not None:
        final_answer = pr.final_answer

    # GT for this single subtask: just one calculator entry.
    # NOTE: dataset's `calculator_final_answer` is ~always None — the actual
    # ground-truth answer lives in `_distill_final_answer` (produced by the
    # distill pipeline, success rate ~100% in this corpus). Without this
    # fallback the judge sends an empty GT to the comparator LLM and
    # `calc_value_acc` is structurally 0.
    gt_calculators = [{
        'name': subtask.get('calculator_name', ''),
        'final_answer': (subtask.get('calculator_final_answer')
                         or subtask.get('_distill_final_answer')
                         or ''),
    }]
    gt_calc_inputs = list(subtask.get('calculator_inputs') or [])

    return {
        'final_answer': final_answer,
        'patient_id': subtask.get('patient_id') or '',
        'gt_calculators': gt_calculators,
        'gt_calculator_inputs': gt_calc_inputs,
        'sql_steps': sql_steps,
        'tool_counts': tool_counts,
        'process_success': bool(process_success),
        'skip_sql': phase == 1,
    }


# ---------------------------------------------------------------------------
# scheduler
# ---------------------------------------------------------------------------

@dataclass
class _PhaseOutput:
    response: ChatCompletionResponse
    messages: List[Dict[str, str]]
    response_token_ids: List[List[int]]
    response_loss_mask: List[List[int]]
    rollout_logprobs: List[List[float]]
    full_python_code: str
    full_bash_commands: str
    sql_steps: List[Dict[str, Any]]
    tool_counts: Dict[str, int]
    process_success: bool
    n_turns: int


class MedcalcSageScheduler(MultiTurnScheduler):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cfg = medcalc_sage_config.get_config()
        self.broker = medcalc_sage_tools.get_broker()
        self.logger = medcalc_sage_logging.get_logger()
        self.max_turns_per_phase = self.cfg.max_turns_per_phase

    # ----------------------- public entry point -----------------------

    async def run(self, infer_request: 'RolloutInferRequest', request_config,
                  **kwargs) -> List['RolloutOutput']:
        data = infer_request.data_dict or {}
        scenario_name = data.get('scenario_name') or '(unknown_scenario)'
        subtask_files: List[str] = data.get('subtask_files') or []
        if len(subtask_files) < 2:
            # Degenerate: not enough subtasks. Emit one empty output to avoid
            # crashing the whole batch.
            logger.warning(
                f'scenario {scenario_name!r} has only {len(subtask_files)} subtask(s); skipping pair.')
            return await self._emit_skip_outputs(infer_request, request_config, kwargs)

        rng = random.Random(hash((scenario_name, infer_request.uuid or uuid.uuid4().hex)))
        a, b = rng.sample(subtask_files, 2)
        try:
            subA = _load_subtask(a)
            subB = _load_subtask(b)
        except Exception as e:
            logger.warning(f'failed to load subtask files for {scenario_name}: {e}')
            return await self._emit_skip_outputs(infer_request, request_config, kwargs)

        pair_id = uuid.uuid4().hex
        pair = medcalc_sage_skills.PairState(pair_id=pair_id, scenario=scenario_name)

        try:
            t0 = await self._step_one_phase(
                phase=0, subtask=subA, pair=pair,
                base_request=infer_request, request_config=request_config, infer_kwargs=kwargs)

            # Skills written via file_manager.create_file('<name>/SKILL.md', …)
            # have already been recorded into pair.created_skills by the broker.
            phase0_skills = list(pair.created_skills)
            self.logger.write(pair_id, {
                'kind': 'phase0_done',
                'scenario': scenario_name,
                'subtask_id': subA.get('subtask_id'),
                'calculator_name': subA.get('calculator_name'),
                'tool_counts': t0.tool_counts,
                'process_success': t0.process_success,
                'extracted_skills': phase0_skills,
                'n_turns': t0.n_turns,
            })

            t1 = await self._step_one_phase(
                phase=1, subtask=subB, pair=pair,
                base_request=infer_request, request_config=request_config, infer_kwargs=kwargs)

            # Bonus heuristic: any phase-0-created skill whose name shows up
            # in phase-1 bash (`python <skill>/scripts/main.py …`) or python
            # REPL (without a re-`def`) counts as a reuse.
            skill_count_used = medcalc_sage_skills.count_skill_uses(
                phase0_skills,
                run_python_code=t1.full_python_code,
                bash_commands=t1.full_bash_commands,
            )
            self.logger.write(pair_id, {
                'kind': 'phase1_done',
                'scenario': scenario_name,
                'subtask_id': subB.get('subtask_id'),
                'calculator_name': subB.get('calculator_name'),
                'tool_counts': t1.tool_counts,
                'process_success': t1.process_success,
                'skill_count_used': skill_count_used,
                'n_turns': t1.n_turns,
            })

            judge0 = _build_judge_payload(subA, pair, 0, t0.tool_counts, t0.sql_steps, t0.process_success)
            judge1 = _build_judge_payload(subB, pair, 1, t1.tool_counts, t1.sql_steps, t1.process_success)

            out0 = self._pack_rollout_output(
                t0, pair_id=pair_id, phase=0, scenario_name=scenario_name,
                subtask_id=subA.get('subtask_id', ''),
                skill_count_used=0, judge_payload=judge0)
            out1 = self._pack_rollout_output(
                t1, pair_id=pair_id, phase=1, scenario_name=scenario_name,
                subtask_id=subB.get('subtask_id', ''),
                skill_count_used=skill_count_used, judge_payload=judge1)
            return [out0, out1]
        finally:
            try:
                await self.broker.release_pair(pair_id)
            except Exception as e:
                logger.warning(f'release_pair {pair_id} failed: {e}')

    # ----------------------- per-phase loop -----------------------

    async def _step_one_phase(
        self,
        *,
        phase: int,
        subtask: Dict[str, Any],
        pair: medcalc_sage_skills.PairState,
        base_request: 'RolloutInferRequest',
        request_config,
        infer_kwargs: Dict[str, Any],
    ) -> _PhaseOutput:
        calc_name = subtask.get('calculator_name') or '(unknown calculator)'
        sys_prompt = await medcalc_sage_prompts.build_system_prompt()
        user_prompt = medcalc_sage_prompts.build_user_prompt(subtask, calc_name)
        messages: List[Dict[str, str]] = [
            {'role': 'system', 'content': sys_prompt},
            {'role': 'user', 'content': user_prompt},
        ]

        # Per-step message dump: write phase header (system + user) once,
        # then one event per assistant / observation append. Reading the JSONL
        # in order reconstructs the conversation even if a phase crashes
        # mid-loop. Lives next to phase0_done / phase1_done events in
        # `sage_rollouts/<pair_id>.jsonl`.
        self.logger.write(pair.pair_id, {
            'kind': 'phase_start',
            'phase': phase,
            'subtask_id': subtask.get('subtask_id'),
            'calculator_name': calc_name,
            'messages': list(messages),
        })

        # Per-turn collectors.
        token_ids_per_turn: List[List[int]] = []
        loss_mask_per_turn: List[List[int]] = []
        logprobs_per_turn: List[List[float]] = []
        full_code_pieces: List[str] = []
        full_bash_pieces: List[str] = []
        sql_steps: List[Dict[str, Any]] = []
        tool_counts: Dict[str, int] = {}
        process_success = False
        last_response: Optional[ChatCompletionResponse] = None

        tokenizer = self.tokenizer

        # Reserve a small budget for at least one assistant response. Without
        # this, multi-turn rollouts can grow the prompt past max_model_len and
        # vLLM's _prepare_generation_config clamps `max_tokens = max_model_len -
        # num_tokens` to a negative number, which raises VLLMValidationError on
        # the server (HTTP 500) and crashes the trainer.
        max_model_len = getattr(self.infer_engine, 'max_model_len', None) or 65536
        # Budget reserved for at least one assistant response. Must also cover
        # the gap between our `_count_message_tokens` (chat-template tokenize)
        # and swift's internal `num_tokens` (which adds response_prefix like
        # `<think>\n` plus per-turn separators) — observed gap up to ~50 tokens.
        # 1024 leaves enough safety margin without prematurely killing turns.
        min_completion_budget = 2048

        for turn in range(self.max_turns_per_phase):
            # Pre-flight prompt length check — if the next infer would have <
            # min_completion_budget tokens to write, stop the phase rather than
            # 500 the server.
            prompt_token_count = self._count_message_tokens(tokenizer, messages)
            if prompt_token_count + min_completion_budget >= max_model_len:
                logger.warning(
                    f'phase {phase}: prompt {prompt_token_count} tokens leaves '
                    f'<{min_completion_budget} for completion (cap={max_model_len}); '
                    f'breaking after {turn} turns.')
                tool_counts['__context_exhausted__'] = tool_counts.get('__context_exhausted__', 0) + 1
                break

            # Build per-turn request (clone to avoid mutating caller's object).
            cur_req = deepcopy(base_request)
            cur_req.messages = messages
            cur_req.data_dict = {}  # we don't need original payload anymore

            try:
                response = await self.infer_engine.infer_async(cur_req, request_config, **infer_kwargs)
            except Exception as exc:
                logger.warning(
                    f'phase {phase} turn {turn}: infer_async failed ({exc}); '
                    f'breaking loop with {len(token_ids_per_turn)} turns so far')
                tool_counts['__infer_error__'] = tool_counts.get('__infer_error__', 0) + 1
                break
            last_response = response
            choice = response.choices[0]
            text = choice.message.content or ''

            messages.append({'role': 'assistant', 'content': text})
            self.logger.write(pair.pair_id, {
                'kind': 'turn',
                'phase': phase,
                'turn': turn,
                'role': 'assistant',
                'content': text,
            })

            # Track assistant tokens with mask=1.
            asst_tokens = list(choice.token_ids or []) if choice.token_ids else self._encode(tokenizer, text)
            token_ids_per_turn.append(asst_tokens)
            loss_mask_per_turn.append([1] * len(asst_tokens))
            logprobs_per_turn.append(self._extract_logprobs(choice, n_tokens=len(asst_tokens)))

            action = _parse_action(text)
            if not action or not isinstance(action, dict):
                obs = ('Error: response could not be parsed as JSON. Reply with '
                       'one JSON object containing "thought" and either "action" '
                       '(to call a tool) or "answer" (to finish).')
                self._append_observation(messages, token_ids_per_turn, loss_mask_per_turn,
                                         logprobs_per_turn, tokenizer, obs)
                self.logger.write(pair.pair_id, {
                    'kind': 'turn',
                    'phase': phase,
                    'turn': turn,
                    'role': 'user',
                    'content': obs,
                    'parse_error': True,
                })
                tool_counts['__parse_error__'] = tool_counts.get('__parse_error__', 0) + 1
                continue

            # Terminal: model emits `{"thought": ..., "answer": ...}` (matches
            # distill's ReAct loop). Capture the answer string and end the phase.
            if 'answer' in action:
                ans_raw = action.get('answer')
                if isinstance(ans_raw, str):
                    final_ans = ans_raw
                else:
                    try:
                        final_ans = json.dumps(ans_raw, ensure_ascii=False)
                    except Exception:
                        final_ans = str(ans_raw)
                from medcalc_sage_skills import PhaseResult
                pair.phase_results[phase] = PhaseResult(final_answer=final_ans)
                process_success = True
                tool_counts['__answer__'] = tool_counts.get('__answer__', 0) + 1
                self.logger.write(pair.pair_id, {
                    'kind': 'turn',
                    'phase': phase,
                    'turn': turn,
                    'role': 'assistant',
                    'content': _truncate(final_ans, self.cfg.obs_truncate_chars),
                    'terminal': True,
                    'answer': True,
                })
                break

            if 'action' not in action or not isinstance(action['action'], dict):
                obs = ('Error: response is missing a valid `action` object. Reply '
                       'with one JSON object containing "thought" and either '
                       '"action" or "answer".')
                self._append_observation(messages, token_ids_per_turn, loss_mask_per_turn,
                                         logprobs_per_turn, tokenizer, obs)
                self.logger.write(pair.pair_id, {
                    'kind': 'turn',
                    'phase': phase,
                    'turn': turn,
                    'role': 'user',
                    'content': obs,
                    'parse_error': True,
                })
                tool_counts['__parse_error__'] = tool_counts.get('__parse_error__', 0) + 1
                continue

            act = action['action']
            server = act.get('server') or ''
            tool = act.get('tool') or ''
            arguments = act.get('arguments') or {}
            tool_counts[tool] = tool_counts.get(tool, 0) + 1

            obs = await self.broker.call(pair, phase, server, tool, arguments)

            # Track full python source for skill-use heuristic.
            if tool == 'run_python' and isinstance(arguments.get('code'), str):
                full_code_pieces.append(arguments['code'])
            # Track bash commands for skill-use heuristic — distill-style
            # skills are invoked via `python <skill>/scripts/main.py ...`.
            if server == 'bash' and isinstance(arguments.get('command'), str):
                full_bash_pieces.append(arguments['command'])

            # Track SQL steps for the judge's sql_extraction prompt.
            if 'sql' in tool:
                sql_steps.append({
                    'action': {'tool': tool, 'arguments': arguments},
                    'observation': _truncate(obs, self.cfg.obs_truncate_chars),
                })

            obs_text = f'Observation:\n{_truncate(obs, self.cfg.obs_truncate_chars)}'
            self._append_observation(messages, token_ids_per_turn, loss_mask_per_turn,
                                     logprobs_per_turn, tokenizer, obs_text)
            self.logger.write(pair.pair_id, {
                'kind': 'turn',
                'phase': phase,
                'turn': turn,
                'role': 'user',
                'tool': tool,
                'content': obs_text,
            })

        if last_response is None:
            # Reachable now via the prompt-length pre-flight: turn 0 already
            # over budget. Synthesize a minimal empty response so the rollout
            # output is well-formed and the trainer doesn't crash.
            from copy import deepcopy as _dc
            last_response = await self.infer_engine.infer_async(
                _dc(base_request), request_config, **infer_kwargs)
            choice = last_response.choices[0]
            asst_tokens = list(choice.token_ids or []) if choice.token_ids else []
            token_ids_per_turn.append(asst_tokens)
            loss_mask_per_turn.append([1] * len(asst_tokens))
            logprobs_per_turn.append(self._extract_logprobs(choice, n_tokens=len(asst_tokens)))

        return _PhaseOutput(
            response=last_response,
            messages=messages,
            response_token_ids=token_ids_per_turn,
            response_loss_mask=loss_mask_per_turn,
            rollout_logprobs=logprobs_per_turn,
            full_python_code='\n'.join(full_code_pieces),
            full_bash_commands='\n'.join(full_bash_pieces),
            sql_steps=sql_steps,
            tool_counts=tool_counts,
            process_success=process_success,
            n_turns=len(token_ids_per_turn),
        )

    # ----------------------- helpers -----------------------

    def _append_observation(self, messages, token_ids_per_turn, loss_mask_per_turn,
                            logprobs_per_turn, tokenizer, obs_text: str):
        messages.append({'role': 'user', 'content': obs_text})
        obs_tokens = self._encode(tokenizer, obs_text)
        token_ids_per_turn.append(obs_tokens)
        loss_mask_per_turn.append([0] * len(obs_tokens))
        logprobs_per_turn.append([])  # observation has no model logprobs

    @staticmethod
    def _count_message_tokens(tokenizer, messages: List[Dict[str, str]]) -> int:
        """Approximate prompt token count using the tokenizer's chat template
        when available, falling back to summing role+content encodings.
        Conservative — we'd rather over-estimate and break the loop early
        than 500 the server."""
        if tokenizer is None or not messages:
            return 0
        try:
            ids = tokenizer.apply_chat_template(messages, tokenize=True,
                                                add_generation_prompt=True)
            # Add safety margin to account for swift's internal num_tokens
            # which may include response_prefix (e.g., '<think>\n') and
            # per-turn separators that apply_chat_template doesn't emit
            # identically. Observed gap up to ~50; 128 is conservative.
            return (len(ids) if ids is not None else 0) + 512
        except Exception:
            pass
        n = 0
        for m in messages:
            try:
                n += len(tokenizer.encode(m.get('content') or '',
                                          add_special_tokens=False))
                n += 8  # rough overhead per message turn
            except Exception:
                pass
        return n + 512

    @staticmethod
    def _encode(tokenizer, text: str) -> List[int]:
        if tokenizer is None or text is None:
            return []
        try:
            return list(tokenizer.encode(text, add_special_tokens=False))
        except TypeError:
            return list(tokenizer.encode(text))
        except Exception:
            return []

    @staticmethod
    def _extract_logprobs(choice, n_tokens: int) -> List[float]:
        lp = getattr(choice, 'logprobs', None)
        if not lp:
            return []
        items = lp.get('content') if isinstance(lp, dict) else None
        if not items:
            return []
        try:
            vals = [float(it.get('logprob', 0.0)) for it in items]
        except Exception:
            return []
        # Truncate / pad to match the assistant token count.
        if len(vals) > n_tokens:
            vals = vals[:n_tokens]
        return vals

    def _pack_rollout_output(
        self,
        phase_out: _PhaseOutput,
        *,
        pair_id: str,
        phase: int,
        scenario_name: str,
        subtask_id: str,
        skill_count_used: int,
        judge_payload: Dict[str, Any],
    ) -> 'RolloutOutput':
        # rollout_logprobs MUST satisfy len(logprobs) == sum(mask) per turn (see
        # multi_turn.py:271-300). Filter out empty observation logprob slots: the
        # validator iterates all turns and we have `[]` for observation turns
        # while their mask is all-zero, which sums to 0 — that's fine.
        infos = {
            'pair_id': pair_id,
            'phase': phase,
            'scenario_name': scenario_name,
            'subtask_id': subtask_id,
            'skill_count_used': int(skill_count_used),
            'n_turns': phase_out.n_turns,
            'tool_counts': phase_out.tool_counts,
            'process_success': phase_out.process_success,
            'judge_payload': judge_payload,
        }
        return RolloutOutput(
            response=phase_out.response,
            messages=phase_out.messages,
            response_token_ids=phase_out.response_token_ids,
            response_loss_mask=phase_out.response_loss_mask,
            rollout_logprobs=phase_out.rollout_logprobs,
            rollout_infos=infos,
        )

    async def _emit_skip_outputs(self, infer_request, request_config, infer_kwargs) -> List['RolloutOutput']:
        """Fallback when a row can't be paired — return one empty output."""
        cur_req = deepcopy(infer_request)
        response = await self.infer_engine.infer_async(cur_req, request_config, **infer_kwargs)
        choice = response.choices[0]
        tokens = list(choice.token_ids or [])
        return [RolloutOutput(
            response=response,
            messages=cur_req.messages + [{'role': 'assistant', 'content': choice.message.content or ''}],
            response_token_ids=[tokens],
            response_loss_mask=[[1] * len(tokens)],
            rollout_logprobs=[[]],
            rollout_infos={'pair_id': uuid.uuid4().hex, 'phase': 0, 'skipped': True},
        )]
