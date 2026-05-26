"""ToolBroker — single dispatch point for all SAGE tool calls.

Composes:
  - run_python (delegated to PythonExecutorPool, per-pair persistent REPL)
  - postgres_executor.* / google_search.* (medmcp stdio MCP, with semaphores)
  - file_manager.{read_file,create_file,edit_file} (medmcp stdio MCP,
    rooted at SKILLS_ROOT_PATH = main/src/skills_rl)
  - skill_search (medmcp stdio MCP, replaces the older in-proc PairLibrary
    search; reads the same on-disk SKILLS_ROOT_PATH)
  - bash (medmcp stdio MCP, sandboxed to SKILLS_ROOT_PATH)

Termination is signalled by the model emitting `{"thought": ..., "answer":
...}` from the assistant turn — the scheduler intercepts that and ends
the rollout. The broker no longer hosts a synthetic submit_final_answer
tool.

Skill persistence is disk-only and entirely model-driven: the model
calls `file_manager.create_file('<skill_name>/SKILL.md', …)` (and a
matching `scripts/main.py`) when it wants to save a skill. The broker
notices these create_file calls and records the skill name on
`pair_state.created_skills` so the scheduler can compute the SAGE bonus
(phase-0 saved + phase-1 used).
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import shutil
import traceback
from pathlib import Path
from typing import Any, Dict, List, Optional

import medcalc_sage_config
import medcalc_sage_python_pool
import medcalc_sage_skills

logger = logging.getLogger(__name__)


# Matches '<skill_dir>/SKILL.md' — the file_manager path the model uses to
# register a new skill. Trailing slash on the skill_dir is allowed via
# normalization. Anchored to start so 'foo/SKILL.md' matches but not
# 'foo/bar/SKILL.md' (skills are always one level under skills root).
_SKILL_MD_PATH = re.compile(r'^\s*([^/\\]+?)/SKILL\.md\s*$', re.IGNORECASE)

# Per-pair view directory (symlink farm rooted under SKILLS_ROOT) used by
# the bash tool so model-visible paths look like `<short>/...` even though
# the real on-disk dirs are `<pair_id>__<short>/`. Kept hidden so
# skill_search (which iterates SKILLS_ROOT.iterdir()) ignores it: its loop
# at server.py skips items starting with `__`, but a leading `.` is also
# safe since we strip leading-dot dirs in _run_skill_search post-filter.
_PAIR_VIEWS_SUBDIR = '.pair_views'


def _add_prefix(file_path: str, prefix: str) -> str:
    """Prepend `prefix` to the first path segment.

    'bmi_calculator/SKILL.md' + 'PFX__' -> 'PFX__bmi_calculator/SKILL.md'
    'bmi_calculator'           + 'PFX__' -> 'PFX__bmi_calculator'
    Empty / pure-slash inputs pass through unchanged so the MCP server
    can surface its own validation error.
    """
    if not file_path:
        return file_path
    s = file_path.lstrip('./').lstrip('/')
    if not s:
        return file_path
    if '/' in s:
        head, tail = s.split('/', 1)
        return f'{prefix}{head}/{tail}'
    return f'{prefix}{s}'


def _strip_prefix(file_path: str, prefix: str) -> str:
    """Inverse of _add_prefix on the first segment only."""
    if not file_path or not prefix:
        return file_path
    if file_path.startswith(prefix):
        return file_path[len(prefix):]
    if '/' in file_path:
        head, tail = file_path.split('/', 1)
        if head.startswith(prefix):
            return f'{head[len(prefix):]}/{tail}'
    return file_path


def _short_name(file_path: str) -> str:
    """Return the first path segment (the skill dir name)."""
    if not file_path:
        return ''
    s = file_path.lstrip('./').lstrip('/')
    return s.split('/', 1)[0]


class ToolError(Exception):
    pass


class ToolBroker:
    """Single broker per rollout-server process."""

    def __init__(self):
        cfg = medcalc_sage_config.get_config()
        self.cfg = cfg
        self._py_pool = medcalc_sage_python_pool.PythonExecutorPool(
            python_executable=cfg.python_executable,
            default_timeout=cfg.python_timeout_s)
        self._pg_sem = asyncio.Semaphore(cfg.pg_concurrency)
        self._google_sem = asyncio.Semaphore(cfg.google_concurrency)
        self._fm_sem = asyncio.Semaphore(cfg.file_manager_concurrency)
        self._skill_search_sem = asyncio.Semaphore(cfg.skill_search_concurrency)
        self._bash_sem = asyncio.Semaphore(cfg.bash_concurrency)
        self._mcp_manager = None  # lazy
        self._mcp_lock = asyncio.Lock()

    async def _get_mcp_manager(self):
        if self._mcp_manager is not None:
            return self._mcp_manager
        async with self._mcp_lock:
            if self._mcp_manager is None:
                from mymcp.manager import MCPManager
                mgr = MCPManager(self.cfg.mcp_config_path)
                await mgr.initialize()
                self._mcp_manager = mgr
        return self._mcp_manager

    # ---------------- per-pair lifecycle ----------------

    async def get_python_executor(self, pair_id: str):
        return await self._py_pool.get(pair_id)

    async def release_pair(self, pair_id: str):
        await self._py_pool.release(pair_id)
        # Drop the per-pair symlink view used by bash. Real `<pair_id>__*`
        # skill dirs are kept on disk for post-mortem / training analysis.
        view = Path(self.cfg.skills_root_path) / _PAIR_VIEWS_SUBDIR / pair_id
        if view.exists() or view.is_symlink():
            shutil.rmtree(view, ignore_errors=True)

    async def shutdown(self):
        await self._py_pool.shutdown()

    # ---------------- dispatch ----------------

    async def call(
        self,
        pair_state,           # PairState — holds created_skills + phase_results
        phase: int,
        server: str,
        tool: str,
        arguments: Dict[str, Any],
    ) -> str:
        """Run one tool and return the observation text.

        Termination is no longer a tool concern — the scheduler intercepts
        `{thought, answer}` JSON from the model directly.
        """
        try:
            if server == 'python_executor' and tool == 'run_python':
                return await self._run_python(pair_state, arguments)
            if server == 'postgres_executor':
                return await self._run_postgres(tool, arguments)
            if server == 'google_search':
                return await self._run_google(tool, arguments)
            if server == 'file_manager':
                return await self._run_file_manager(pair_state, tool, arguments)
            if server == 'skill_search':
                return await self._run_skill_search(pair_state, tool, arguments)
            if server == 'bash':
                return await self._run_bash(pair_state, tool, arguments)
            return f'Error: unknown tool {server}/{tool}'
        except ToolError as e:
            return f'Error: {e}'
        except Exception as e:
            # Surface a clean, actionable message for the model. The full
            # traceback is logged for the operator instead of being inlined
            # into the rollout transcript (the model can't act on a Python
            # traceback and it confuses subsequent turns).
            cls = type(e).__name__
            msg = str(e) or cls
            logger.error(
                f'tool {server}/{tool} raised {cls}: {msg}\n'
                f'{traceback.format_exc()}')
            return f'Error: {server}/{tool} failed ({cls}: {msg}). You may retry or use a different tool.'

    async def list_tools_str(self) -> str:
        """Return the live MCP tool catalog as a JSON string, matching the
        format `MCPManager.list_tools_str()` produces — the same payload
        distill_skills.py renders into ReAct's TOOLS_PROMPT placeholder."""
        manager = await self._get_mcp_manager()
        return await manager.list_tools_str()

    # ---------------- individual tool implementations ----------------

    async def _run_python(self, pair_state, arguments: Dict) -> str:
        code = (arguments or {}).get('code')
        if not isinstance(code, str) or not code.strip():
            raise ToolError('run_python requires `code: str` argument.')
        ex = await self._py_pool.get(pair_state.pair_id)
        return await asyncio.wait_for(ex.run(code), timeout=self.cfg.tool_timeout_s)

    async def _run_postgres(self, tool: str, arguments: Dict) -> str:
        async with self._pg_sem:
            return await self._mcp_call('postgres_executor', tool, arguments)

    async def _run_google(self, tool: str, arguments: Dict) -> str:
        async with self._google_sem:
            return await self._mcp_call('google_search', tool, arguments)

    # ---------------- per-pair filesystem isolation ----------------
    #
    # All three filesystem-touching tools (file_manager, skill_search, bash)
    # operate on the same SKILLS_ROOT. To keep concurrent rollouts of the
    # same case from clobbering each other, the broker prepends
    # `<pair_id>__` to the first path segment of every model-supplied path
    # before sending to the MCP server, and strips it back out on the way
    # back. The model itself only ever sees short names like
    # `bmi_calculator/SKILL.md`.

    @staticmethod
    def _pair_prefix(pair_state) -> str:
        return f'{pair_state.pair_id}__'

    def _pair_view_dir(self, pair_state) -> Path:
        return Path(self.cfg.skills_root_path) / _PAIR_VIEWS_SUBDIR / pair_state.pair_id

    def _refresh_pair_view(self, pair_state) -> None:
        """Sync `<SKILLS_ROOT>/.pair_views/<pair_id>/<short>` symlinks
        with `pair_state.created_skills`. Used by the bash tool so model-
        visible commands (`ls`, `cat foo/SKILL.md`) see short names while
        the real dirs sit at `<pair_id>__<short>/`. Idempotent.
        """
        prefix = self._pair_prefix(pair_state)
        view = self._pair_view_dir(pair_state)
        view.mkdir(parents=True, exist_ok=True)
        skills_root = Path(self.cfg.skills_root_path).resolve()
        for short in pair_state.created_skills:
            link = view / short
            target = skills_root / f'{prefix}{short}'
            if link.is_symlink() or link.exists():
                try:
                    if link.resolve() == target.resolve():
                        continue
                except OSError:
                    pass
                link.unlink(missing_ok=True)
            try:
                link.symlink_to(target)
            except OSError as e:
                logger.warning(f'_refresh_pair_view: symlink {link} -> {target} failed: {e}')

    async def _run_file_manager(self, pair_state, tool: str, arguments: Dict) -> str:
        args = dict(arguments or {})
        original_path = args.get('file_path') or ''
        prefix = self._pair_prefix(pair_state)

        # Detect SKILL.md on the ORIGINAL (un-prefixed) path so
        # created_skills stays as short names — count_skill_uses depends
        # on this matching the function name the model writes in code.
        is_new_skill_md = False
        if tool == 'create_file':
            m = _SKILL_MD_PATH.match(str(original_path))
            if m:
                skill_name = m.group(1)
                if skill_name and skill_name not in pair_state.created_skills:
                    pair_state.created_skills.append(skill_name)
                    is_new_skill_md = True

        if 'file_path' in args:
            args['file_path'] = _add_prefix(str(original_path), prefix)

        async with self._fm_sem:
            raw = await self._mcp_call('file_manager', tool, args)

        # Strip prefix from any path-shaped fields the server echoes back
        # so the model never sees the on-disk name.
        cleaned = _strip_prefix_in_response(raw, prefix)

        if is_new_skill_md:
            # Make this skill visible under its short name in the bash view.
            try:
                self._refresh_pair_view(pair_state)
            except Exception as e:
                logger.warning(f'_refresh_pair_view after create_file failed: {e}')

        return cleaned

    async def _run_skill_search(self, pair_state, tool: str, arguments: Dict) -> str:
        args = dict(arguments or {})
        prefix = self._pair_prefix(pair_state)
        # Always pull the server-side max so client-side filtering still has
        # candidates left after dropping other pairs' skills. Cache the
        # caller's intended cap and apply it after the rewrite.
        try:
            requested_top_n = int(args.get('top_n') or 3)
        except (TypeError, ValueError):
            requested_top_n = 3
        requested_top_n = max(1, min(requested_top_n, 20))
        args['top_n'] = 20

        async with self._skill_search_sem:
            raw = await self._mcp_call('skill_search', tool, args)

        return _filter_skill_search_response(raw, prefix, requested_top_n)

    async def _run_bash(self, pair_state, tool: str, arguments: Dict) -> str:
        args = dict(arguments or {})
        prefix = self._pair_prefix(pair_state)
        # Refresh the view dir before each bash call: model may have just
        # written a new skill, and we always want `ls` to see it.
        try:
            self._refresh_pair_view(pair_state)
        except Exception as e:
            logger.warning(f'_refresh_pair_view before bash failed: {e}')
        view_rel = f'{_PAIR_VIEWS_SUBDIR}/{pair_state.pair_id}'
        original_cmd = str(args.get('command') or '')
        # Bash MCP server runs with cwd=SKILLS_ROOT, so the view is
        # accessible as a relative path. Wrap so model-supplied commands
        # see only their own pair's skills under short names.
        args['command'] = f'cd {view_rel} && ({original_cmd})'

        async with self._bash_sem:
            raw = await self._mcp_call('bash', tool, args)

        # Best-effort: strip prefix from any output that leaked an absolute
        # or full-name path (e.g. `pwd`, `realpath`, error messages).
        return raw.replace(prefix, '') if isinstance(raw, str) else raw

    async def _mcp_call(self, server: str, tool: str, arguments: Dict) -> str:
        # Self-heal: if a previous call's wait_for cancellation tripped the
        # well-known anyio cancel-scope bug in the MCP SDK, the shared client
        # session ends up in a half-closed state and every subsequent RPC
        # raises ClosedResourceError until the manager is rebuilt. Catch it
        # once, drop the manager so the next caller reconnects, and retry
        # this call inline so the model sees a clean result instead of a
        # raw Python traceback.
        for attempt in (0, 1):
            manager = await self._get_mcp_manager()
            try:
                result = await asyncio.wait_for(
                    manager.execute(server_name=server, tool_name=tool, arguments=arguments or {}),
                    timeout=self.cfg.tool_timeout_s,
                )
                return _format_mcp_result(result)
            except asyncio.TimeoutError:
                return f'Error: {server}/{tool} timed out after {self.cfg.tool_timeout_s}s.'
            except Exception as e:
                # ClosedResourceError lives in anyio; importing top-level
                # would couple this module to anyio. Match by class name to
                # also catch wrapped variants.
                if attempt == 0 and type(e).__name__ == 'ClosedResourceError':
                    logger.warning(
                        f'_mcp_call({server}/{tool}): MCP session closed mid-RPC; '
                        f'rebuilding manager and retrying once.')
                    self._mcp_manager = None
                    continue
                raise


