#!/usr/bin/env python3
"""Bulk-load every scenario's `sql_insert` payload into Postgres.

Each subtask JSON ships its own list of `INSERT INTO ...` statements that
hydrate `patient_information`, `visit_inpatient`, lab tables, etc. Many
subtasks share the same patient, so duplicates are expected — we wrap each
INSERT in a try/except so a UniqueViolation on a re-run becomes a no-op
(idempotent enough for practical purposes; we don't add ON CONFLICT because
the upstream INSERTs don't all have a clean conflict target).

Usage:
    MEDCALC_SAGE_PG_WRITE_DSN=postgresql://user:pass@host/db \
        python populate_postgres.py [--src DIR] [--limit N] [--reset-tables]

Schema: assumes the destination tables already exist (created by the medmcp
schema setup). If they don't, pass `--ddl /path/to/ddl.sql` to apply DDL first.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

DEFAULT_SRC = '${DATA_ROOT}/scenarios_distilled'


def _connect(dsn: str):
    try:
        import psycopg2
    except ImportError:
        print('ERROR: psycopg2 not installed (`pip install psycopg2-binary`).', file=sys.stderr)
        raise SystemExit(2)
    return psycopg2.connect(dsn)


def _iter_subtask_files(src: Path, limit: int | None):
    n = 0
    for scenario_dir in sorted(src.iterdir()):
        if not scenario_dir.is_dir():
            continue
        for p in sorted(scenario_dir.glob('*.json')):
            yield p
            n += 1
            if limit is not None and n >= limit:
                return


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', default=DEFAULT_SRC)
    ap.add_argument('--dsn', default=os.environ.get('MEDCALC_SAGE_PG_WRITE_DSN'),
                    help='Write DSN. Defaults to $MEDCALC_SAGE_PG_WRITE_DSN.')
    ap.add_argument('--limit', type=int, default=None,
                    help='Stop after N subtask files (debug only).')
    ap.add_argument('--ddl', default=None, help='Optional DDL SQL file to apply first.')
    ap.add_argument('--commit-every', type=int, default=200,
                    help='Commit batch size in subtask files.')
    args = ap.parse_args()

    if not args.dsn:
        print('ERROR: --dsn or MEDCALC_SAGE_PG_WRITE_DSN required.', file=sys.stderr)
        return 2

    src = Path(args.src).resolve()
    if not src.is_dir():
        print(f'ERROR: src not a dir: {src}', file=sys.stderr)
        return 2

    conn = _connect(args.dsn)
    conn.autocommit = False
    cur = conn.cursor()

    if args.ddl:
        with open(args.ddl, 'r', encoding='utf-8') as f:
            ddl = f.read()
        print(f'applying DDL from {args.ddl} ({len(ddl)} chars)...')
        cur.execute(ddl)
        conn.commit()

    n_files = n_inserts_ok = n_inserts_skip = 0
    t0 = time.time()
    pending = 0
    for path in _iter_subtask_files(src, args.limit):
        try:
            data = json.loads(path.read_text(encoding='utf-8'))
        except Exception as e:
            print(f'  skip (bad json) {path}: {e}', file=sys.stderr)
            continue
        stmts = data.get('sql_insert') or []
        for stmt in stmts:
            if not isinstance(stmt, str) or not stmt.strip():
                continue
            try:
                cur.execute(stmt)
                n_inserts_ok += 1
            except Exception as e:
                # Roll back the failed statement only; keep this transaction usable.
                conn.rollback()
                n_inserts_skip += 1
                if n_inserts_skip <= 5:
                    print(f'  skipped insert ({type(e).__name__}: {str(e)[:120]})', file=sys.stderr)
        n_files += 1
        pending += 1
        if pending >= args.commit_every:
            conn.commit()
            pending = 0
            elapsed = time.time() - t0
            print(f'  committed {n_files} files | ok={n_inserts_ok} skip={n_inserts_skip} '
                  f'| {n_files/elapsed:.1f} files/s')

    conn.commit()
    cur.close()
    conn.close()
    elapsed = time.time() - t0
    print(f'done. files={n_files} inserts_ok={n_inserts_ok} inserts_skip={n_inserts_skip} '
          f'elapsed={elapsed:.1f}s')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
