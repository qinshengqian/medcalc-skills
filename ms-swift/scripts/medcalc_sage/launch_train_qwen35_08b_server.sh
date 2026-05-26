#!/usr/bin/env bash
# -----------------------------------------------------------------------------
# Trainer for medcalc_sage GRPO using vLLM in *server* mode.
#
# Pairs with launch_rollout_server_qwen35_08b.sh: that script must already be
# running on SERVER_GPUS (default GPU 0) before you start this one. The trainer
# uses the remaining GPUs.
#
# Why server mode: see header of launch_rollout_server_qwen35_08b.sh — vLLM
# 0.17 AsyncLLMEngine + colocate + external_launcher hits a fatal
# `self_cpu_group is not None` assertion. Server mode sidesteps it.
#
# Trade-off: GPU 0 is permanently held by the server (no `sleep_level`
# offload across train/infer phases). Trainer runs on GPUs 1..7.
#
# Multi-turn rollout note: with `vllm_mode=server` and the server having
# `multi_turn_scheduler=medcalc_sage` registered, ms-swift detects
# `enable_server_multi_turn=True` (rollout_mixin.py:155-169) and the *server*
# runs the SAGE two-phase pair rollout end-to-end. The trainer only sends
# prompts and receives flattened RolloutOutputs — no need to forward
# multi_turn_scheduler / max_turns from the trainer side.
#
# `--vllm_server_pass_dataset true` is required: without it, `inputs2requests`
# (rollout_mixin.py:1439-1459) leaves `data_dict` empty when sending requests
# over HTTP, and the SAGE scheduler on the server falls into
# `_emit_skip_outputs` because `subtask_files` is missing — the server then
# answers a 20-token placeholder prompt instead of the real per-subtask SAGE
# prompt. Setting the flag passes every non-metadata dataset column through
# as `data_dict` so the scheduler can read `scenario_name` / `subtask_files`.
# -----------------------------------------------------------------------------
set -euo pipefail

PROJ="${PROJ:-${PROJ_ROOT}}"
PLUGIN_DIR="${PROJ}/main/src/ms-swift/plugins/medcalc_sage"
DATA_DIR="${PROJ}/main/data/medcalc_sage"
# Mirror the server-side MCP env so the plugin loads consistently on the
# trainer (the trainer's own broker is not actually used in server mode,
# but the import still fires and reads env defaults).
MEDMCP_ROOT="${MEDCALC_SAGE_MEDMCP_ROOT:-${PROJ}/main/src/medcalc/mcp_server_agent}"
SKILLS_ROOT="${SKILLS_ROOT_PATH:-${PROJ}/main/src/skills_rl}"

export PYTHONPATH="${MEDMCP_ROOT}:${PYTHONPATH:-}"
export MEDCALC_SAGE_MEDMCP_ROOT="${MEDMCP_ROOT}"
export MEDCALC_SAGE_SKILLS_ROOT="${SKILLS_ROOT}"
export SKILLS_ROOT_PATH="${SKILLS_ROOT}"
export MEDCALC_SAGE_MCP_CONFIG="${MEDCALC_SAGE_MCP_CONFIG:-${MEDMCP_ROOT}/mymcp/servers_config_rl.json}"
export MEDCALC_SAGE_JUDGE_URL="${MEDCALC_SAGE_JUDGE_URL:-<MODEL_BASE_URL>"
export MEDCALC_SAGE_JUDGE_MODEL="${MEDCALC_SAGE_JUDGE_MODEL:-qwen3.5-35b-a3b}"
export MEDCALC_SAGE_JUDGE_API_KEY="${MEDCALC_SAGE_JUDGE_API_KEY:-}"
export MEDCALC_SAGE_THRESHOLD="${MEDCALC_SAGE_THRESHOLD:-0.8}"
export MEDCALC_SAGE_BONUS="${MEDCALC_SAGE_BONUS:-1.0}"
export MEDCALC_SAGE_JUDGE_CONCURRENCY="${MEDCALC_SAGE_JUDGE_CONCURRENCY:-32}"