def _format_mcp_result(result) -> str:
    """Best-effort: turn the MCP tool result into a string observation."""
    if result is None:
        return ''
    if isinstance(result, str):
        return result
    # mcp.types.CallToolResult has .content (list of TextContent)
    content = getattr(result, 'content', None)
    if content is not None:
        parts: List[str] = []
        for item in content:
            text = getattr(item, 'text', None)
            if text is not None:
                parts.append(text)
            else:
                parts.append(str(item))
        return '\n'.join(parts)
    structured = getattr(result, 'structured_content', None) or getattr(result, 'structuredContent', None)
    if structured is not None:
        try:
            return json.dumps(structured, ensure_ascii=False)
        except Exception:
            pass
    try:
        return json.dumps(result, ensure_ascii=False, default=str)
    except Exception:
        return str(result)


def _strip_prefix_in_response(raw: str, prefix: str) -> str:
    """Strip `prefix` from path-shaped fields the file_manager echoes back.

    The MCP server returns JSON strings like:
      - {"status":"success","message":"...","file_path":"<prefix>foo/SKILL.md"}
      - {"error":"File not found: <prefix>foo/SKILL.md"}
    We try to parse + rewrite; on parse failure (e.g. read_file's plain
    line-numbered text) fall back to a literal string replace, which is
    safe because the prefix is a uuid4 hex.
    """
    if not isinstance(raw, str) or not prefix:
        return raw
    try:
        obj = json.loads(raw)
    except (ValueError, TypeError):
        return raw.replace(prefix, '')
    if isinstance(obj, dict):
        for k in ('file_path', 'path'):
            if isinstance(obj.get(k), str):
                obj[k] = _strip_prefix(obj[k], prefix)
        if isinstance(obj.get('error'), str):
            obj['error'] = obj['error'].replace(prefix, '')
        if isinstance(obj.get('message'), str):
            obj['message'] = obj['message'].replace(prefix, '')
    return json.dumps(obj, ensure_ascii=False)


