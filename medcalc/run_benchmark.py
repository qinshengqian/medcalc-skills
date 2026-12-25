import argparse
import asyncio
import json
import logging
import os
import shutil
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

# ──────────────────────────── 路径配置 ────────────────────────────────────────

PROJECT_ROOT = Path(__file__).parent
MCP_AGENT_PATH = PROJECT_ROOT / "mcp_server_agent"
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(MCP_AGENT_PATH))

DATA_ROOT = Path("${DATA_ROOT}")
DEFAULT_SKILLS_PATH = "${PROJ_ROOT}/main/src/skills"
DEFAULT_SCENARIOS_DIR = DATA_ROOT / "bench_scenarios"
DEFAULT_OUTPUT_DIR = DATA_ROOT / "bench_results"
DEFAULT_CONFIG_PATH = MCP_AGENT_PATH / "mymcp" / "servers_config.json"
DEFAULT_PROMPT_PATH = MCP_AGENT_PATH / "agent" / "react_prompt.j2"

# ──────────────────────────── 模型配置 ────────────────────────────────────────

MODEL_PRESETS = {
    "glm": {
        "model_name": "glm-5.1",
        "base_url": "<MODEL_BASE_URL>",
        "api_key": "",
        "llm_class": "openai",
    }
}

# ──────────────────────────── 代理设置 ────────────────────────────────────────

PROXY_URL = "<MODEL_BASE_URL>"

# ──────────────────────────── 日志配置 ────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(name)s] [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


def configure_logging(is_print: bool):
    if not is_print:
        logging.getLogger().setLevel(logging.WARNING)
        logger.setLevel(logging.INFO)
        for name in ["httpx", "MCPManager", "MCPClient",
                      "mcp_server_agent.agent.react", "mcp_server_agent.agent.llm"]:
            logging.getLogger(name).setLevel(logging.WARNING)


# ──────────────────────────── 辅助函数 ────────────────────────────────────────


def build_mcp_config(
    base_config_path: Path,
    use_skill: bool,
    skills_path: str,
) -> dict:
    """
    根据 base_config 构建 MCP 配置，动态决定启用哪些 MCP server。

    基础 MCP（始终启用）: google_search, postgres_executor, python_executor
    Skill MCP（--use-skill 时启用）: skill_search, file_manager, bash
    """
    with open(base_config_path, "r", encoding="utf-8") as f:
        base_config = json.load(f)

    # 基础 server 白名单
    base_servers = {"google_search", "postgres_executor", "python_executor"}
    # Skill 相关 server
    skill_servers = {"skill_search", "file_manager", "bash"}

    # 自动检测 ms-swift conda 环境的 python 路径
    ms_swift_python = Path("/root/anaconda3/envs/ms-swift/bin/python")
    python_cmd = str(ms_swift_python) if ms_swift_python.exists() else "python"

    # 代理环境变量，注入到需要外网访问的 MCP server
    proxy_env = {
        "http_proxy": PROXY_URL,
        "https_proxy": PROXY_URL,
        "all_proxy": PROXY_URL,
        "no_proxy": "localhost,127.0.0.1,0.0.0.0",
    }

    filtered = {}
    for name, cfg in base_config.items():
        if name in base_servers:
            env = dict(cfg.get("env", {}))
            env.update(proxy_env)
            cfg = {**cfg, "command": python_cmd, "env": env}
            filtered[name] = cfg
        elif name in skill_servers and use_skill:
            # 更新 SKILLS_ROOT_PATH 和 MCP_CONFIG_PATH
            env = dict(cfg.get("env", {}))
            env["SKILLS_ROOT_PATH"] = skills_path
            env["MCP_CONFIG_PATH"] = str(base_config_path)
            env["PYTHONPATH"] = str(MCP_AGENT_PATH)

            filtered[name] = {**cfg, "env": env, "command": python_cmd}
            if name in ("bash",):
                filtered[name]["env"].update(proxy_env)

    return filtered


