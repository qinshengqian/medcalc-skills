#!/usr/bin/env python
"""
Ray orchestrator for medcalc_sage GRPO 27B across 4 workers.

Layout (4 nodes x 8 H20):
  rollout-0  <NODE_IP>   8 GPU  (vLLM server, TP=2 DP=4)
  rollout-1  <NODE_IP>  8 GPU  (vLLM server, TP=2 DP=4)
  train-0    <NODE_IP>  8 GPU  (torchrun NODE_RANK=0, master)
  train-1    <NODE_IP>  8 GPU  (torchrun NODE_RANK=1)

Trainer reaches both rollout servers via list-typed --vllm_server_host/--vllm_server_port.
All four workers run inside `ms-swift` conda env at /root/anaconda3/envs/ms-swift.
"""
import os, shlex, signal, subprocess, sys, time, urllib.request
from typing import Dict, List, Optional
import ray

# Aggregate real-time log on the head node — tail -f this to follow.
HEAD_LOG = "${PROJ_ROOT}/main/src/ms-swift/scripts/medcalc_sage/run_27b_4worker.log"


class _Tee:
    def __init__(self, *streams): self._s = streams
    def write(self, d):
        for s in self._s:
            s.write(d); s.flush()
    def flush(self):
        for s in self._s: s.flush()
    def isatty(self): return False
    def fileno(self):
        # Ray's faulthandler.enable() needs a real fd; delegate to the first
        # stream that actually has one (the original stdout/stderr).
        for s in self._s:
            try: return s.fileno()
            except Exception: continue
        raise OSError("no underlying fileno")

# ============================================================================
# Topology
# ============================================================================
ROLLOUT_NODES = ["<NODE_IP>", "<NODE_IP>"]
TRAIN_NODES   = ["<NODE_IP>", "<NODE_IP>"]
ROLLOUT_PORT  = 8766
MASTER_PORT   = 29500

# ============================================================================
# Paths
# ============================================================================
PROJ        = "${PROJ_ROOT}"
MODEL_PATH  = "<MODEL_CHECKPOINT_PATH>"
PLUGIN_DIR  = f"{PROJ}/main/src/ms-swift/plugins/medcalc_sage"
DATA_DIR    = f"{PROJ}/main/data/medcalc_sage"
MEDMCP_ROOT = f"{PROJ}/main/src/medcalc/mcp_server_agent"
SKILLS_ROOT = f"{PROJ}/main/src/skills_rl"
OUTPUT_DIR  = f"{PROJ}/main/outputs/medcalc_sage_qwen35_27b_4worker"
LOG_DIR     = f"{OUTPUT_DIR}/sage_rollouts"

# ============================================================================
# medcalc_sage / judge
# ============================================================================
MCP_CONFIG          = f"{MEDMCP_ROOT}/mymcp/servers_config_rl.json"
JUDGE_URL           = "<MODEL_BASE_URL>"
JUDGE_MODEL         = "glm-5.1"
JUDGE_API_KEY       = ""
SAGE_THRESHOLD      = "0.5"
# Soft-bonus magnitude. Effective bonus =
#   SAGE_BONUS * max(0, (score - threshold) / (1 - threshold))
# Was 1.0 with a binary >=threshold cliff that dominated reward variance and
# produced a bimodal reward distribution; see medcalc_sage_reward.py for the
# new formula and medcalc_sage_config.py for semantics.
SAGE_BONUS          = "0.3"
JUDGE_CONCURRENCY   = "30"

# ============================================================================
# Rollout knobs
# ============================================================================
TP_SIZE       = 2
DP_SIZE       = 4
GPU_UTIL      = 0.85
MAX_MODEL_LEN = 65536
MAX_TURNS     = 30

# ============================================================================
# Trainer knobs
# ============================================================================
SP_SIZE        = 4   # max for Qwen3.5: gcd(num_kv_heads=4, sp). SP>4 triggers
                     # Ring Attention which Qwen3_5GatedDeltaNet does not support
                     # (NotImplementedError in swift/model/models/qwen.py).
