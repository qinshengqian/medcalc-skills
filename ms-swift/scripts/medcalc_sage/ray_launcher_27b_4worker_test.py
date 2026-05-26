#!/usr/bin/env python
"""
TEST variant of ray_launcher_27b_4worker.py — same full-scale rollout/seq/SP
setup as prod, but with batch and num_generations dialed down so each step
runs faster and any bugs surface sooner.

Differences vs the production launcher (everything else identical):
  - GRAD_ACC: 1            (prod: 4)
  - STEPS_PER_GEN: 2       (prod: 20) → gen_batch = 16*1*2 = 32 completions = 16 prompts
  - NUM_GEN: 2             (prod: 5; minimum that satisfies GRPO advantage calc)
  - OUTPUT_DIR/ports: *_test variants so this can coexist with the prod run
"""
import os, shlex, signal, subprocess, sys, time, urllib.request
from typing import Dict, List, Optional
import ray

# Aggregate real-time log on the head node — tail -f this to follow.
HEAD_LOG = "${PROJ_ROOT}/main/src/ms-swift/scripts/medcalc_sage/run_27b_4worker_test.log"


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
ROLLOUT_PORT  = 8767       # different from prod, so they can coexist
MASTER_PORT   = 29501

# ============================================================================
# Paths
# ============================================================================
PROJ        = "${PROJ_ROOT}"
MODEL_PATH  = "<MODEL_CHECKPOINT_PATH>"
PLUGIN_DIR  = f"{PROJ}/main/src/ms-swift/plugins/medcalc_sage"
DATA_DIR    = f"{PROJ}/main/data/medcalc_sage"
MEDMCP_ROOT = f"{PROJ}/main/src/medcalc/mcp_server_agent"
SKILLS_ROOT = f"{PROJ}/main/src/skills_rl"
OUTPUT_DIR  = f"{PROJ}/main/outputs/medcalc_sage_qwen35_27b_4worker_test"
LOG_DIR     = f"{OUTPUT_DIR}/sage_rollouts"

# ============================================================================
# medcalc_sage / judge
# ============================================================================
MCP_CONFIG          = f"{MEDMCP_ROOT}/mymcp/servers_config_rl.json"
JUDGE_URL           = "<MODEL_BASE_URL>"
JUDGE_MODEL         = "glm-5.1"
JUDGE_API_KEY       = ""
SAGE_THRESHOLD      = "0.5"
SAGE_BONUS          = "1.0"
JUDGE_CONCURRENCY   = "32"

# ============================================================================
# Rollout knobs (same as prod)
# ============================================================================
TP_SIZE       = 4
DP_SIZE       = 2
GPU_UTIL      = 0.85
MAX_MODEL_LEN = 65536
MAX_TURNS     = 30

# ============================================================================
# Trainer knobs (only bs/num_gen shrunk; rest matches prod)
# ============================================================================
SP_SIZE        = 4
PER_DEV_BS     = 1
GRAD_ACC       = 1        # prod: 4
STEPS_PER_GEN  = 2        # prod: 20 → gen_batch = 16*1*2 = 32 completions = 16 prompts × NUM_GEN
NUM_GEN        = 2        # prod: 5
LR             = "5e-7"
MAX_COMPLETION = MAX_MODEL_LEN
EPOCHS         = 1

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
    extra = (
        f"--vllm_server_host {rollout_hosts} "
        f"--vllm_server_port {rollout_ports} "
        f"--vllm_server_pass_dataset true "
        f"--vllm_max_model_len {MAX_MODEL_LEN} "
        f"--dataset {shlex.quote(DATA_DIR + '/train.jsonl')} "
        f"--val_dataset {shlex.quote(DATA_DIR + '/dev.jsonl')} "
        f"--split_dataset_ratio 0 "
        f"--max_length {MAX_MODEL_LEN} "
        f"--max_completion_length {MAX_COMPLETION} "
        f"--num_train_epochs {EPOCHS} "
        f"--per_device_train_batch_size {PER_DEV_BS} "
        f"--per_device_eval_batch_size {NUM_GEN} "
        f"--gradient_accumulation_steps {GRAD_ACC} "
        f"--steps_per_generation {STEPS_PER_GEN} "
        f"--num_generations {NUM_GEN} "
        f"--learning_rate {LR} "
        f"--temperature 1.0 --top_p 0.95 "
        f"--deepspeed zero3 "
        f"--attn_impl flash_attn "
        f"--padding_free true "
        f"--sequence_parallel_size {SP_SIZE} "
        f"--dataloader_drop_last true "
        f"--logging_steps 1 --save_steps 1 --save_total_limit 2 --eval_steps 999 "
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