def write_temp_config(config: dict, output_path: Path) -> Path:
    """将配置写入临时文件，供 MCPManager 加载"""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
    return output_path


def get_scenario_dirs(scenarios_dir: Path, specific_scenario: str = None) -> List[Path]:
    if not scenarios_dir.exists():
        logger.error(f"Scenarios directory not found: {scenarios_dir}")
        return []

    scenario_dirs = []
    for item in sorted(scenarios_dir.iterdir()):
        if not item.is_dir() or item.name.startswith('.'):
            continue
        if specific_scenario and specific_scenario not in item.name:
            continue
        scenario_dirs.append(item)
    return scenario_dirs


def get_json_files_in_scenario(scenario_dir: Path) -> List[Path]:
    """按 calc_N 顺序排序"""
    json_files = list(scenario_dir.glob("*.json"))

    def sort_key(p):
        name = p.stem
        if "_calc_" in name:
            try:
                return int(name.split("_calc_")[-1])
            except ValueError:
                return 0
        return 0

    return sorted(json_files, key=sort_key)


def extract_task_info(data: Dict[str, Any], json_path: Path) -> Dict[str, Any]:
    task_info = {
        "source_file": str(json_path),
        "source_filename": json_path.name,
        "task_id": data.get("task_id", json_path.stem),
        "task_title": data.get("task_title", ""),
        "current_state_question": data.get("current_state_question", ""),
        "calcs_up_to_now": data.get("calcs_up_to_now", []),
        "previous_calc_results": data.get("previous_calc_results", ""),
        "calculator_name": data.get("calculator_name", ""),
        "calculator_order": data.get("calculator_order", 1),
        "calculator_final_answer": data.get("calculator_final_answer"),
        "patient_id": data.get("patient_id"),
    }
    return task_info


# ──────────────────────────── 核心执行逻辑 ────────────────────────────────────


async def run_benchmark_task(
    original_data: Dict[str, Any],
    task_info: Dict[str, Any],
    mcp,
    llm,
    max_iterations: int,
    prompt_path: str,
    is_print: bool = False,
    use_skill: bool = False,
    can_create_skill: bool = True,
    rescue_llm=None,
) -> Dict[str, Any]:
    """执行单个 benchmark 任务"""
    from mcp_server_agent.agent.react import ReAct

    agent = None
    try:
        agent = ReAct(mcp, llm, max_iterations, prompt_path, is_distill=False, is_print=is_print,
                       use_skill=use_skill, can_create_skill=can_create_skill,
                       rescue_llm=rescue_llm)

        question = task_info["current_state_question"]
        if not question:
            result = dict(original_data)
            result["_bench_status"] = "skipped"
            result["_bench_reason"] = "No question found"
            return result

        final_answer = await agent.run(
            question=question,
            calcs_up_to_now=task_info["calcs_up_to_now"],
            previous_calc_results=task_info["previous_calc_results"],
            patient_id=task_info["patient_id"],
        )

        new_messages = agent.get_messages()

        result = dict(original_data)
        result["messages"] = new_messages
        result["_bench_status"] = "success"
        result["_bench_final_answer"] = final_answer
        result["_bench_failed_response"] = agent.failed_response

        return result

    except Exception as e:
        logger.error(f"Error processing {task_info['task_id']}: {e}")
        result = dict(original_data)
        result["_bench_status"] = "error"
        result["_bench_error"] = str(e)
        if agent is not None:
            result["messages"] = agent.get_messages()
        return result


# ──────────────────────────── Worker 并行架构 ─────────────────────────────────


class SharedState:
    def __init__(self):
        self.total_files_count = 0