PER_DEV_BS     = 1
GRAD_ACC       = 4
# steps_per_generation intentionally unset → defaults to gradient_accumulation_steps,
# i.e. one rollout batch == one optimizer step (fully on-policy). Previously 16, which
# meant rollouts were reused across 4 optimizer updates and steps 2-4 ran off-policy
# w.r.t. the just-updated weights; importance-ratio clipping was wasting samples.
NUM_GEN        = 4
LR             = "2e-7"
MAX_COMPLETION = MAX_MODEL_LEN
EPOCHS         = 1
# GRPO KL coef. swift default is 0.04 → KL contribution ≈ 0 in earlier runs;
# raise so the ref model is a meaningful anchor and the policy can't drift
# unboundedly in the early high-LR steps. 0.05 is a mild starting point;
# bump to 0.1 if reward keeps trending down without recovery.
BETA           = "0.05"
# LR warmup as a fraction of total training steps. Cosine schedule peaked
# at step 1 previously, hitting a fresh SFT checkpoint with full LR. With
# train_full (3922 prompts) + EPOCHS=1 + NUM_GEN=4, swift auto-computes
# max_steps ≈ 220, so 0.05 → ~11 warmup steps. If you go back to a small
# subset, raise WARMUP_RATIO so warmup spans more than 1-2 steps.
WARMUP_RATIO   = "0.05"

# ============================================================================
# Worker env (exported inside each subprocess)
# ============================================================================
WORKER_ENV = {
    "PROJ": PROJ,
    "PYTHONPATH": MEDMCP_ROOT,
    "MEDCALC_SAGE_MEDMCP_ROOT": MEDMCP_ROOT,
    "MEDCALC_SAGE_SKILLS_ROOT": SKILLS_ROOT,
    "SKILLS_ROOT_PATH": SKILLS_ROOT,
    "MEDCALC_SAGE_MCP_CONFIG": MCP_CONFIG,
    "MEDCALC_SAGE_JUDGE_URL": JUDGE_URL,
    "MEDCALC_SAGE_JUDGE_MODEL": JUDGE_MODEL,
    "MEDCALC_SAGE_JUDGE_API_KEY": JUDGE_API_KEY,
    "MEDCALC_SAGE_THRESHOLD": SAGE_THRESHOLD,
    "MEDCALC_SAGE_BONUS": SAGE_BONUS,
    "MEDCALC_SAGE_JUDGE_CONCURRENCY": JUDGE_CONCURRENCY,
    "MEDCALC_SAGE_MAX_TURNS": str(MAX_TURNS),
    "MEDCALC_SAGE_LOG_DIR": LOG_DIR,
    "OUTPUT_DIR": OUTPUT_DIR,
}

CONDA_ACTIVATE = "source /root/anaconda3/etc/profile.d/conda.sh && conda activate ms-swift"


def env_exports() -> str:
    return "\n".join(f"export {k}={shlex.quote(v)}" for k, v in WORKER_ENV.items())


def rollout_cmd() -> str:
    args = [
        "swift", "rollout",
        "--model", MODEL_PATH,
        "--external_plugins", f"{PLUGIN_DIR}/plugin.py",
        "--multi_turn_scheduler", "medcalc_sage",
        "--max_turns", str(MAX_TURNS),
        # qwen3_5 template defaults is_thinking=True → response_prefix='<think>\n'.
        # Disable thinking: response_prefix becomes '<think>\n\n</think>\n\n'
        # (pre-filled empty think block) so the model emits the answer directly.
        # Trainer must mirror this so its tokenization matches the rollout server.
        "--enable_thinking", "false",
        "--vllm_use_async_engine", "true",
        "--vllm_tensor_parallel_size", str(TP_SIZE),
        "--vllm_data_parallel_size", str(DP_SIZE),
        "--vllm_gpu_memory_utilization", str(GPU_UTIL),
        "--vllm_max_model_len", str(MAX_MODEL_LEN),
        "--host", "0.0.0.0",
        "--port", str(ROLLOUT_PORT),
    ]
    quoted = " ".join(shlex.quote(a) for a in args)
    # `exec` (no pipeline) so bash is replaced by swift rollout in place; this
    # lets PR_SET_PDEATHSIG propagate through, so the whole tree dies with the
    # Ray actor instead of orphaning vLLM workers on every restart.
    return f"""\
{CONDA_ACTIVATE}
{env_exports()}
export CUDA_VISIBLE_DEVICES=0,1,2,3,4,5,6,7
exec {quoted} 2>&1
"""


