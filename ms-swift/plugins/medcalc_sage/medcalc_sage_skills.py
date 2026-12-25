"""Per-pair bookkeeping for SAGE rollouts.

Skills themselves live on disk under `SKILLS_ROOT_PATH` and are managed by
the model through the `file_manager` / `skill_search` MCP servers (see
`medcalc_sage_tools.ToolBroker`). What lives in this module is the
small per-pair state the scheduler needs for logging and bonus calc:
which skills the model created in this pair (so phase-1 use can be
counted) and the terminal-answer string the model emitted per phase
via `{thought, answer}` JSON.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional


def count_skill_uses(
    skill_names: Iterable[str],
    *,
    run_python_code: str = '',
    bash_commands: str = '',
) -> int:
    """SAGE heuristic: a skill counts as 'used' in this phase if its name
    appears in *either*:

      * a bash command — the distill prompt invokes skills as
        `python <skill_name>/scripts/main.py --patient_id <id>`, and the
        skill name is the first path segment;
      * a run_python REPL block, AND `def <name>` does NOT appear in that
        same block (i.e. the model called the skill rather than
        re-implementing it).

    Each skill name is counted at most once per phase.
    """
    n = 0
    for name in skill_names:
        if not name:
            continue
        used_in_bash = name in (bash_commands or '')
        used_in_python = (name in (run_python_code or '')
                          and ('def ' + name) not in (run_python_code or ''))
        if used_in_bash or used_in_python:
            n += 1
    return n


@dataclass
class PhaseResult:
    """Tracks the model's terminal answer for one phase.

    `final_answer` is the raw string from the assistant's terminal JSON
    `{"thought": ..., "answer": ...}` (matching distill's ReAct loop).
    """
    final_answer: Optional[str] = None
    error: Optional[str] = None


@dataclass
class PairState:
    pair_id: str
    scenario: str
    # Skill names created via `file_manager.create_file('<name>/SKILL.md', …)`
    # during this pair's lifetime. Populated by ToolBroker._run_file_manager
    # whenever the model writes a SKILL.md, and consumed by the scheduler
    # for phase-0 logging and the phase-1 bonus heuristic.
    created_skills: List[str] = field(default_factory=list)
    phase_results: Dict[int, PhaseResult] = field(default_factory=dict)