def _resolve_llm_config(model_choice: str, custom_name: Optional[str], custom_base_url: Optional[str], custom_api_key: str, custom_llm_class: str, worker_id: int):
    """给定 --model 选项, 返回 (model_name, base_url, api_key, llm_class, headers).
    适用于主 LLM 和 rescue LLM 两套配置."""
    if model_choice == "custom":
        return (custom_name, custom_base_url, custom_api_key, custom_llm_class, {})
    preset = MODEL_PRESETS[model_choice]
    model_name = preset["model_name"]
    api_key = preset.get("api_key", "") or custom_api_key
    llm_class = preset["llm_class"]
    headers = preset.get("headers", {})
    if "base_host" in preset and "num_endpoints" in preset:
        port = preset["base_port"] + (worker_id % preset["num_endpoints"])
        base_url = f"{preset['base_host']}:{port}/v1"
    else:
        base_url = preset["base_url"]
    return (model_name, base_url, api_key, llm_class, headers)


def _build_llm(model_name, base_url, api_key, llm_class, headers):
    from mcp_server_agent.agent.llm import MyOpenAILLM, AnthropicLLM
    if llm_class == "openai":
        return MyOpenAILLM(
            model_name=model_name,
            base_url=base_url,
            api_key=api_key,
            think_switch=0,
        )
    if llm_class == "anthropic":
        return AnthropicLLM(
            model_name=model_name,
            base_url=base_url,
            api_key=api_key,
            headers=headers,
        )
    raise ValueError(f"Unknown LLM class: {llm_class}")


async def init_worker(args, config_path: Path, worker_id: int):
    """初始化单个 worker 的 MCP, 主 LLM, 和可选的 rescue LLM 实例."""
    from mcp_server_agent.mymcp.manager import MCPManager

    logger.info(f"[Worker {worker_id}] Initializing MCP Manager with config: {config_path}")
    mcp = MCPManager(str(config_path))
    await mcp.initialize()

    # 主 LLM
    model_name, base_url, api_key, llm_class, headers = _resolve_llm_config(
        args.model, args.model_name, args.base_url, args.api_key, args.llm_class, worker_id,
    )
    logger.info(f"[Worker {worker_id}] Initializing primary LLM: {model_name} (class: {llm_class})")
    llm = _build_llm(model_name, base_url, api_key, llm_class, headers)

    # Rescue LLM (可选)
    rescue_llm = None
    if getattr(args, "rescue_model", "none") and args.rescue_model != "none":
        try:
            r_name, r_base_url, r_api_key, r_llm_class, r_headers = _resolve_llm_config(
                args.rescue_model,
                getattr(args, "rescue_model_name", None),
                getattr(args, "rescue_base_url", None),
                getattr(args, "rescue_api_key", "") or "",
                "openai",  # rescue 默认走 openai (glm 是 openai 兼容)
                worker_id,
            )
            logger.info(f"[Worker {worker_id}] Initializing rescue LLM: {r_name} (class: {r_llm_class})")
            rescue_llm = _build_llm(r_name, r_base_url, r_api_key, r_llm_class, r_headers)
        except Exception as e:
            logger.warning(f"[Worker {worker_id}] Failed to init rescue LLM ({args.rescue_model}): {e}; rescue disabled.")
            rescue_llm = None

    return mcp, llm, rescue_llm


async def worker_loop(
    worker_id: int,
    scenario_queue: asyncio.Queue,
    shared_state: SharedState,
    args,
    config_path: Path,
    output_base_dir: Path,
    max_iterations: int,
    prompt_path: str,
):
    """Worker 主循环"""
    mcp, llm, rescue_llm = await init_worker(args, config_path, worker_id)
    worker_results = []

    try:
        while True:
            if args.max_files and shared_state.total_files_count >= args.max_files:
                logger.info(f"[Worker {worker_id}] Reached max_files limit, stopping.")
                break

            try:
                scenario_dir = scenario_queue.get_nowait()
            except asyncio.QueueEmpty:
                logger.info(f"[Worker {worker_id}] No more scenarios, exiting.")
                break

            logger.info(f"\n{'#' * 60}")
            logger.info(f"[Worker {worker_id}] Processing: {scenario_dir.name}")
            logger.info(f"{'#' * 60}")

            result = await process_scenario(
                scenario_dir=scenario_dir,
                mcp=mcp,
                llm=llm,
                max_iterations=max_iterations,
                prompt_path=prompt_path,
                output_base_dir=output_base_dir,
                resume=args.resume,
                max_files=args.max_files,
                shared_state=shared_state,
                max_subtasks=args.max_subtasks,
                is_print=args.isprint,
                use_skill=args.use_skill,
                can_create_skill=args.use_skill,
                rescue_llm=rescue_llm,
            )
            worker_results.append(result)
            scenario_queue.task_done()

    finally:
        logger.info(f"[Worker {worker_id}] Cleaning up MCP connections...")
        await mcp.cleanup()

    return worker_results


