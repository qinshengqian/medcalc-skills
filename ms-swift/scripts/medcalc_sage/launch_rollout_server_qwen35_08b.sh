#!/usr/bin/env bash
# -----------------------------------------------------------------------------
# Standalone vLLM rollout server for medcalc_sage GRPO (server mode).
#
# Why server mode (vs colocate):
#   vLLM 0.17 AsyncLLMEngine with `distributed_executor_backend=external_launcher`
#   spawns its EngineCore as a multiprocessing subprocess (vllm/v1/engine/
#   core_client.py:86 — async+inproc raises NotImplementedError). The subprocess
#   inherits torchrun's RANK / MASTER_ADDR / MASTER_PORT and then tries to
#   `init_distributed_environment(world_size=TP, rank=env.RANK, env://)`. With
#   torchrun's RANK=0..7 mismatching vLLM's TP world_size, init_world_group
#   asserts (parallel_state.py:350: `self_cpu_group is not None`).
#
#   Server mode avoids this entirely: the rollout server runs as its own
#   process tree (no torchrun env), so AsyncLLMEngine + multi_turn scheduler
#   work as designed. The trainer talks to it over HTTP/NCCL via VLLMClient.
#
# Trade-off: no `sleep_level` GPU sharing — the server-allocated GPUs hold
#   vLLM weights/KV cache for the entire training run. Plan capacity
#   accordingly. For this test, Qwen3.5-0.8B fits on a single GPU.
#
# Usage:
#   # Start server (in one shell), then start trainer (in another):
#   bash launch_rollout_server_qwen35_08b.sh
#   bash launch_train_qwen35_08b_server.sh
# -----------------------------------------------------------------------------
set -euo pipefail

PROJ="${PROJ:-${PROJ_ROOT}}"
PLUGIN_DIR="${PROJ}/main/src/ms-swift/plugins/medcalc_sage"
# medmcp_root now points at the unified mcp_server_agent layout that ships
# file_manager / skill_search / bash on top of the original 3 servers.
MEDMCP_ROOT="${MEDCALC_SAGE_MEDMCP_ROOT:-${PROJ}/main/src/medcalc/mcp_server_agent}"
# RL writes the persistent skill library to skills_rl/ (cold-start empty),
# leaving the existing skills/ library untouched. Both SKILLS_ROOT_PATH (read
# by the file_manager / skill_search / bash MCP servers) and
# MEDCALC_SAGE_SKILLS_ROOT (read by the plugin config) point here.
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

# GPU allocation: dedicated to the server. Default = half of an 8-card box.
SERVER_GPUS="${SERVER_GPUS:-0,1,2,3}"
TP_SIZE="${TP_SIZE:-4}"
DP_SIZE="${DP_SIZE:-1}"

# Network
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8766}"

# vLLM knobs (no sleep_level — server holds GPU mem permanently)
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
