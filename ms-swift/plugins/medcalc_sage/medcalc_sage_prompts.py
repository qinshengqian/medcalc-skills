"""System + first-user prompts for SAGE rollouts.

Aligned 1:1 with the distillation pipeline (medcalc/distill_skills.py +
mcp_server_agent/agent/react_prompt.j2 + ReAct._build_first_user_message)
so the trainee model sees the same task framing it saw during SFT, with
the same SKILL.md / scripts/main.py contract.

Phase 0 and phase 1 share the same system prompt: "search the skill
library; if a hit, use it via bash; otherwise build + persist a new
skill, then answer". Phase 0 just happens to start with an empty
library. The reward function rewards skill creation in phase 0 and
skill reuse in phase 1.

Termination is now a JSON terminal message (`{"thought": ..., "answer": ...}`),
not a synthetic submit_final_answer tool call — also matching distill.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Dict, List, Optional

from jinja2 import Template

import medcalc_sage_config
import medcalc_sage_tools


_TEMPLATE_PATH_ENV = 'MEDCALC_SAGE_PROMPT_TEMPLATE'

_template: Optional[Template] = None
_rendered_system_prompt: Optional[str] = None
_render_lock = asyncio.Lock()


def _resolve_template_path() -> Path:
    """Locate react_prompt.j2 — env override wins, otherwise sit next to
    medmcp's agent module so distill and SAGE share a single source of
    truth."""
    override = os.environ.get(_TEMPLATE_PATH_ENV)
    if override:
        return Path(override)
    medmcp_root = os.environ.get('MEDCALC_SAGE_MEDMCP_ROOT')
    if not medmcp_root:
        raise RuntimeError(
            'MEDCALC_SAGE_MEDMCP_ROOT not set; cannot locate react_prompt.j2. '
            'Set it in the launch script or pass MEDCALC_SAGE_PROMPT_TEMPLATE.')
    return Path(medmcp_root) / 'agent' / 'react_prompt.j2'


def _load_template() -> Template:
    global _template
    if _template is None:
        path = _resolve_template_path()
        if not path.exists():
            raise FileNotFoundError(f'react_prompt.j2 not found at {path}')
        _template = Template(path.read_text(encoding='utf-8'))
    return _template


async def build_system_prompt() -> str:
    """Render the distill react_prompt.j2 with TOOLS_PROMPT pulled live
    from the running MCP servers. Cached for the process lifetime — the
    tool set doesn't change between rollouts."""
    global _rendered_system_prompt
    if _rendered_system_prompt is not None:
        return _rendered_system_prompt
    async with _render_lock:
        if _rendered_system_prompt is None:
            broker = medcalc_sage_tools.get_broker()
            tools_prompt = await broker.list_tools_str()
            template = _load_template()
            _rendered_system_prompt = template.render(TOOLS_PROMPT=tools_prompt)
    return _rendered_system_prompt


def build_user_prompt(subtask: Dict, calculator_name: str) -> str:
    """First user turn — matches the distill SFT format exactly:
    question + patient_id + previous calc results.

    The `calculator_name` arg is intentionally unused: the distill data
    never contained a `## Next Calculator Name` block, and including it
    here both leaks the GT to `calc_selection_acc` and shifts inputs
    out of the SFT distribution.
    """
    del calculator_name  # see docstring
    parts: List[str] = []
    question = (subtask.get('current_state_question')
                or subtask.get('fuzzy_description') or '').strip()
    parts.append(f'## Question\n\n{question}')

    patient_id = subtask.get('patient_id')
    if patient_id:
        parts.append(f'## Patient ID\n\n{patient_id}')

    prev = (subtask.get('previous_calc_results') or '').strip()
    if prev:
        parts.append(f'## Previous Calculation Results\n\n{prev}')

    return '\n\n'.join(parts)
