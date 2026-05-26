"""Cross-version compat shims required to run this plugin under our env.

Loaded as a side effect of `plugin.py` importing it (see plugin.py top), so it
takes effect in every ms-swift trainer worker that loads the plugin via
`--external_plugins`. Keeps env-level packages untouched and travels with the
project repo (no conda-env mutation needed).

Two shims:

1. transformers 5.x removed `PreTrainedTokenizerBase.all_special_tokens_extended`,
   but vLLM's `get_cached_tokenizer` (≥ 0.10) still reads it. Restore as a
   property aliased to `added_tokens_decoder.values()`.

2. transformers 5.5.4 ships a `qwen3_5_text` checkpoint conversion mapping
   `^model.language_model. -> model.` that strips the wrapper prefix when the
   inner text model is loaded standalone from a VL-saved checkpoint. The Qwen3.5
   VL container (`qwen3_5`) has no top-level mapping, but
   `get_model_conversion_mapping` recurses through submodules and *picks up*
   the inner `qwen3_5_text` mapping anyway. Applied to a wrapped checkpoint
   whose keys are already `model.language_model.X`, the rename produces
   `model.X` — which the wrapped model cannot find.

   Non-zero3 loading hides this via the smart fallback at
   `transformers/core_model_loading.py:1153` ("renamed key not in meta dict
   but original is → undo rename"). The zero3 path
   (`integrations/deepspeed.py:_load_state_dict_into_zero3_model`) has no such
   fallback, so every wrapped weight ends up MISSING.

   Fix: clear the `qwen3_5_text` (and `qwen3_5_moe_text`) mapping. Our
   checkpoint already uses the wrapped key names, so no conversion is needed
   for either the wrapped (`qwen3_5`) or standalone (`qwen3_5_text`) load.
"""

from __future__ import annotations


def _patch_tokenizer_special_tokens() -> None:
    try:
        from transformers.tokenization_utils_base import PreTrainedTokenizerBase
    except Exception:
        return
    if hasattr(PreTrainedTokenizerBase, 'all_special_tokens_extended'):
        return

    @property
    def _all_special_tokens_extended(self):
        added = getattr(self, 'added_tokens_decoder', None)
        if added:
            return list(added.values())
        return list(self.all_special_tokens)

    PreTrainedTokenizerBase.all_special_tokens_extended = _all_special_tokens_extended


def _clear_qwen35_inner_text_mapping() -> None:
    try:
        from transformers.conversion_mapping import register_checkpoint_conversion_mapping
    except Exception:
        return
    for inner in ('qwen3_5_text', 'qwen3_5_moe_text'):
        try:
            register_checkpoint_conversion_mapping(inner, [], overwrite=True)
        except Exception:
            pass


