#!/usr/bin/env bash
# 27B variant of launch_rollout_server_qwen35_08b.sh — same server-mode setup,
# only model + output dir change. See the 0.8B script header for why we use
# server mode (vLLM 0.17 AsyncLLMEngine + colocate is broken).
set -euo pipefail

PROJ="${PROJ:-${PROJ_ROOT}}"
PLUGIN_DIR="${PROJ}/main/src/ms-swift/plugins/medcalc_sage"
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

# GPU allocation: dedicated to the server. Half of an 8-card box.
SERVER_GPUS="${SERVER_GPUS:-0,1,2,3}"
TP_SIZE="${TP_SIZE:-4}"
DP_SIZE="${DP_SIZE:-1}"

HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8766}"

# 27B BF16 weights ~50GB → ~12.5GB per TP=4 shard. 0.85 util on 80GB cards
# leaves ~55GB/card for KV cache; plenty for max_model_len=65536.
GPU_UTIL="${GPU_UTIL:-0.85}"
MAX_MODEL_LEN="${MAX_MODEL_LEN:-65536}"
MAX_TURNS="${MAX_TURNS:-8}"

CUDA_VISIBLE_DEVICES="${SERVER_GPUS}" \
swift rollout \
    --model "${MODEL_PATH}" \
    --external_plugins "${PLUGIN_DIR}/plugin.py" \
    --multi_turn_scheduler medcalc_sage \
    --max_turns "${MAX_TURNS}" \
    --vllm_use_async_engine true \
    --vllm_tensor_parallel_size "${TP_SIZE}" \
    --vllm_data_parallel_size "${DP_SIZE}" \
    --vllm_gpu_memory_utilization "${GPU_UTIL}" \
    --vllm_max_model_len "${MAX_MODEL_LEN}" \
    --host "${HOST}" --port "${PORT}" \
    2>&1 | tee "${OUTPUT_DIR}/rollout_server.log"