OUTPUT_DIR="${OUTPUT_DIR:-${PROJ}/main/outputs/medcalc_sage_qwen35_08b_server}"
export OUTPUT_DIR
export MEDCALC_SAGE_LOG_DIR="${MEDCALC_SAGE_LOG_DIR:-${OUTPUT_DIR}/sage_rollouts}"
mkdir -p "${OUTPUT_DIR}" "${MEDCALC_SAGE_LOG_DIR}" "${SKILLS_ROOT}"

MODEL_PATH="${MODEL_PATH:-<BASE_MODEL_08B_PATH>}"

# GPU allocation: trainer on GPUs not held by the server. Default = the other
# half of an 8-card box (server gets 0..3, trainer gets 4..7). Override both
# scripts together if you change SERVER_GPUS.
GPUS="${GPUS:-4,5,6,7}"
NPROC="${NPROC_PER_NODE:-4}"

# Server connection
SERVER_HOST="${SERVER_HOST:-127.0.0.1}"
SERVER_PORT="${SERVER_PORT:-8766}"

# Sequence parallel: NPROC=4 → SP=4 with KV=2 gives ulysses=gcd(2,4)=2,
# ring=2 (clean split, both halves of SP work).
SP_SIZE="${SP_SIZE:-4}"
MAX_MODEL_LEN="${MAX_MODEL_LEN:-65536}"

# GRPO batching — per_device_bs=1 × world=4 × steps_per_gen=5 = 20 → divisible
# by num_generations=5. Custom run() emits 2 RolloutOutputs per call, so each
# step actually sees 2× num_generations trajectories per prompt.
PER_DEV_BS="${PER_DEV_BS:-1}"
GRAD_ACC="${GRAD_ACC:-1}"
STEPS_PER_GEN="${STEPS_PER_GEN:-5}"
NUM_GEN="${NUM_GEN:-5}"
LR="${LR:-5e-7}"
MAX_COMPLETION="${MAX_COMPLETION:-${MAX_MODEL_LEN}}"
EPOCHS="${EPOCHS:-1}"
MAX_STEPS="${MAX_STEPS:-20}"

CUDA_VISIBLE_DEVICES="${GPUS}" NPROC_PER_NODE="${NPROC}" \
swift rlhf \
    --rlhf_type grpo --tuner_type full \
    --model "${MODEL_PATH}" \
    --external_plugins "${PLUGIN_DIR}/plugin.py" \
    --reward_funcs medcalc_sage_reward \
    --loss_scale default \
    --use_vllm true \
    --vllm_mode server \
    --vllm_server_host "${SERVER_HOST}" \
    --vllm_server_port "${SERVER_PORT}" \
    --vllm_server_pass_dataset true \
    --vllm_max_model_len "${MAX_MODEL_LEN}" \
    --dataset "${DATA_DIR}/train.jsonl" \
    --val_dataset "${DATA_DIR}/dev.jsonl" \
    --split_dataset_ratio 0 \
    --max_length "${MAX_MODEL_LEN}" \
    --max_completion_length "${MAX_COMPLETION}" \
    --num_train_epochs "${EPOCHS}" \
    --max_steps "${MAX_STEPS}" \
    --per_device_train_batch_size "${PER_DEV_BS}" \
    --per_device_eval_batch_size "${NUM_GEN}" \
    --gradient_accumulation_steps "${GRAD_ACC}" \
    --steps_per_generation "${STEPS_PER_GEN}" \
    --num_generations "${NUM_GEN}" \
    --learning_rate "${LR}" \
    --temperature 1.0 --top_p 0.95 \
    --deepspeed zero3 \
    --gradient_checkpointing_kwargs '{"use_reentrant": false}' \
    --attn_impl flash_attn \
    --padding_free true \
    --sequence_parallel_size "${SP_SIZE}" \
    --dataloader_drop_last true \
    --logging_steps 1 --save_steps 50 --save_total_limit 2 \
    --output_dir "${OUTPUT_DIR}" \
    --log_completions true --num_iterations 1 \
    --report_to tensorboard \
    2>&1 | tee "${OUTPUT_DIR}/console.log"
