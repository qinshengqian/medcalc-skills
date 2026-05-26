#!/usr/bin/env bash
# 27B trainer paired with launch_rollout_server_qwen35_27b.sh.
# Same server-mode setup as the 0.8B variant — see that script's header for the
# rationale (vLLM 0.17 colocate is broken; SAGE rollout runs entirely on the
# server; --vllm_server_pass_dataset is mandatory).
#
# WARNING: tuner_type=full + zero3 on 4×80GB for 27B is on the edge of OOM.
# If it fails, fallback options:
#   - switch to LoRA: --tuner_type lora --lora_rank 16 --lora_alpha 32
#   - enable cpu_offload in deepspeed config
#   - reduce SP_SIZE / MAX_MODEL_LEN
set -euo pipefail

PROJ="${PROJ:-${PROJ_ROOT}}"
PLUGIN_DIR="${PROJ}/main/src/ms-swift/plugins/medcalc_sage"
DATA_DIR="${PROJ}/main/data/medcalc_sage"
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

OUTPUT_DIR="${OUTPUT_DIR:-${PROJ}/main/outputs/medcalc_sage_qwen35_27b_server}"
export OUTPUT_DIR
export MEDCALC_SAGE_LOG_DIR="${MEDCALC_SAGE_LOG_DIR:-${OUTPUT_DIR}/sage_rollouts}"
mkdir -p "${OUTPUT_DIR}" "${MEDCALC_SAGE_LOG_DIR}" "${SKILLS_ROOT}"

MODEL_PATH="${MODEL_PATH:-<SFT_MODEL_27B_PATH>}"

GPUS="${GPUS:-4,5,6,7}"
NPROC="${NPROC_PER_NODE:-4}"

SERVER_HOST="${SERVER_HOST:-127.0.0.1}"
SERVER_PORT="${SERVER_PORT:-8766}"

SP_SIZE="${SP_SIZE:-4}"
MAX_MODEL_LEN="${MAX_MODEL_LEN:-65536}"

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