def _patch_vllm_engine_core_isolated_dist_env() -> None:
    """Give each AsyncLLM `EngineCore` subprocess its own isolated distributed
    init, so `external_launcher` works under torchrun + colocate.

    Background: ms-swift sets `distributed_executor_backend='external_launcher'`
    in colocate mode so that the *sync* `LLMEngine` reuses torchrun's distributed
    setup in-process. With `AsyncLLMEngine` v1, vLLM 0.17 always spawns
    `EngineCore` as a multiprocessing subprocess (see
    `vllm/v1/engine/core_client.py:86` — async+inproc raises NotImplementedError).
    The subprocess inherits torchrun env vars: `RANK=N (0..7)`, `WORLD_SIZE=8`,
    `MASTER_ADDR/PORT=<torchrun master>`.

    `ExecutorWithExternalLauncher._distributed_args` then returns
    `(env://, env.RANK, env.LOCAL_RANK)` and the subprocess calls
    `init_distributed_environment(parallel_config.world_size=TP, rank=env.RANK, env://)`.
    It connects to torchrun's master claiming e.g. `rank=3` of `world_size=2`
    (TP=2). `init_world_group([0,1], …)` then asserts because
    `torch.distributed.get_rank()=3 not in [0,1]`, leaving `self_cpu_group=None`
    (`vllm/distributed/parallel_state.py:350`).

    Why a runtime monkey-patch on `ExecutorWithExternalLauncher` does NOT work:
    vLLM forces `spawn` for worker processes when CUDA is initialized in the
    parent (`vllm/utils/system_utils.py:_maybe_force_spawn`), and spawn
    re-imports modules in the child — any class attribute we patched in the
    parent is lost.

    What does work: rewrite the env vars *in the parent* around `proc.start()`,
    because spawn's fork+exec inherits the parent's `os.environ` snapshot. We
    save the trainer's torchrun env, swap in a fresh isolated dist env for the
    child, spawn, then restore. Each EngineCore subprocess then sees:
       RANK=0, WORLD_SIZE=parallel_config.world_size, LOCAL_RANK=<parent's>,
       MASTER_ADDR=127.0.0.1, MASTER_PORT=<unique free port>
    and runs its own private process group decoupled from torchrun's.

    Caveat: only works for `tensor_parallel_size=1` (one engine per torchrun
    rank, no inter-engine TP coordination needed). For TP>1 the sibling
    EngineCores would need to share a single master and rendezvous as
    siblings — much bigger surgery. Keep TP_SIZE=1 in the launch script.
    """
    import os
    try:
        from vllm.v1.engine.utils import CoreEngineProcManager
        from vllm.utils.network_utils import get_open_port
    except Exception:
        return

    if getattr(CoreEngineProcManager, '_medcalc_sage_env_patched', False):
        return

    # Env vars torchrun / vLLM may set that confuse the subprocess if inherited.
    DIST_KEYS = (
        'RANK', 'LOCAL_RANK', 'WORLD_SIZE', 'LOCAL_WORLD_SIZE',
        'GROUP_RANK', 'ROLE_RANK', 'ROLE_NAME', 'OMP_NUM_THREADS',
        'MASTER_ADDR', 'MASTER_PORT',
        'TORCHELASTIC_USE_AGENT_STORE', 'TORCHELASTIC_RESTART_COUNT',
        'TORCHELASTIC_MAX_RESTARTS', 'TORCHELASTIC_RUN_ID',
        'TORCHELASTIC_ERROR_FILE', 'TORCH_NCCL_ASYNC_ERROR_HANDLING',
    )

    original_init = CoreEngineProcManager.__init__

    def patched_init(self, target_fn, local_engine_count, start_index,
                     local_start_index, vllm_config, *args, **kwargs):
        # vllm_config may be passed positional or keyword. We took it positional.
        parallel_world = vllm_config.parallel_config.world_size
        # Defensive: only intervene when we detect a torchrun-style env that
        # would conflict with vLLM's TP world (e.g. WORLD_SIZE=8 vs TP=2). In
        # plain server mode (`swift rollout` standalone, no torchrun) the env
        # already lacks these vars and we leave the original behaviour alone.
        env_world_str = os.environ.get('WORLD_SIZE')
        try:
            env_world = int(env_world_str) if env_world_str is not None else 0
        except ValueError:
            env_world = 0
        if env_world == 0 or env_world == parallel_world:
            return original_init(self, target_fn, local_engine_count,
                                 start_index, local_start_index, vllm_config,
                                 *args, **kwargs)
        # Snapshot parent's env so we can restore after spawn.
        saved = {k: os.environ.pop(k) for k in DIST_KEYS if k in os.environ}
        # Reuse parent's LOCAL_RANK so subprocess pins to the same GPU as us.
        parent_local_rank = saved.get('LOCAL_RANK', '0')
        free_port = get_open_port()
        os.environ['RANK'] = '0'
        os.environ['LOCAL_RANK'] = parent_local_rank
        os.environ['WORLD_SIZE'] = str(parallel_world)
        os.environ['LOCAL_WORLD_SIZE'] = str(parallel_world)
        os.environ['MASTER_ADDR'] = '127.0.0.1'
        os.environ['MASTER_PORT'] = str(free_port)
        try:
            original_init(self, target_fn, local_engine_count, start_index,
                          local_start_index, vllm_config, *args, **kwargs)
        finally:
            # Restore parent's torchrun env so the trainer keeps working.
            for k in ('RANK', 'LOCAL_RANK', 'WORLD_SIZE', 'LOCAL_WORLD_SIZE',
                      'MASTER_ADDR', 'MASTER_PORT'):
                os.environ.pop(k, None)
            for k, v in saved.items():
                os.environ[k] = v

    CoreEngineProcManager.__init__ = patched_init
    CoreEngineProcManager._medcalc_sage_env_patched = True


_patch_tokenizer_special_tokens()
_clear_qwen35_inner_text_mapping()
_patch_vllm_engine_core_isolated_dist_env()
