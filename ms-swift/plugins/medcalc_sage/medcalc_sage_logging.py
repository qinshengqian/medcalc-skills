"""Per-pair JSON logging for SAGE rollouts (chat-messages format).

One file per pair under ``<log_dir>/<run_stamp>/<pair_id>.json``. Each file
contains the full system + user + assistant + observation conversation across
both SAGE phases, in the same shape that would be fed back into the LLM, plus
per-phase summaries. The file is rewritten atomically on every event so a
crash mid-phase still leaves a readable snapshot.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import threading
import time
from typing import Any, Dict, Optional


def _now_stamp() -> str:
    return _dt.datetime.now().strftime('%Y%m%d-%H%M%S')


class RolloutLogger:
    """Buffer per-pair conversation state and flush to JSON on every event.

    Event kinds consumed (emitted by ``medcalc_sage_scheduler``):
      * ``phase_start`` — seeds the phase with system + user messages
      * ``turn`` — appends one assistant / observation / tool message
      * ``phase0_done`` / ``phase1_done`` — fills in the per-phase summary
    """

    def __init__(self, log_dir: str, run_stamp: Optional[str] = None):
        self.run_stamp = run_stamp or _now_stamp()
        self.run_dir = os.path.join(log_dir, self.run_stamp)
        os.makedirs(self.run_dir, exist_ok=True)
        self._lock = threading.Lock()
        self._buf: Dict[str, Dict[str, Any]] = {}

    def _ensure_pair(self, pair_id: str) -> Dict[str, Any]:
        if pair_id not in self._buf:
            self._buf[pair_id] = {
                'pair_id': pair_id,
                'scenario': None,
                'phases': {},
            }
        return self._buf[pair_id]

    def _ensure_phase(self, pair: Dict[str, Any], phase: int) -> Dict[str, Any]:
        if phase not in pair['phases']:
            pair['phases'][phase] = {
                'phase': phase,
                'subtask_id': None,
                'calculator_name': None,
                'summary': None,
                'messages': [],
            }
        return pair['phases'][phase]

    def _path(self, pair_id: str) -> str:
        return os.path.join(self.run_dir, f'{pair_id}.json')

    def _flush(self, pair_id: str) -> None:
        pair = self._buf[pair_id]
        out = {
            'pair_id': pair['pair_id'],
            'scenario': pair['scenario'],
            'updated_at': time.time(),
            'phases': [pair['phases'][k] for k in sorted(pair['phases'].keys())],
        }
        if '_events' in pair:
            out['_events'] = pair['_events']
        path = self._path(pair_id)
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(out, f, ensure_ascii=False, indent=2, default=str)
        os.replace(tmp, path)

    def write(self, pair_id: str, record: Dict[str, Any]) -> None:
        kind = record.get('kind')
        with self._lock:
            pair = self._ensure_pair(pair_id)

            if kind == 'phase_start':
                phase_idx = record.get('phase')
                ph = self._ensure_phase(pair, phase_idx)
                ph['subtask_id'] = record.get('subtask_id')
                ph['calculator_name'] = record.get('calculator_name')
                ph['messages'] = list(record.get('messages') or [])
            elif kind == 'turn':
                phase_idx = record.get('phase')
                ph = self._ensure_phase(pair, phase_idx)
                msg: Dict[str, Any] = {
                    'role': record.get('role') or 'user',
                    'content': record.get('content', ''),
                }
                if record.get('tool'):
                    msg['_tool'] = record['tool']
                if record.get('parse_error'):
                    msg['_parse_error'] = True
                if record.get('terminal'):
                    msg['_terminal'] = True
                ph['messages'].append(msg)
            elif kind in ('phase0_done', 'phase1_done'):
                phase_idx = 0 if kind == 'phase0_done' else 1
                ph = self._ensure_phase(pair, phase_idx)
                ph['summary'] = {k: v for k, v in record.items()
                                 if k not in ('kind', 'phase', 'ts')}
                if pair['scenario'] is None:
                    pair['scenario'] = record.get('scenario')
            else:
                pair.setdefault('_events', []).append(record)

            self._flush(pair_id)
            # NOTE: do NOT pop the buffer on phase1_done. The reward event
            # arrives later (emitted by the trainer-side reward fn, after the
            # scheduler returned), and popping here means _ensure_pair would
            # rebuild an empty dict and _flush would overwrite the file,
            # clobbering the conversation log. Keep the buffer until the
            # process ends; per-pair memory is small (a few KB).


_LOGGER: Optional[RolloutLogger] = None


def get_logger() -> RolloutLogger:
    global _LOGGER
    if _LOGGER is None:
        import medcalc_sage_config
        _LOGGER = RolloutLogger(medcalc_sage_config.get_config().log_dir)
    return _LOGGER
