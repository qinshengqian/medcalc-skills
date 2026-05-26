#!/usr/bin/env python3
"""Build train/dev JSONL for medcalc_sage.

Layout in source dir:
    <root>/<scenario_name>/<subtask>.json   # one calculator per scenario folder

Each output row carries everything the scheduler needs at run time:
    {
      "messages":      [{"role": "user", "content": "<placeholder>"}],
      "scenario_name": str,
      "subtask_files": [absolute path, ...],
    }

The placeholder `messages` field exists only to satisfy ms-swift's preprocessor
(it must see at least one chat turn). The scheduler builds the real prompt
from the per-subtask JSON at rollout time.

Split: 90/10 train/dev via `sha256(scenario_name + seed)` so the same scenario
always lands on the same side. Folders with < 2 subtasks are dropped (a SAGE
pair needs two subtasks).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

DEFAULT_SRC = '${DATA_ROOT}/scenarios_distilled'
DEFAULT_OUT = '${PROJ_ROOT}/main/data/medcalc_sage'
DEFAULT_SEED = 7
DEFAULT_DEV_FRAC = 0.10


def _bucket(name: str, seed: int) -> float:
    h = hashlib.sha256(f'{name}::{seed}'.encode('utf-8')).hexdigest()
    # First 8 hex chars = 32 bits; map to [0, 1).
    return int(h[:8], 16) / 0x100000000


def _row(scenario_name: str, files: list[str]) -> dict:
    return {
        'messages': [{'role': 'user', 'content': '<medcalc_sage placeholder — see scheduler>'}],
        'scenario_name': scenario_name,
        'subtask_files': sorted(files),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=DEFAULT_SRC, help='scenarios_distilled root')
    ap.add_argument('--out', default=DEFAULT_OUT, help='output directory for train/dev jsonl')
    ap.add_argument('--seed', type=int, default=DEFAULT_SEED)
    ap.add_argument('--dev-frac', type=float, default=DEFAULT_DEV_FRAC)
    ap.add_argument('--min-subtasks', type=int, default=2)
    args = ap.parse_args()

    src = Path(args.src).resolve()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    if not src.is_dir():
        print(f'ERROR: src not a directory: {src}', file=sys.stderr)
        return 2

    train_path = out / 'train.jsonl'
    dev_path = out / 'dev.jsonl'

    n_total = n_dropped = n_train = n_dev = 0
    n_subtasks_train = n_subtasks_dev = 0

    with open(train_path, 'w', encoding='utf-8') as ftr, open(dev_path, 'w', encoding='utf-8') as fdv:
        for scenario_dir in sorted(src.iterdir()):
            if not scenario_dir.is_dir():
                continue
            n_total += 1
            files = sorted(str(p) for p in scenario_dir.glob('*.json'))
            if len(files) < args.min_subtasks:
                n_dropped += 1
                continue
            row = _row(scenario_dir.name, files)
            line = json.dumps(row, ensure_ascii=False)
            if _bucket(scenario_dir.name, args.seed) < args.dev_frac:
                fdv.write(line + '\n')
                n_dev += 1
                n_subtasks_dev += len(files)
            else:
                ftr.write(line + '\n')
                n_train += 1
                n_subtasks_train += len(files)

    print(f'scanned   : {n_total} folders under {src}')
    print(f'dropped   : {n_dropped} (< {args.min_subtasks} subtasks)')
    print(f'train     : {n_train} scenarios, {n_subtasks_train} subtasks  -> {train_path}')
    print(f'dev       : {n_dev} scenarios, {n_subtasks_dev} subtasks  -> {dev_path}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