def trainer_cmd(node_rank: int) -> str:
    rollout_hosts = " ".join(ROLLOUT_NODES)
    rollout_ports = " ".join(str(ROLLOUT_PORT) for _ in ROLLOUT_NODES)
    args = [
        "swift", "rlhf",
        "--rlhf_type", "grpo", "--tuner_type", "full",
        "--model", MODEL_PATH,
        "--external_plugins", f"{PLUGIN_DIR}/plugin.py",
        "--reward_funcs", "medcalc_sage_reward",
        "--loss_scale", "default",
        # Must match rollout_cmd; see note there.
        "--enable_thinking", "false",
        "--use_vllm", "true",
        "--vllm_mode", "server",
    ]
    quoted = " ".join(shlex.quote(a) for a in args)
    # remaining args spliced raw to keep list args (--vllm_server_host h1 h2) un-quoted
    extra = (
        f"--vllm_server_host {rollout_hosts} "
        f"--vllm_server_port {rollout_ports} "
        f"--vllm_server_pass_dataset true "
        f"--vllm_max_model_len {MAX_MODEL_LEN} "
        f"--dataset {shlex.quote(DATA_DIR + '/train_full.jsonl')} "
        f"--val_dataset {shlex.quote(DATA_DIR + '/dev.jsonl')} "
        f"--split_dataset_ratio 0 "
        f"--max_length {MAX_MODEL_LEN} "
        f"--max_completion_length {MAX_COMPLETION} "
        f"--num_train_epochs {EPOCHS} "
        f"--per_device_train_batch_size {PER_DEV_BS} "
        f"--per_device_eval_batch_size {NUM_GEN} "
        f"--gradient_accumulation_steps {GRAD_ACC} "
        f"--num_generations {NUM_GEN} "
        f"--learning_rate {LR} "
        f"--warmup_ratio {WARMUP_RATIO} "
        f"--beta {BETA} "
        f"--temperature 1.0 --top_p 0.95 "
        f"--deepspeed zero3 "
        f"--attn_impl flash_attn "
        f"--padding_free true "
        f"--sequence_parallel_size {SP_SIZE} "
        f"--dataloader_drop_last true "
        f"--logging_steps 1 --save_steps 10 --save_total_limit 100 "
        f"--eval_strategy steps --eval_steps 10 "
        # ddp_timeout default in swift is 18000000s (~208 days); shrink so a
        # rollout-server hang surfaces in a bounded time instead of an indefinite
        # hang. 30 min was too tight for medcalc_sage multi-turn (30 turns x tool
        # calls x judge), causing NCCL ALLGATHER timeouts on the first generation.
        f"--ddp_timeout 7200 "
        f"--output_dir {shlex.quote(OUTPUT_DIR)} "
        f"--log_completions true --num_iterations 1 "
        f"--report_to tensorboard"
    )
    return f"""\
{CONDA_ACTIVATE}
{env_exports()}
export CUDA_VISIBLE_DEVICES=0,1,2,3,4,5,6,7
export NPROC_PER_NODE=8
export NNODES={len(TRAIN_NODES)}
export NODE_RANK={node_rank}
export MASTER_ADDR={TRAIN_NODES[0]}
export MASTER_PORT={MASTER_PORT}
exec {quoted} {extra} 2>&1
"""


def _child_preexec():
    # New session so we can killpg on graceful stop AND set PR_SET_PDEATHSIG
    # so the bash/Python tree dies if the Ray actor (our parent) is killed
    # abruptly (e.g. driver SIGKILLed). Without this, setsid orphans the tree
    # and vLLM keeps holding all GPU memory until manually pkilled.
    import ctypes
    os.setsid()
    PR_SET_PDEATHSIG = 1
    libc = ctypes.CDLL("libc.so.6", use_errno=True)
    libc.prctl(PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0)


@ray.remote(num_cpus=1, num_gpus=8, max_restarts=0)
class WorkerRunner:
    def __init__(self, label: str):
        self.label = label
        self.proc: Optional[subprocess.Popen] = None

    def run(self, cmd: str, log_path: str) -> int:
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        self.proc = subprocess.Popen(
            ["bash", "-lc", cmd],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, bufsize=1, preexec_fn=_child_preexec,
        )
        with open(log_path, "w", buffering=1) as f:
            for line in self.proc.stdout:
                print(f"[{self.label}] {line.rstrip()}", flush=True)
                f.write(line)
        return self.proc.wait()

    def stop(self):
        if self.proc and self.proc.poll() is None:
            try:
                os.killpg(os.getpgid(self.proc.pid), signal.SIGTERM)
            except ProcessLookupError:
                pass


