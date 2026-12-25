#!/usr/bin/env python
"""
Force-cleanup leftover swift rollout / vLLM EngineCore / trainer processes
on rollout + train worker nodes after a ray_launcher_*.py run dies abruptly
(driver killed, hook timeout, etc.).

Why this exists
---------------
ray_launcher_27b_4worker_test.py uses PR_SET_PDEATHSIG so the bash → swift
process tree dies when its Ray actor dies. That works for orderly shutdowns,
but if the actor's parent (the launcher) is SIGKILLed the actor itself can
race the cleanup. PR_SET_PDEATHSIG also only signals the immediate child
(bash); grandchildren (torch.distributed.run, vLLM EngineCores, rlhf
workers) get reparented to init=1 and survive, holding all 8 GPUs.

How it kills — SIGTERM first, SIGKILL last
------------------------------------------
SIGKILL'ing a CUDA process is the fastest way to leak its CUDA context: the
kernel reaps the PID but the driver keeps the context allocated until either
another process forces eviction or the driver is reloaded. That's how we
ended up with phantom 70 GiB-per-GPU "[Not Found]" entries in nvidia-smi
after past cleanups.

So we now do:

  1. ps + grep + awk to get the PID list (one /proc walk, fast)
  2. SIGTERM the whole list, backgrounded with `& disown`
     → Python has a chance to run atexit/finalizer/torch.distributed cleanup
       and tell the CUDA driver to release its context cleanly.
  3. Wait `GRACE_SECONDS` for the procs to exit
  4. Whatever is still alive gets SIGKILL — the same backgrounded list-kill
  5. Verify

`pkill -f` is avoided because it walks /proc serially and stalls on D-state
processes (common for vLLM workers mid-cudaMalloc). The list-then-kill path
is fast because it does one /proc walk.

Usage
-----
  python cleanup_workers.py                # cleans default ROLLOUT + TRAIN nodes
  python cleanup_workers.py <NODE_IP>   # cleans only the listed IPs

Edit ROLLOUT_NODES / TRAIN_NODES below to match your active topology.
Safe to re-run.
"""
import subprocess
import sys
import time

import ray

# Match ray_launcher_27b_4worker.py topology. Edit if your launcher uses
# different IPs.
ROLLOUT_NODES = ["<NODE_IP>", "<NODE_IP>"]
TRAIN_NODES   = ["<NODE_IP>", "<NODE_IP>"]

# Regex matched against full `ps -eo cmd`. Anything matching is targeted.
KILL_REGEX = (
    r"swift/cli/(rollout|rlhf)\.py"
    r"|VLLM::EngineCore"
    r"|vllm\.v1\.executor"
    r"|torch\.distributed\.run"
    r"|multiprocessing\.spawn"
)

# How long to wait between SIGTERM and SIGKILL. vLLM workers in the middle
# of CUDA initialization can take 15–25s to fully tear down, so don't go
# below 30s — undercutting this is the difference between a clean exit and
# a leaked context.
GRACE_SECONDS = 30


def _list_target_pids_cmd() -> str:
    # Wrap the regex in single quotes ourselves; do NOT use f"...{regex!r}..."
    # because Python's repr() doubles every backslash (so '\.' becomes '\\.'
    # in the shell string), and grep then matches the literal characters '\'
    # and '.' instead of an escaped dot. The result is silent zero matches.
    return (
        f"ps -eo pid,cmd --no-headers "
        f"| grep -E '{KILL_REGEX}' "
        f"| grep -v grep "
        f"| awk '{{print $1}}'"
    )


@ray.remote(num_cpus=0.1)
def list_pids(label: str) -> tuple:
    r = subprocess.run(
        ["bash", "-c", _list_target_pids_cmd()],
        capture_output=True, text=True, timeout=10,
    )
    return label, r.stdout.split()


@ray.remote(num_cpus=0.1)
def signal_pids(label: str, pids: list, sig: str) -> str:
    """Send a signal to the listed PIDs. Backgrounded so we don't block on
    D-state procs. `sig` is 'TERM' or 'KILL'."""
    if not pids:
        return f"{label}: no procs (sig={sig})"
    subprocess.run(
        ["bash", "-c", f"kill -{sig} {' '.join(pids)} 2>/dev/null & disown"],
        capture_output=True, text=True, timeout=5,
    )
    return f"{label}: SIG{sig} → {len(pids)} pids"


@ray.remote(num_cpus=0.1)
def filter_alive(label: str, pids: list) -> tuple:
    """Return (label, [pids that are still in the process table])."""
    if not pids:
        return label, []
    r = subprocess.run(
        ["bash", "-c",
         f"for p in {' '.join(pids)}; do kill -0 $p 2>/dev/null && echo $p; done"],
        capture_output=True, text=True, timeout=10,
    )
    return label, r.stdout.split()


@ray.remote(num_cpus=0.1)
def verify_node(label: str) -> str:
    r = subprocess.run(
        ["bash", "-c",
         f"n=$(ps -eo pid,cmd --no-headers "
         f"  | grep -E '{KILL_REGEX}' "
         f"  | grep -v defunct | grep -v grep | wc -l); "
         f"g=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits "
         f"  2>/dev/null | sort -nu | tr '\\n' ' '); "
         f"echo \"live=$n gpu_unique_mib=[$g]\""],
        capture_output=True, text=True, timeout=15,
    )
    return f"{label}: {r.stdout.strip()}"


def main() -> int:
    nodes = sys.argv[1:] or (ROLLOUT_NODES + TRAIN_NODES)
    ray.init(address="auto")

    # Step 1: snapshot target PIDs per node.
    print("--- listing target pids ---")
    pids_by_node = {}
    for label, pids in ray.get(
        [list_pids.options(resources={f"node:{ip}": 0.01}).remote(ip) for ip in nodes]
    ):
        pids_by_node[label] = pids
        print(f"{label}: {len(pids)} pids" + (f" {pids[:5]}{'...' if len(pids) > 5 else ''}" if pids else ""))

    if not any(pids_by_node.values()):
        print("\nnothing to kill; verifying state anyway...")
    else:
        # Step 2: SIGTERM. Gives Python finalizers (incl. torch CUDA cleanup)
        # a chance to release the device context cleanly.
        print("\n--- SIGTERM ---")
        for r in ray.get([
            signal_pids.options(resources={f"node:{label}": 0.01}).remote(label, pids, "TERM")
            for label, pids in pids_by_node.items()
        ]):
            print(r)

        print(f"\nwaiting {GRACE_SECONDS}s for graceful exit + CUDA context release...")
        time.sleep(GRACE_SECONDS)

        # Step 3: anything still alive (against the original list) → SIGKILL.
        print("\n--- checking who survived ---")
        survivors = {}
        for label, alive in ray.get([
            filter_alive.options(resources={f"node:{label}": 0.01}).remote(label, pids)
            for label, pids in pids_by_node.items() if pids
        ]):
            survivors[label] = alive
            print(f"{label}: still alive after SIGTERM = {len(alive)}")

        if any(survivors.values()):
            print("\n--- SIGKILL the survivors ---")
            for r in ray.get([
                signal_pids.options(resources={f"node:{label}": 0.01}).remote(label, alive, "KILL")
                for label, alive in survivors.items() if alive
            ]):
                print(r)
            print("\nwaiting 10s for kernel to reap...")
            time.sleep(10)

    # Step 4: final verification.
    print("\n--- after ---")
    for r in ray.get([
        verify_node.options(resources={f"node:{ip}": 0.01}).remote(ip) for ip in nodes
    ]):
        print(r)
    return 0


if __name__ == "__main__":
    sys.exit(main())