async def process_scenario(
    scenario_dir: Path,
    mcp,
    llm,
    max_iterations: int,
    prompt_path: str,
    output_base_dir: Path,
    resume: bool = False,
    max_files: int = None,
    shared_state: SharedState = None,
    max_subtasks: int = None,
    is_print: bool = False,
    use_skill: bool = False,
    can_create_skill: bool = True,
    rescue_llm=None,
) -> Dict[str, Any]:
    """处理单个 scenario 目录下的所有 JSON 文件"""
    scenario_name = scenario_dir.name
    output_dir = output_base_dir / "scenarios" / scenario_name

    logger.info(f"Processing Scenario: {scenario_name}")

    json_files = get_json_files_in_scenario(scenario_dir)
    logger.info(f"Found {len(json_files)} JSON files")

    # Pre-check: skip scenario entirely if max_files already reached
    if max_files and shared_state and shared_state.total_files_count >= max_files:
        logger.info(f"Reached max_files limit ({max_files}), skipping scenario {scenario_name}.")
        return {
            "scenario_name": scenario_name,
            "total_files": len(json_files),
            "processed": 0,
            "skipped": len(json_files),
            "errors": 0,
            "success": 0,
        }

    results = {
        "scenario_name": scenario_name,
        "total_files": len(json_files),
        "processed": 0,
        "skipped": 0,
        "errors": 0,
        "success": 0,
    }

    for i, json_path in enumerate(json_files):
        if max_subtasks and results["processed"] >= max_subtasks:
            logger.info(f"Reached max_subtasks limit ({max_subtasks}), stopping.")
            break

        if max_files and shared_state and shared_state.total_files_count >= max_files:
            logger.info(f"Reached max_files limit ({max_files}), stopping.")
            break

        output_file = output_dir / json_path.name

        if resume and output_file.exists():
            logger.info(f"Already processed, skipping: {json_path.name}")
            results["skipped"] += 1
            continue

        # Create output dir lazily only when we are about to write a result
        output_dir.mkdir(parents=True, exist_ok=True)

        try:
            data = json.loads(json_path.read_text(encoding="utf-8"))
            task_info = extract_task_info(data, json_path)

            logger.info(f"[{i+1}/{len(json_files)}] {json_path.name} | "
                        f"calc: {task_info['calculator_name'][:50]}")

            result = await run_benchmark_task(
                data, task_info, mcp, llm, max_iterations, prompt_path, is_print,
                use_skill=use_skill, can_create_skill=can_create_skill,
                rescue_llm=rescue_llm,
            )

            with open(output_file, "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=2)

            results["processed"] += 1
            if shared_state:
                shared_state.total_files_count += 1

            status = result.get("_bench_status", "unknown")
            if status == "success":
                results["success"] += 1
            elif status == "error":
                results["errors"] += 1

        except Exception as e:
            logger.error(f"Failed to process {json_path}: {e}")
            results["errors"] += 1

    return results


# ──────────────────────────── 主函数 ──────────────────────────────────────────


async def main_async(args):
    configure_logging(args.isprint)

    # 代理设置
    if args.use_proxy:
        os.environ["http_proxy"] = PROXY_URL
        os.environ["https_proxy"] = PROXY_URL
        os.environ["all_proxy"] = PROXY_URL
        os.environ["no_proxy"] = "localhost,127.0.0.1,0.0.0.0"

    # 构建输出目录
    output_base_dir = Path(args.output_dir)
    output_base_dir.mkdir(parents=True, exist_ok=True)

    # 将已有 skills 复制到 <output_dir>/skills，运行中创建的 skill 也保存在此
    runtime_skills_path = output_base_dir / "skills"
    if args.use_skill:
        import shutil
        src = Path(args.skills_path)
        if src.exists() and not runtime_skills_path.exists():
            shutil.copytree(src, runtime_skills_path)
            logger.info(f"Copied preset skills from {src} -> {runtime_skills_path}")
        else:
            runtime_skills_path.mkdir(parents=True, exist_ok=True)
        logger.info(f"Runtime skills path: {runtime_skills_path}")
    else:
        runtime_skills_path = Path(args.skills_path)

    # 设置 SKILLS_ROOT_PATH 环境变量（供 skill_search 等 MCP server 使用）
    os.environ["SKILLS_ROOT_PATH"] = str(runtime_skills_path)

    # 确定 scenarios 目录
    scenarios_dir = Path(args.scenarios_dir)

    # 构建 MCP 配置
    logger.info("Building MCP configuration...")
    mcp_config = build_mcp_config(
        base_config_path=DEFAULT_CONFIG_PATH,
        use_skill=args.use_skill,
        skills_path=str(runtime_skills_path),
    )
    enabled_servers = list(mcp_config.keys())
    logger.info(f"Enabled MCP servers: {enabled_servers}")

    # 写入临时配置文件
    temp_config_path = output_base_dir / ".mcp_config_benchmark.json"
    write_temp_config(mcp_config, temp_config_path)

    # 获取 scenario 目录
    scenario_dirs = get_scenario_dirs(scenarios_dir, args.scenario)
    if not scenario_dirs:
        logger.error(f"No scenario directories found in {scenarios_dir}")
        return

    logger.info(f"Found {len(scenario_dirs)} scenario(s) to process")

    # 采样
    if args.fraction < 1.0:
        import random
        sample_size = max(1, int(len(scenario_dirs) * args.fraction))
        random.seed(42)
        scenario_dirs = random.sample(scenario_dirs, sample_size)
        logger.info(f"Sampled {len(scenario_dirs)} scenario(s) (fraction={args.fraction})")

    # Dry run
    if args.dry_run:
        logger.info("\n=== DRY RUN MODE ===")
        total_files = 0
        for sd in scenario_dirs:
            jf = get_json_files_in_scenario(sd)
            total_files += len(jf)
            print(f"  {sd.name}: {len(jf)} files")
        print(f"\nTotal: {len(scenario_dirs)} scenarios, {total_files} files")
        print(f"MCP servers: {enabled_servers}")
        print(f"Skills path (source): {args.skills_path}")
        print(f"Skills path (runtime): {runtime_skills_path}")
        print(f"Output: {output_base_dir}")
        return

    # 打印运行配置
    logger.info("=" * 60)
    logger.info("BENCHMARK CONFIGURATION")
    logger.info("=" * 60)
    logger.info(f"  Model: {args.model} "
                f"({args.model_name if args.model == 'custom' else MODEL_PRESETS.get(args.model, {}).get('model_name', 'N/A')})")
    logger.info(f"  Scenarios dir: {scenarios_dir}")
    logger.info(f"  Output dir: {output_base_dir}")
    logger.info(f"  MCP servers: {enabled_servers}")
    logger.info(f"  Use skill: {args.use_skill}")
    logger.info(f"  Skills path (source): {args.skills_path}")
    logger.info(f"  Skills path (runtime): {runtime_skills_path}")
    logger.info(f"  Workers: {args.num_workers}")
    logger.info(f"  Max iterations: {args.max_iterations}")
    logger.info(f"  Resume: {args.resume}")
    logger.info("=" * 60)

    # 构建队列
    scenario_queue = asyncio.Queue()
    for sd in scenario_dirs:
        scenario_queue.put_nowait(sd)

    shared_state = SharedState()

    # 启动 workers
    worker_tasks = []
    for wid in range(args.num_workers):
        task = asyncio.create_task(
            worker_loop(
                worker_id=wid,
                scenario_queue=scenario_queue,
                shared_state=shared_state,
                args=args,
                config_path=temp_config_path,
                output_base_dir=output_base_dir,
                max_iterations=args.max_iterations,
                prompt_path=str(DEFAULT_PROMPT_PATH),
            )
        )
        worker_tasks.append(task)

    worker_outputs = await asyncio.gather(*worker_tasks, return_exceptions=True)

    # 汇总结果
    all_results = []
    for output in worker_outputs:
        if isinstance(output, Exception):
            logger.error(f"Worker failed: {output}")
        else:
            all_results.extend(output)

    # 打印总结
    total_processed = sum(r["processed"] for r in all_results)
    total_success = sum(r["success"] for r in all_results)
    total_errors = sum(r["errors"] for r in all_results)
    total_skipped = sum(r["skipped"] for r in all_results)

    logger.info("\n" + "=" * 60)
    logger.info("BENCHMARK SUMMARY")
    logger.info("=" * 60)
    logger.info(f"  Total scenarios: {len(scenario_dirs)}")
    logger.info(f"  Parallel workers: {args.num_workers}")
    logger.info(f"  Total files processed: {total_processed}")
    logger.info(f"    - Success: {total_success}")
    logger.info(f"    - Errors: {total_errors}")
    logger.info(f"    - Skipped (resume): {total_skipped}")
    logger.info(f"  Output: {output_base_dir}")

    # 保存运行元信息
    meta = {
        "timestamp": datetime.now().isoformat(),
        "model": args.model,
        "model_name": args.model_name if args.model == "custom" else MODEL_PRESETS.get(args.model, {}).get("model_name"),
        "mcp_servers": enabled_servers,
        "use_skill": args.use_skill,
        "skills_path": args.skills_path,
        "num_workers": args.num_workers,
        "max_iterations": args.max_iterations,
        "scenarios_dir": str(scenarios_dir),
        "output_dir": str(output_base_dir),
        "results": {
            "total_scenarios": len(scenario_dirs),
            "total_processed": total_processed,
            "success": total_success,
            "errors": total_errors,
            "skipped": total_skipped,
        },
    }
    meta_path = output_base_dir / "bench_meta.json"
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    logger.info(f"  Meta: {meta_path}")


def parse_args():
    parser = argparse.ArgumentParser(description="Benchmark Pipeline - Run ReAct Agent on benchmark data")

    # ── 模型配置 ──
    model_group = parser.add_argument_group("Model Configuration")
    model_group.add_argument(
        "--model", type=str, default="glm",
        choices=["glm", "sonnet", "opus", "qwen27b", "qwen27b-sft", "qwen9b", "qwen9b-sft", "custom"],
        help="模型预设: glm, sonnet, opus, qwen27b, qwen27b-sft, qwen9b, qwen9b-sft 或 custom (默认: glm)"
    )
    model_group.add_argument(
        "--model-name", type=str, default=None,
        help="自定义模型名称 (仅 --model custom 时生效)"
    )
    model_group.add_argument(
        "--base-url", type=str, default=None,
        help="自定义 API base URL (仅 --model custom 时生效)"
    )
    model_group.add_argument(
        "--api-key", type=str, default="",
        help="API key (自定义或覆盖预设)"
    )
    model_group.add_argument(
        "--llm-class", type=str, default="openai", choices=["openai", "anthropic"],
        help="LLM API 格式 (仅 --model custom 时生效, 默认: openai)"
    )

    # ── MCP 配置 ──
    mcp_group = parser.add_argument_group("MCP Configuration")
    mcp_group.add_argument(
        "--use-skill", action="store_true",
        help="启用 skill 功能（skill 检索 + 创建）及对应 MCP: skill_search, file_manager, bash"
    )
    mcp_group.add_argument(
        "--skills-path", type=str, default=DEFAULT_SKILLS_PATH,
        help=f"Skills 目录路径 (默认: {DEFAULT_SKILLS_PATH})"
    )

    # ── 数据配置 ──
    data_group = parser.add_argument_group("Data Configuration")
    data_group.add_argument(
        "--scenarios-dir", type=str, default=str(DEFAULT_SCENARIOS_DIR),
        help=f"Benchmark scenarios 目录 (默认: {DEFAULT_SCENARIOS_DIR})"
    )
    data_group.add_argument(
        "--output-dir", type=str, default=None,
        help="输出目录 (默认: ${DATA_ROOT}/bench_results)"
    )

    # ── 运行配置 ──
    run_group = parser.add_argument_group("Run Configuration")
    run_group.add_argument(
        "--scenario", type=str, default=None,
        help="指定 scenario 名称 (支持部分匹配)"
    )
    run_group.add_argument(
        "--num-workers", type=int, default=4,
        help="并行 worker 数量 (默认: 4)"
    )
    run_group.add_argument(
        "--max-iterations", type=int, default=50,
        help="ReAct agent 最大迭代次数 (默认: 50)"
    )
    run_group.add_argument(
        "--resume", action="store_true",
        help="跳过已处理的文件"
    )
    run_group.add_argument(
        "--fraction", type=float, default=1.0,
        help="采样比例 (0-1], 如 0.1 表示只跑 1/10 (默认: 1.0)"
    )
    run_group.add_argument(
        "--max-files", type=int, default=None,
        help="总共最多处理的文件数"
    )
    run_group.add_argument(
        "--max-subtasks", type=int, default=None,
        help="每个 scenario 最多处理的 subtask 数"
    )
    run_group.add_argument(
        "--test", action="store_true",
        help="测试模式 - 开始前清空 skills 目录"
    )
    run_group.add_argument(
        "--dry-run", action="store_true",
        help="Dry run - 只打印信息不执行"
    )
    run_group.add_argument(
        "--isprint", action="store_true",
        help="打印 LLM 输出和 MCP Result"
    )
    run_group.add_argument(
        "--use-proxy", action="store_true",
        help="启用代理"
    )

    # ── Rescue summarizer (主模型 force_finalize 失败时用外部强模型读 history 兜底总结) ──
    rescue_group = parser.add_argument_group("Rescue Summarizer (force-finalize fallback)")
    rescue_group.add_argument(
        "--rescue-model", type=str, default="glm",
        choices=["glm", "sonnet", "opus", "qwen27b", "qwen27b-sft", "qwen9b", "qwen9b-sft", "custom", "none"],
        help="主模型连续两次出不了 answer 时调的兜底总结模型预设 (默认: glm; 'none' 禁用)"
    )
    rescue_group.add_argument(
        "--rescue-model-name", type=str, default=None,
        help="自定义 rescue 模型名称 (仅 --rescue-model custom 时生效)"
    )
    rescue_group.add_argument(
        "--rescue-base-url", type=str, default=None,
        help="自定义 rescue API base URL (仅 --rescue-model custom 时生效)"
    )
    rescue_group.add_argument(
        "--rescue-api-key", type=str, default="",
        help="rescue API key (自定义或覆盖预设)"
    )

    args = parser.parse_args()

    # 设置默认 output_dir
    if args.output_dir is None:
        # 根据模型 + skill 配置生成不同输出目录
        model_label = args.model_name if args.model == "custom" else args.model
        suffix = "_with_skills" if args.use_skill else ""
        args.output_dir = str(DATA_ROOT / "bench_results" / f"{model_label}{suffix}")

    # 校验 custom 模型参数
    if args.model == "custom":
        if not args.model_name:
            parser.error("--model custom requires --model-name")
        if not args.base_url:
            parser.error("--model custom requires --base-url")

    return args


if __name__ == "__main__":
    args = parse_args()
    asyncio.run(main_async(args))