def wait_for_rollout(host: str, port: int, timeout: int = 1800) -> None:
    # swift rollout server exposes /health/ (NOT OpenAI's /v1/models).
    # See swift/pipelines/infer/rollout.py:387.
    url = f"http://{host}:{port}/health/"
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=5) as r:
                if r.status == 200:
                    print(f"[head] rollout ready at {host}:{port}", flush=True)
                    return
        except Exception:
            pass
        time.sleep(10)
    raise RuntimeError(f"rollout {host}:{port} not ready after {timeout}s")


def main() -> int:
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)
    # Wipe stale skill artifacts: atomic-rename to a trash sibling, then nuke
    # in the background so launcher startup is not blocked by rmtree on tens
    # of thousands of small files.
    if os.path.isdir(SKILLS_ROOT) and os.listdir(SKILLS_ROOT):
        n = len(os.listdir(SKILLS_ROOT))
        trash = f"{SKILLS_ROOT}.trash.{int(time.time())}.{os.getpid()}"
        os.rename(SKILLS_ROOT, trash)
        subprocess.Popen(
            ["rm", "-rf", "--", trash],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        print(f"[head] moved {n} stale entries to {trash} (rm running in background)",
              flush=True)
    os.makedirs(SKILLS_ROOT, exist_ok=True)
    os.makedirs(os.path.dirname(HEAD_LOG), exist_ok=True)

    # tee head stdout/stderr so the run is followable via `tail -f HEAD_LOG`
    log_fp = open(HEAD_LOG, "w", buffering=1)
    sys.stdout = _Tee(sys.__stdout__, log_fp)
    sys.stderr = _Tee(sys.__stderr__, log_fp)
    print(f"[head] head log: {HEAD_LOG}", flush=True)

    ray.init(address="auto")
    print(f"[head] OUTPUT_DIR={OUTPUT_DIR}", flush=True)
    print(f"[head] MODEL_PATH={MODEL_PATH}", flush=True)
    print(f"[head] rollout={ROLLOUT_NODES}:{ROLLOUT_PORT}  train={TRAIN_NODES}:{MASTER_PORT}", flush=True)

    actors: Dict[str, "WorkerRunner"] = {}
    futures: Dict[str, ray.ObjectRef] = {}

    # rollouts
    for i, ip in enumerate(ROLLOUT_NODES):
        label = f"rollout-{i}@{ip}"
        log = f"{LOG_DIR}/rollout_{i}.log"
        a = WorkerRunner.options(name=label, resources={f"node:{ip}": 0.01}, num_gpus=8).remote(label)
        actors[label] = a
        futures[label] = a.run.remote(rollout_cmd(), log)

    try:
        for ip in ROLLOUT_NODES:
            wait_for_rollout(ip, ROLLOUT_PORT)
    except Exception as e:
        print(f"[head] rollout readiness failed: {e}", file=sys.stderr, flush=True)
        for a in actors.values():
            a.stop.remote()
        return 2

    # trainers
    for i, ip in enumerate(TRAIN_NODES):
        label = f"train-{i}@{ip}"
        log = f"{LOG_DIR}/train_{i}.log"
        a = WorkerRunner.options(name=label, resources={f"node:{ip}": 0.01}, num_gpus=8).remote(label)
        actors[label] = a
        futures[label] = a.run.remote(trainer_cmd(i), log)

    def shutdown(*_):
        print("[head] shutdown signal — stopping all workers", flush=True)
        for a in actors.values():
            try: ray.get(a.stop.remote(), timeout=10)
            except Exception: pass
        sys.exit(130)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    train_futs   = [futures[f"train-{i}@{ip}"]   for i, ip in enumerate(TRAIN_NODES)]
    rollout_futs = [futures[f"rollout-{i}@{ip}"] for i, ip in enumerate(ROLLOUT_NODES)]

    rc = 0
    try:
        ray.wait(train_futs, num_returns=len(train_futs), timeout=None)
        for f in train_futs:
            try:
                code = ray.get(f)
                print(f"[head] trainer exit code: {code}", flush=True)
                if code != 0: rc = code
            except Exception as e:
                print(f"[head] trainer raised: {e}", file=sys.stderr, flush=True)
                rc = 1
    finally:
        print("[head] training done — stopping rollouts", flush=True)
        for label, a in actors.items():
            if label.startswith("rollout"):
                try: ray.get(a.stop.remote(), timeout=10)
                except Exception: pass
        try: ray.wait(rollout_futs, timeout=30)
        except Exception: pass
    return rc


if __name__ == "__main__":
    sys.exit(main())
