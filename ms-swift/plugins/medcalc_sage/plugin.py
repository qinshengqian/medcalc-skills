"""SAGE-for-medcalc external plugin entry point for ms-swift.

ms-swift's `--external_plugins` invokes this file with `runpy.run_path` style
loading. We expose registrations via `multi_turns` and `orms` registries.

Side effects on import:
  - Adds this plugin directory to sys.path so siblings can be imported as
    top-level `medcalc_sage_*` modules.
  - Adds medmcp source roots to sys.path so we can re-use MCPManager,
    Prompts, and MyOpenAILLM without copy-pasting.
  - Registers:
      multi_turns['medcalc_sage'] -> MedcalcSageScheduler
      orms['medcalc_sage_reward'] -> MedcalcSageReward
"""

import os
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
if str(_HERE) not in sys.path:
    sys.path.insert(0, str(_HERE))

_MEDMCP_ROOT = os.environ.get(
    'MEDCALC_SAGE_MEDMCP_ROOT',
    '${PROJ_ROOT}/medmcp/codes')
for sub in ('step02_mcp_server_agent', 'step04_evaluation+experiment'):
    p = os.path.join(_MEDMCP_ROOT, sub)
    if os.path.isdir(p) and p not in sys.path:
        sys.path.insert(0, p)

# Now plain top-level imports work — siblings live next to this file under
# unambiguous names that are unlikely to clash with anything else in the
# environment.
# Apply env compat shims (transformers 5.x ↔ vLLM 0.17 ↔ Qwen3.5) BEFORE any
# transformers/vllm imports. See _compat.py for the rationale.
import _compat  # noqa: E402,F401
import medcalc_sage_config as _cfg  # noqa: E402
import medcalc_sage_logging  # noqa: E402,F401
import medcalc_sage_prompts  # noqa: E402,F401
import medcalc_sage_skills  # noqa: E402,F401
import medcalc_sage_python_pool  # noqa: E402,F401
import medcalc_sage_tools  # noqa: E402,F401
import medcalc_sage_judge  # noqa: E402,F401
import medcalc_sage_dataset  # noqa: E402,F401
import medcalc_sage_reward as _reward_mod  # noqa: E402
import medcalc_sage_scheduler as _scheduler_mod  # noqa: E402

from swift.rewards import orms  # noqa: E402
from swift.rollout.multi_turn import multi_turns  # noqa: E402

# Initialize global config + logger so any subprocess sees the same paths.
_cfg.get_config()

orms['medcalc_sage_reward'] = _reward_mod.MedcalcSageReward
multi_turns['medcalc_sage'] = _scheduler_mod.MedcalcSageScheduler
