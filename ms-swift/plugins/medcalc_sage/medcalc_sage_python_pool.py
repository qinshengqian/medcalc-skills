"""Persistent Python REPL processes, one per pair.

We can't use the existing `python_executor` MCP server because it spawns a
fresh subprocess per call — Skill functions injected at the start of phase-1
would be wiped between turns. Instead we drive a long-lived `python -i`
subprocess via stdin/stdout with a sentinel-based protocol.
"""

from __future__ import annotations

import asyncio
import os
import sys
import textwrap
import uuid
from typing import Dict, Optional


_BOOTSTRAP = textwrap.dedent('''
    import sys, io, traceback, json, contextlib
    _MEDCALC_SAGE_OUT = sys.stdout
    def __medcalc_sage_run__(__src, __sentinel):
        buf = io.StringIO()
        ok = True
        try:
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                exec(compile(__src, "<medcalc_sage>", "exec"), globals())
        except SystemExit:
            pass
        except BaseException:
            ok = False
            traceback.print_exc(file=buf)
        payload = {"ok": ok, "output": buf.getvalue()}
        _MEDCALC_SAGE_OUT.write("\\n" + __sentinel + " " + json.dumps(payload) + "\\n")
        _MEDCALC_SAGE_OUT.flush()
''').strip() + '\n'


class PythonExecutor:
    """One persistent `python -u -i` subprocess.

    Communication: we write a wrapper call to stdin, then read stdout lines
    until we see the sentinel marker. The sentinel is per-call to avoid
    spurious matches in user output.
    """

    def __init__(self, python_executable: str = sys.executable, default_timeout: float = 30.0):
        self.python_executable = python_executable
        self.default_timeout = default_timeout
        self.proc: Optional[asyncio.subprocess.Process] = None
        self._lock = asyncio.Lock()
        self._closed = False

    async def start(self):
        if self.proc is not None:
            return
        env = os.environ.copy()
        env.setdefault('PYTHONUNBUFFERED', '1')
        self.proc = await asyncio.create_subprocess_exec(
            self.python_executable, '-u', '-i', '-q',
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
            env=env,
        )
        # Install the bootstrap helper.
        await self._send(_BOOTSTRAP, wait_sentinel=False)
        # Drain any banner output (the `-q` flag suppresses the Python banner;
        # but sys.ps1/ps2 may still print). Send a no-op to stabilize.
        try:
            await asyncio.wait_for(self._readline_nonblocking(0.2), timeout=0.5)
        except asyncio.TimeoutError:
            pass

    async def _readline_nonblocking(self, timeout: float):
        # Best-effort drain; ignore content.
        try:
            await asyncio.wait_for(self.proc.stdout.readline(), timeout=timeout)
        except asyncio.TimeoutError:
            return

    async def _send(self, src: str, wait_sentinel: bool = False, timeout: Optional[float] = None) -> Optional[Dict]:
        assert self.proc is not None
        if not src.endswith('\n'):
            src = src + '\n'
        if not wait_sentinel:
            self.proc.stdin.write(src.encode())
            await self.proc.stdin.drain()
            return None
        sentinel = f'__MS_{uuid.uuid4().hex}__'
        # Wrap source for sentinel-bracketed exec.
        wrapped = f'__medcalc_sage_run__({src!r}, {sentinel!r})\n'
        self.proc.stdin.write(wrapped.encode())
        await self.proc.stdin.drain()

        timeout = timeout if timeout is not None else self.default_timeout
        deadline = asyncio.get_event_loop().time() + timeout
        captured: list = []
        while True:
            remaining = deadline - asyncio.get_event_loop().time()
            if remaining <= 0:
                # Kill and restart — REPL may be in a bad state.
                await self._restart()
                return {'ok': False, 'output': f'Error: Execution timed out (limit: {timeout}s).'}
            try:
                line = await asyncio.wait_for(self.proc.stdout.readline(), timeout=remaining)
            except asyncio.TimeoutError:
                await self._restart()
                return {'ok': False, 'output': f'Error: Execution timed out (limit: {timeout}s).'}
            if not line:
                # EOF — process died.
                await self._restart()
                return {'ok': False, 'output': 'Error: Python REPL exited unexpectedly.'}
            text = line.decode(errors='replace')
            stripped = text.strip()
            if stripped.startswith(sentinel + ' '):
                import json
                try:
                    return json.loads(stripped[len(sentinel) + 1:])
                except Exception:
                    return {'ok': False, 'output': ''.join(captured) + '\n[sentinel parse error]'}
            captured.append(text)

    async def _restart(self):
        await self.close()
        self._closed = False
        await self.start()

    async def run(self, code: str, timeout: Optional[float] = None) -> str:
        """Execute `code` and return a single string suitable as observation text."""
        async with self._lock:
            if self.proc is None:
                await self.start()
            result = await self._send(code, wait_sentinel=True, timeout=timeout)
        out = (result or {}).get('output', '')
        if not result or result.get('ok', True) is False and not out.strip():
            return 'Code executed (no output, error).'
        if not out.strip():
            return 'Code executed successfully (no output).'
        return out.rstrip()

    async def close(self):
        if self.proc is None or self._closed:
            return
        self._closed = True
        try:
            self.proc.kill()
        except ProcessLookupError:
            pass
        try:
            await asyncio.wait_for(self.proc.wait(), timeout=5.0)
        except asyncio.TimeoutError:
            pass
        self.proc = None


class PythonExecutorPool:
    """Maps pair_id -> PythonExecutor. Lazily creates on first access."""

    def __init__(self, python_executable: str = sys.executable, default_timeout: float = 30.0):
        self.python_executable = python_executable
        self.default_timeout = default_timeout
        self._executors: Dict[str, PythonExecutor] = {}
        self._lock = asyncio.Lock()

    async def get(self, pair_id: str) -> PythonExecutor:
        async with self._lock:
            ex = self._executors.get(pair_id)
            if ex is None:
                ex = PythonExecutor(self.python_executable, self.default_timeout)
                self._executors[pair_id] = ex
        if ex.proc is None:
            await ex.start()
        return ex

    async def release(self, pair_id: str):
        async with self._lock:
            ex = self._executors.pop(pair_id, None)
        if ex is not None:
            await ex.close()

    async def shutdown(self):
        async with self._lock:
            execs = list(self._executors.values())
            self._executors.clear()
        for ex in execs:
            await ex.close()
