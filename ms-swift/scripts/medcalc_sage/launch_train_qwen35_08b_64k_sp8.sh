#!/usr/bin/env bash
# -----------------------------------------------------------------------------
# Test script: run medcalc_sage GRPO with the patched custom-run() colocate path
# on a small Qwen3.5-0.8B model at 64k context using max sequence parallel.
#
# Setup tested for:
#   - Patched rollout_mixin.py (custom run() routing in colocate mode)
#   - 8 GPUs, single node
#   - --sequence_parallel_size 8  (ms-swift auto: ulysses=2, ring=4 for KV=2)
#   - 64k context window via vLLM + flash-attn + padding-free
#
# Caveat: Qwen3.5 has hybrid linear/full attention. SP only accelerates the
# 6 full-attention layers; the 18 linear-attention layers run full sequence
# length on every rank. Memory should still fit for 0.8B at 64k.
# -----------------------------------------------------------------------------
set -euo pipefail

PROJ="${PROJ:-${PROJ_ROOT}}"
PLUGIN_DIR="${PROJ}/main/src/ms-swift/plugins/medcalc_sage"
DATA_DIR="${PROJ}/main/data/medcalc_sage"
MEDMCP_ROOT="${MEDCALC_SAGE_MEDMCP_ROOT:-${PROJ}/medmcp/codes}"

export PYTHONPATH="${MEDMCP_ROOT}/step02_mcp_server_agent:${MEDMCP_ROOT}/step04_evaluation+experiment:${PYTHONPATH:-}"
export MEDCALC_SAGE_MEDMCP_ROOT="${MEDMCP_ROOT}"
export MEDCALC_SAGE_JUDGE_URL="${MEDCALC_SAGE_JUDGE_URL:-<MODEL_BASE_URL>"
export MEDCALC_SAGE_JUDGE_MODEL="${MEDCALC_SAGE_JUDGE_MODEL:-deepseek-v3-ep}"
export MEDCALC_SAGE_THRESHOLD="${MEDCALC_SAGE_THRESHOLD:-0.8}"
export MEDCALC_SAGE_BONUS="${MEDCALC_SAGE_BONUS:-1.0}"
export MEDCALC_SAGE_JUDGE_CONCURRENCY="${MEDCALC_SAGE_JUDGE_CONCURRENCY:-32}"

OUTPUT_DIR="${OUTPUT_DIR:-${PROJ}/main/outputs/medcalc_sage_qwen35_08b_64k_test}"
export OUTPUT_DIR
export MEDCALC_SAGE_LOG_DIR="${MEDCALC_SAGE_LOG_DIR:-${OUTPUT_DIR}/sage_rollouts}"
mkdir -p "${OUTPUT_DIR}" "${MEDCALC_SAGE_LOG_DIR}"

MODEL_PATH="${MODEL_PATH:-<BASE_MODEL_08B_PATH>}"
GPUS="${GPUS:-0,1,2,3,4,5,6,7}"
NPROC="${NPROC_PER_NODE:-8}"

# vLLM rollout (colocate; uses async engine so the patched custom-run() path
# can drive scheduler.async_infer → MedcalcSageScheduler.run()).
TP_SIZE="${TP_SIZE:-2}"
GPU_UTIL="${GPU_UTIL:-0.40}"            # Leave more HBM for 64k SP activations
MAX_MODEL_LEN="${MAX_MODEL_LEN:-65536}"
MAX_TURNS="${MAX_TURNS:-8}"
SLEEP_LEVEL="${SLEEP_LEVEL:-1}"

# Sequence parallel (training-side). 8 cards: ulysses=gcd(KV,8)=2, ring=4.
SP_SIZE="${SP_SIZE:-8}"

# Trainer batching — small for the test run. SP=8 means DP=1, so every step
# sees per_device_train_batch_size prompts (across the SP group).
PER_DEV_BS="${PER_DEV_BS:-1}"
GRAD_ACC="${GRAD_ACC:-1}"
# trl GRPO requires (per_device_bs * world_size * steps_per_generation) % num_generations == 0.
# With per_device_bs=1, world_size=8, num_generations=5 → steps_per_generation must be a multiple of 5.
STEPS_PER_GEN="${STEPS_PER_GEN:-5}"
NUM_GEN="${NUM_GEN:-5}"                  # custom run() emits 2 per call → 10 trajectories/prompt
LR="${LR:-5e-7}"
# Per-call sampling cap. vLLM auto-clamps this to (max_model_len - prompt_len),
# so setting it equal to MAX_MODEL_LEN means "use whatever's left in the 64k window".
# The total-trajectory ceiling is enforced by MAX_MODEL_LEN itself.
MAX_COMPLETION="${MAX_COMPLETION:-${MAX_MODEL_LEN}}"
EPOCHS="${EPOCHS:-1}"
MAX_STEPS="${MAX_STEPS:-20}"             # short test; remove or raise for full run

CUDA_VISIBLE_DEVICES="${GPUS}" NPROC_PER_NODE="${NPROC}" \
swift rlhf \
    --rlhf_type grpo --tuner_type full \
    --model "${MODEL_PATH}" \
    --external_plugins "${PLUGIN_DIR}/plugin.py" \
    --reward_funcs medcalc_sage_reward \
    --multi_turn_scheduler medcalc_sage \
    --max_turns "${MAX_TURNS}" \
    --loss_scale default \
    --use_vllm true \
    --vllm_mode colocate \
    --vllm_use_async_engine true \
    --vllm_tensor_parallel_size "${TP_SIZE}" \
    --vllm_gpu_memory_utilization "${GPU_UTIL}" \
    --vllm_max_model_len "${MAX_MODEL_LEN}" \
    --sleep_level "${SLEEP_LEVEL}" \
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
    --report_to tensorboard