def _filter_skill_search_response(raw: str, prefix: str, top_n: int) -> str:
    """Keep only this pair's results; strip prefix from path-shaped fields."""
    if not isinstance(raw, str) or not prefix:
        return raw
    try:
        obj = json.loads(raw)
    except (ValueError, TypeError):
        return raw
    if not isinstance(obj, dict):
        return raw
    results = obj.get('results') or []
    kept: List[Dict[str, Any]] = []
    for r in results:
        if not isinstance(r, dict):
            continue
        dirname = r.get('directory_name') or ''
        if not dirname.startswith(prefix):
            continue
        r['directory_name'] = dirname[len(prefix):]
        if isinstance(r.get('path'), str):
            r['path'] = _strip_prefix(r['path'], prefix)
        if isinstance(r.get('skill_md_path'), str):
            r['skill_md_path'] = _strip_prefix(r['skill_md_path'], prefix)
        if isinstance(r.get('code_paths'), list):
            r['code_paths'] = [_strip_prefix(p, prefix) if isinstance(p, str) else p
                               for p in r['code_paths']]
        kept.append(r)
    obj['results'] = kept[:top_n]
    obj['filtered_count'] = len(kept)
    obj['total_skills'] = len(kept)
    return json.dumps(obj, ensure_ascii=False)


_BROKER: Optional[ToolBroker] = None


def get_broker() -> ToolBroker:
    global _BROKER
    if _BROKER is None:
        _BROKER = ToolBroker()
    return _BROKER
