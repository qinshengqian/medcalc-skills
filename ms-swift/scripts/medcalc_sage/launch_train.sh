#!/usr/bin/env bash
# GRPO trainer for medcalc_sage — colocate mode (vLLM lives in the trainer
# process; no separate rollout server). Single-process, single launch.
#
# All 8 GPUs run both fwd/bwd (zero3) and rollout. vLLM uses
# tensor_parallel_size for inference inside the same process; weights are
# offloaded between train/infer phases via `--sleep_level 1`.
#
# Override anything via env vars before invoking. Example:
#   MODEL_PATH=Qwen/Qwen2.5-7B-Instruct \
#   GPUS=0,1,2,3,4,5,6,7 \
#   bash launch_train.sh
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

OUTPUT_DIR="${OUTPUT_DIR:-${PROJ}/main/outputs/medcalc_sage_run1}"
export OUTPUT_DIR
export MEDCALC_SAGE_LOG_DIR="${MEDCALC_SAGE_LOG_DIR:-${OUTPUT_DIR}/sage_rollouts}"
mkdir -p "${OUTPUT_DIR}" "${MEDCALC_SAGE_LOG_DIR}"

MODEL_PATH="${MODEL_PATH:-Qwen/Qwen2.5-7B-Instruct}"
GPUS="${GPUS:-0,1,2,3,4,5,6,7}"
NPROC="${NPROC_PER_NODE:-8}"

# vLLM (colocate) knobs
TP_SIZE="${TP_SIZE:-2}"                      # vLLM tensor-parallel within colocate
GPU_UTIL="${GPU_UTIL:-0.45}"                  # leave ~half of HBM for zero3 weights/grads
MAX_MODEL_LEN="${MAX_MODEL_LEN:-32768}"
MAX_TURNS="${MAX_TURNS:-12}"
SLEEP_LEVEL="${SLEEP_LEVEL:-1}"               # offload vLLM weights between train/infer

PER_DEV_BS="${PER_DEV_BS:-1}"
GRAD_ACC="${GRAD_ACC:-8}"
STEPS_PER_GEN="${STEPS_PER_GEN:-8}"
NUM_GEN="${NUM_GEN:-5}"
LR="${LR:-5e-7}"
MAX_COMPLETION="${MAX_COMPLETION:-16384}"
EPOCHS="${EPOCHS:-1}"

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
    --max_completion_length "${MAX_COMPLETION}" \
    --num_train_epochs "${EPOCHS}" \
    --per_device_train_batch_size "${PER_DEV_BS}" \
    --gradient_accumulation_steps "${GRAD_ACC}" \
    --steps_per_generation "${STEPS_PER_GEN}" \
    --num_generations "${NUM_GEN}" \
    --learning_rate "${LR}" \
    --temperature 1.0 --top_p 0.95 \
    --deepspeed zero3 \
    --gradient_checkpointing_kwargs '{"use_reentrant": false}' \
    --logging_steps 1 --save_steps 50 --save_total_limit 3 \
    --output_dir "${OUTPUT_DIR}" \
    --log_completions true --num_iterations 1 \
    --report_to tensorboard
