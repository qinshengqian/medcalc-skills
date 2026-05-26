"""Environment-driven configuration for the medcalc_sage plugin.

All knobs are env-vars so the same plugin file works for both rollout server
and trainer launches without YAML coupling. A YAML loader is provided as a
convenience that simply pre-populates the env vars.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


def _env(name: str, default: Optional[str] = None) -> Optional[str]:
    v = os.environ.get(name)
    return v if v not in (None, '') else default


def _env_int(name: str, default: int) -> int:
    v = _env(name)
    return int(v) if v is not None else default


def _env_float(name: str, default: float) -> float:
    v = _env(name)
    return float(v) if v is not None else default


def _env_bool(name: str, default: bool) -> bool:
    v = _env(name)
    if v is None:
        return default
    return v.lower() in ('1', 'true', 'yes', 'y', 'on')


@dataclass
class MedcalcSageConfig:
    # MCP / tool server. Defaults point at the new mcp_server_agent layout
    # (file_manager / skill_search / bash + the original 3 servers) and the
    # RL-only skills root so the model accumulates skills from zero without
    # touching the pre-existing main/src/skills/ library.
    mcp_config_path: str = field(default_factory=lambda: _env(
        'MEDCALC_SAGE_MCP_CONFIG',
        '${PROJ_ROOT}/'
        'main/src/medcalc/mcp_server_agent/mymcp/servers_config_rl.json'))
    medmcp_root: str = field(default_factory=lambda: _env(
        'MEDCALC_SAGE_MEDMCP_ROOT',
        '${PROJ_ROOT}/'
        'main/src/medcalc/mcp_server_agent'))
    skills_root_path: str = field(default_factory=lambda: _env(
        'MEDCALC_SAGE_SKILLS_ROOT',
        '${PROJ_ROOT}/'
        'main/src/skills_rl'))
    pg_concurrency: int = field(default_factory=lambda: _env_int('MEDCALC_SAGE_PG_CONCURRENCY', 64))
    google_concurrency: int = field(default_factory=lambda: _env_int('MEDCALC_SAGE_GOOGLE_CONCURRENCY', 16))
    file_manager_concurrency: int = field(
        default_factory=lambda: _env_int('MEDCALC_SAGE_FM_CONCURRENCY', 32))
    skill_search_concurrency: int = field(
        default_factory=lambda: _env_int('MEDCALC_SAGE_SKILL_SEARCH_CONCURRENCY', 32))
    bash_concurrency: int = field(default_factory=lambda: _env_int('MEDCALC_SAGE_BASH_CONCURRENCY', 8))
    tool_timeout_s: float = field(default_factory=lambda: _env_float('MEDCALC_SAGE_TOOL_TIMEOUT', 60.0))
    obs_truncate_chars: int = field(default_factory=lambda: _env_int('MEDCALC_SAGE_OBS_TRUNCATE', 4096))

    # Python REPL pool
    python_timeout_s: float = field(default_factory=lambda: _env_float('MEDCALC_SAGE_PY_TIMEOUT', 30.0))
    python_executable: str = field(default_factory=lambda: _env('MEDCALC_SAGE_PYTHON', os.sys.executable))

    # Judge
    judge_url: str = field(default_factory=lambda: _env(
        'MEDCALC_SAGE_JUDGE_URL', '<MODEL_BASE_URL>'))
    judge_model: str = field(default_factory=lambda: _env(
        'MEDCALC_SAGE_JUDGE_MODEL', 'deepseek-v3-ep'))
    judge_api_key: str = field(default_factory=lambda: _env('MEDCALC_SAGE_JUDGE_API_KEY', ''))
    # think_switch passed to MyOpenAILLM:
    #   -1 = force enable_thinking=false (Qwen3.x safe; non-Qwen no-op)
    #    0 = use server default
    #    1 = force enable_thinking=true (verbose, more tokens, more latency)
    judge_think_switch: int = field(
        default_factory=lambda: _env_int('MEDCALC_SAGE_JUDGE_THINK_SWITCH', -1))
    judge_concurrency: int = field(default_factory=lambda: _env_int('MEDCALC_SAGE_JUDGE_CONCURRENCY', 32))
    judge_cache_size: int = field(default_factory=lambda: _env_int('MEDCALC_SAGE_JUDGE_CACHE', 2048))
    # Outer retries around the whole judge_phase pipeline. The inner LLM client
    # already retries transient HTTP errors (8x) and JSON-decode failures (10x);
    # this covers the case where the LLM responded but the chain of sub-calls
    # produced an empty / unparsable response after all inner retries — i.e.
    # JudgeUnavailable. Each attempt re-runs the whole _compute. Exponential
    # backoff between attempts: 0.5s, 1.0s, 2.0s.
    judge_retries: int = field(default_factory=lambda: _env_int('MEDCALC_SAGE_JUDGE_RETRIES', 3))

    # Reward composition.
    # `threshold` is the quality floor below which the SAGE bonus is zero;
    # above it the bonus scales linearly with task_reward up to `bonus` at
    # task_reward=1.0. Soft formulation replaced the old binary cliff
    # (bonus ∈ {0, bonus}) which dominated reward variance — see
    # medcalc_sage_reward.py for the formula. With threshold=0.5, bonus=0.3
    # the total reward range is [0, 1.3] (vs old [0, 2.0] bimodal).
    threshold: float = field(default_factory=lambda: _env_float('MEDCALC_SAGE_THRESHOLD', 0.5))
    bonus: float = field(default_factory=lambda: _env_float('MEDCALC_SAGE_BONUS', 0.3))
    weight_calc_value: float = field(default_factory=lambda: _env_float('MEDCALC_SAGE_W_CALC_VAL', 0.4))
    weight_calc_selection: float = field(default_factory=lambda: _env_float('MEDCALC_SAGE_W_CALC_SEL', 0.3))
    weight_sql: float = field(default_factory=lambda: _env_float('MEDCALC_SAGE_W_SQL', 0.2))
    weight_process: float = field(default_factory=lambda: _env_float('MEDCALC_SAGE_W_PROCESS', 0.1))

    # Rollout
    max_turns_per_phase: int = field(default_factory=lambda: _env_int('MEDCALC_SAGE_MAX_TURNS', 12))

    # Logging
    log_dir: str = field(default_factory=lambda: _env(
        'MEDCALC_SAGE_LOG_DIR',
        os.path.join(os.environ.get('OUTPUT_DIR', './outputs'), 'sage_rollouts')))


_CONFIG: Optional[MedcalcSageConfig] = None


def get_config() -> MedcalcSageConfig:
    global _CONFIG
    if _CONFIG is None:
        _CONFIG = MedcalcSageConfig()
    return _CONFIG


def reset_config_for_test():
    global _CONFIG
    _CONFIG = None
