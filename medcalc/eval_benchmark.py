import argparse
import asyncio
import itertools
import json
import logging
import os
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

# ──────────────────────────── 路径配置 ────────────────────────────────────────

PROJECT_ROOT = Path(__file__).parent
MCP_AGENT_PATH = PROJECT_ROOT / "mcp_server_agent"
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(MCP_AGENT_PATH))

# ──────────────────────────── 模型配置 ────────────────────────────────────────

MODEL_PRESETS = {
    "glm": {
        "model_name": "glm-5.1",
        "base_url": "<MODEL_BASE_URL>",
        "api_key": "",
    }
}

# Round-robin counter for multi-endpoint presets
_endpoint_counter = itertools.count()

MAX_ITERATIONS_MSG = "Max iterations reached without a final answer."

# ──────────────────────────── 日志配置 ────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(name)s] [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


# ──────────────────────────── Prompts ─────────────────────────────────────────


class Prompts:
    """LLM-as-Judge prompt templates (from evaluation.py)."""

    extract_calcs_from_final_answer = """
You are a medical information extraction expert. Please identify and extract all medical calculators and their related values from the following text, outputting in JSON format.

Task Requirements:
1. Identify all medical calculators or scoring scales mentioned in the text
2. Extract each calculator's name, value, unit (if any), and clinical significance for the patient
3. If the text contains calculation processes or parameters, extract them as well

Output Format (JSON only, no additional content):
[
    {
      "name": "calculator_name",
      "full_name": "full name (if abbreviated)",
      "value": "numeric_value",
      "unit": "unit",
      "parameters": {
        "parameter_name": "parameter_value"
      },
      "interpretation": "clinical interpretation or significance",
      "context": "usage scenario in the original text"
    }
]

Important Notes:
- If the value is a range, preserve the complete range (e.g., "3-5")
- If any field information is unclear, mark it as "not specified"
- Maintain extraction accuracy; do not speculate or add information not present in the original text

Text to analyze:
{INSERT_CASE_HERE}
""".strip()

    compare_calcs_list = """
You are a medical calculator evaluation expert. Please compare the intern doctor's calculator evaluation results with the ground truth (gt) and output structured JSON format results.

Task Description:
1. Compare whether each calculator's name matches (names may have slight differences, such as abbreviations, capitalization, etc., please identify intelligently)
2. Compare whether the calculation results of matched calculators are consistent
3. Count the number of calculators correctly used by the doctor and the number of correct results

Input Format:
- gt (ground truth): List containing correct calculator names and results
- doctor_results (doctor's results): List containing calculator names selected by the doctor and calculation results

Please output strictly according to the following JSON format, do not output any other content:
{
  "comparison_details": [
    {
      "gt_calculator_name": "Calculator name in ground truth",
      "doctor_calculator_name": "Calculator name used by doctor (if match found)",
      "name_matched": true/false,
      "gt_result": "Ground truth result",
      "doctor_result": "Doctor's calculation result (if available)",
      "result_matched": true/false,
      "notes": "Remarks (e.g., names are similar but not exactly the same)"
    }
  ],
  "summary": {
    "total_gt_calculators": Total number of calculators,
    "correctly_identified_calculators": Number of correctly identified calculators,
    "correctly_calculated_results": Number of correct results,
    "missing_calculators": ["List of unidentified calculator names"],
    "extra_calculators": ["List of calculators additionally used by doctor"]
  }
}

Ground Truth:
{INSERT_GT_HERE}

Doctor Result:
{INSERT_RESULT_HERE}
""".strip()

    sql_data_compare = """
Compare the machine-extracted SQL data (sql_data) with the ground truth (gt) and output the comparison results in JSON format.

Task:
1. Identify which gt fields are covered in sql_data
2. For covered fields, determine if values match using the following flexible criteria:
   - Numerical values: Consider them matching if the core numeric value is the same, regardless of units, formatting, or additional descriptors (e.g., "0.08" matches "0.08 ng/mL")
   - Text values: Consider them matching if:
     - The gt_value is contained within or is a substring of the sql_value
     - The sql_value semantic meaning includes or encompasses the gt_value
     - For medical findings: if the sql_value contains the key finding mentioned in gt_value, even if sql_value provides more detail
   - Partial matches: If the essential information from gt_value is present in sql_value, consider it a match
3. Calculate overall extraction accuracy based on these flexible matching criteria

Important: Focus on whether the essential information is captured correctly, not on exact string matching. Medical data often varies in level of detail between sources.

Output JSON format only:
{
  "summary": {
    "gt_total": <number of fields in gt>,
    "extracted": <number of gt fields found in sql_data>,
    "correct": <number of fields with matching values>,
    "incorrect": <number of fields with wrong values>,
    "missing": <number of gt fields not found in sql_data>
  },
  "field_details": [
    {
      "field": "<field name>",
      "gt_value": "<value in gt>",
      "sql_value": "<value in sql_data or null if missing>",
      "match": true/false/null
    }
  ],
  "missing_fields": [<list of gt fields not extracted>],
  "incorrect_fields": [<list of fields with wrong values>]
}

Ground Truth (gt):
{INSERT_GT_HERE}

SQL Data (sql_data):
{INSERT_RESULT_HERE}
""".strip()


# ──────────────────────────── Messages 解析 ───────────────────────────────────


def parse_assistant_content(content: str) -> Optional[Dict]:
    """解析 assistant 消息中的 JSON 内容，返回 thought/action 或 thought/answer。"""
    if not content or not isinstance(content, str):
        return None
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        return None


def extract_tool_calls(messages: List[Dict]) -> List[Dict]:
    """
    从 messages 中提取所有 tool call 及对应的 tool result。

    返回: [{"tool": str, "arguments": dict, "result": str, "step": int}, ...]
    """
    tool_calls = []
    step = 0
    for i, msg in enumerate(messages):
        if msg.get("role") != "assistant":
            continue

        parsed = parse_assistant_content(msg.get("content", ""))
        if not parsed or "action" not in parsed:
            continue

        action = parsed["action"]
        if not isinstance(action, dict):
            continue
        tool_name = action.get("tool", "")
        arguments = action.get("arguments", {})
        step += 1

        # 找对应的 tool result（下一条 user 消息）
        result_str = ""
        if i + 1 < len(messages) and messages[i + 1].get("role") == "user":
            raw = messages[i + 1].get("content", "")
            if raw.startswith("Tool Result: "):
                result_str = raw[len("Tool Result: "):]
            elif raw.startswith("Error: ") or raw.startswith("System error: "):
                result_str = raw

        tool_calls.append({
            "tool": tool_name,
            "arguments": arguments,
            "result": result_str,
            "step": step,
        })

    return tool_calls


def extract_sql_data_from_messages(messages: List[Dict]) -> str:
    """
    从 messages 中提取所有 SQL 相关 tool call 的 result，拼接为字符串供 LLM 对比。

    筛选 tool: run_read_only_sql, describe_tables
    """
    tool_calls = extract_tool_calls(messages)
    sql_parts = []
    for tc in tool_calls:
        if tc["tool"] in ("run_read_only_sql", "describe_tables"):
            sql_parts.append(tc["result"])
    return "\n".join(sql_parts)


def count_steps_and_tokens(messages: List[Dict]) -> Tuple[int, int]:
    """
    统计交互轮数（assistant action 消息数）和生成 token 数（assistant content 字符数近似）。
    """
    steps = 0
    tokens = 0
    for msg in messages:
        if msg.get("role") != "assistant":
            continue
        content = msg.get("content", "")
        parsed = parse_assistant_content(content)
        if parsed and "action" in parsed:
            steps += 1
        tokens += len(content)
    return steps, tokens


# ──────────────────────────── 数据扫描 ────────────────────────────────────────


def scan_output_dir(output_dir: Path) -> List[Dict]:
    """
    扫描 run_benchmark.py 的输出目录，读取所有 scenario 下的 JSON 文件。

    返回: [{"data": dict, "scenario": str, "file_path": Path}, ...]
    """
    scenarios_dir = output_dir / "scenarios"
    if not scenarios_dir.exists():
        logger.error(f"Scenarios directory not found: {scenarios_dir}")
        return []

    items = []
    for scenario_dir in sorted(scenarios_dir.iterdir()):
        if not scenario_dir.is_dir() or scenario_dir.name.startswith('.'):
            continue
        for json_file in sorted(scenario_dir.glob("*.json")):
            try:
                data = json.loads(json_file.read_text(encoding="utf-8"))
                items.append({
                    "data": data,
                    "scenario": scenario_dir.name,
                    "file_path": json_file,
                })
            except Exception as e:
                logger.error(f"Failed to read {json_file}: {e}")

    return items


# ──────────────────────────── LLM 初始化 ──────────────────────────────────────


def create_llm(args):
    """根据参数创建 LLM 实例，支持多 endpoint 轮询。"""
    from mcp_server_agent.agent.llm import MyOpenAILLM

    if args.model == "custom":
        model_name = args.model_name
        base_url = args.base_url
        api_key = args.api_key
    else:
        preset = MODEL_PRESETS[args.model]
        model_name = preset["model_name"]
        api_key = preset.get("api_key", "") or args.api_key
        # 支持 base_urls 列表做 round-robin，否则用单个 base_url
        if "base_urls" in preset:
            idx = next(_endpoint_counter) % len(preset["base_urls"])
            base_url = preset["base_urls"][idx]
        else:
            base_url = preset["base_url"]

    return MyOpenAILLM(model_name, base_url, api_key, judge_mode=True)


# ──────────────────────────── 核心评估逻辑 ────────────────────────────────────


async def evaluate_subtask(
    item: Dict[str, Any],
    llm,
    prompts: Prompts,
    uses_skill: bool = False,
) -> Dict[str, Any]:
    """
    评估单个 subtask（一个 calc_N.json）。

    Args:
        uses_skill: 若为 True 且当前 subtask 没用过 run_read_only_sql/describe_tables,
                    EA 标记为 None (从均值中跳过). 因为 skill 流程会通过
                    `bash python scripts/main.py` 隐式跑 SQL, messages 里看不到.
                    不走 skill 时若没 SQL 调用即真失败, 仍判 EA=0.

    返回评估结果 dict，包含 TF/CS/EA/QP 及效率指标。
    """
    data = item["data"]
    scenario = item["scenario"]

    result = {
        "task_id": data.get("task_id", ""),
        "subtask_id": data.get("subtask_id", ""),
        "scenario": scenario,
        "calculator_name": data.get("calculator_name", ""),
        "calculator_order": data.get("calculator_order", 1),
        "patient_id": data.get("patient_id", ""),
    }

    messages = data.get("messages", [])
    bench_status = data.get("_bench_status", "error")
    final_answer = data.get("_bench_final_answer", "") or ""
    if not isinstance(final_answer, str):
        final_answer = json.dumps(final_answer, ensure_ascii=False)

    # ── TF: Task Fulfillment ──
    tf = (
        bench_status == "success"
        and final_answer != ""
        and MAX_ITERATIONS_MSG not in final_answer
    )
    result["TF"] = 1 if tf else 0

    # ── 效率指标 ──
    steps, tokens = count_steps_and_tokens(messages)
    result["steps"] = steps
    result["tokens"] = tokens

    # ── 如果 TF=0，后续指标无法计算，填 0；EA 仅在 use_skill 且无直 SQL 时标 None ──
    if not tf:
        result["CS"] = 0.0
        result["QP"] = 0.0
        result["calc_comparison"] = {}
        no_sql = not extract_sql_data_from_messages(messages).strip()
        if uses_skill and no_sql:
            result["EA"] = None
            result["sql_comparison"] = {"_skipped": "use_skill=True + no run_read_only_sql/describe_tables calls"}
        else:
            result["EA"] = 0.0
            result["sql_comparison"] = {}
        return result

    # ── CS + QP: Calculator Selection & Quantitative Precision ──
    # Step A: 从 final_answer 提取 calculator 列表
    extracted_calcs = []
    try:
        ans = await llm.generate_json(
            prompts.extract_calcs_from_final_answer.replace(
                "{INSERT_CASE_HERE}", final_answer
            )
        )
        cleaned = ans.strip().replace("```json", "").replace("```", "").strip()
        extracted_calcs = json.loads(cleaned)
    except Exception as e:
        logger.warning(f"Failed to extract calcs from {result['task_id']}: {e}")
        extracted_calcs = []

    # Step B: 与 GT 对比
    # 每个 subtask 只对应一个 calculator (按 calculator_order 匹配 patient_data.calculators[*].order)
    patient_data = data.get("patient_data", {})
    all_gt_calcs = patient_data.get("calculators", [])
    target_order = data.get("calculator_order")
    target_name = (data.get("calculator_name") or "").strip().lower()

    target_calc = None
    for c in all_gt_calcs:
        if target_order is not None and c.get("order") == target_order:
            target_calc = c
            break
    if target_calc is None and target_name:
        # fallback: 按 name 模糊匹配（去掉空格/标点后比较）
        import re as _re
        norm = lambda s: _re.sub(r"[^a-z0-9]", "", (s or "").lower())
        for c in all_gt_calcs:
            if norm(c.get("name", "")) == norm(target_name):
                target_calc = c
                break
    if target_calc is None:
        logger.warning(
            f"No matching GT calculator for {result['task_id']} "
            f"(order={target_order}, name={target_name!r})"
        )

    gt_calcs = []
    if target_calc is not None:
        gt_calcs.append({
            "name": target_calc.get("name", ""),
            "final_answer": target_calc.get("final_answer", "") or "",
        })

    calc_comparison = {}
    cs = 0.0
    qp = 0.0
    try:
        doc_result = [
            {
                "name": c.get("name", ""),
                "full_name": c.get("full_name", ""),
                "value": c.get("value", ""),
                "unit": c.get("unit", ""),
            }
            for c in extracted_calcs
        ]
        ans = await llm.generate_json(
            prompts.compare_calcs_list
            .replace("{INSERT_GT_HERE}", json.dumps(gt_calcs, ensure_ascii=False))
            .replace("{INSERT_RESULT_HERE}", json.dumps(doc_result, ensure_ascii=False))
        )
        cleaned = ans.strip().replace("```json", "").replace("```", "").strip()
        calc_comparison = json.loads(cleaned)

        total_gt = len(gt_calcs)
        if total_gt > 0:
            name_matched = sum(
                1 for d in calc_comparison.get("comparison_details", [])
                if d.get("name_matched") is True
            )
            result_matched = sum(
                1 for d in calc_comparison.get("comparison_details", [])
                if d.get("result_matched") is True
            )
            cs = name_matched / total_gt
            qp = result_matched / total_gt
    except Exception as e:
        logger.warning(f"Failed to compare calcs for {result['task_id']}: {e}")

    result["CS"] = round(cs, 4)
    result["QP"] = round(qp, 4)
    result["calc_comparison"] = calc_comparison

    # ── EA: Evidence Acquisition ──
    # 从 messages 提取 run_read_only_sql / describe_tables 的 result.
    # 注意: 走 skill 流程时模型会通过 `bash python scripts/main.py` 让脚本内部跑
    # SQL, 这种 SQL 对 messages 不可见. 仅当 uses_skill=True 时把这类 case
    # 标记为 N/A; 不走 skill 的 case 没调 SQL 即真失败, 仍按 0 处理.
    sql_data = extract_sql_data_from_messages(messages)

    if not sql_data.strip():
        if uses_skill:
            result["EA"] = None
            result["sql_comparison"] = {"_skipped": "use_skill=True + no run_read_only_sql/describe_tables calls"}
            return result
        # 不走 skill: 没拿到证据, EA 真为 0
        result["EA"] = 0.0
        result["sql_comparison"] = {}
        return result

    # 构建 GT inputs 字符串 (只取当前 subtask 对应的 calculator)
    gt_inputs = []
    if target_calc is not None:
        for inp in target_calc.get("inputs", []):
            gt_inputs.append({"field": inp.get("field", ""), "value": inp.get("value", "")})

    sql_comparison = {}
    ea = 0.0
    try:
        gt_str = json.dumps(gt_inputs, ensure_ascii=False)
        ans = await llm.generate_json(
            prompts.sql_data_compare
            .replace("{INSERT_GT_HERE}", gt_str)
            .replace("{INSERT_RESULT_HERE}", json.dumps(sql_data, ensure_ascii=False))
        )
        cleaned = ans.strip().replace("```json", "").replace("```", "").strip()
        sql_comparison = json.loads(cleaned)

        summary = sql_comparison.get("summary", {})
        gt_total = summary.get("gt_total", 0)
        correct = summary.get("correct", 0)
        if gt_total > 0:
            ea = correct / gt_total
    except Exception as e:
        logger.warning(f"Failed to compare SQL data for {result['task_id']}: {e}")

    result["EA"] = round(ea, 4)
    result["sql_comparison"] = sql_comparison

    return result


async def process_subtask_async(item: Dict, llm, prompts: Prompts, uses_skill: bool = False) -> Dict:
    """单线程异步处理一个 subtask。"""
    return await evaluate_subtask(item, llm, prompts, uses_skill=uses_skill)


def process_subtask_sync(item: Dict, args) -> Dict:
    """同步入口，用于 ThreadPoolExecutor。"""
    llm = create_llm(args)
    prompts = Prompts()
    uses_skill = getattr(args, "uses_skill", False)
    try:
        return asyncio.run(process_subtask_async(item, llm, prompts, uses_skill=uses_skill))
    finally:
        try:
            asyncio.run(llm.close())
        except Exception as e:
            logger.warning(f"llm.close() raised, ignored: {e}")


# ──────────────────────────── 统计汇总 ────────────────────────────────────────


def _mean_skip_none(xs):
    """均值, 跳过 None; 全 None 返回 None."""
    vals = [x for x in xs if x is not None]
    return (sum(vals) / len(vals)) if vals else None


def aggregate_results(results: List[Dict]) -> Dict[str, Any]:
    """汇总评估结果，计算各维度指标。EA 跳过 None (没用直 SQL 的 case)."""
    if not results:
        return {}

    n = len(results)
    avg_tf = sum(r["TF"] for r in results) / n
    avg_cs = sum(r["CS"] for r in results) / n
    avg_ea = _mean_skip_none([r["EA"] for r in results])
    ea_applicable = sum(1 for r in results if r["EA"] is not None)
    avg_qp = sum(r["QP"] for r in results) / n
    avg_steps = sum(r["steps"] for r in results) / n
    avg_tokens = sum(r["tokens"] for r in results) / n

    # 按 scenario 聚合
    scenario_metrics = defaultdict(list)
    for r in results:
        scenario_metrics[r["scenario"]].append(r)

    scenario_summary = {}
    for scenario, items in scenario_metrics.items():
        k = len(items)
        scenario_summary[scenario] = {
            "count": k,
            "TF": sum(r["TF"] for r in items) / k,
            "CS": sum(r["CS"] for r in items) / k,
            "EA": _mean_skip_none([r["EA"] for r in items]),
            "EA_applicable": sum(1 for r in items if r["EA"] is not None),
            "QP": sum(r["QP"] for r in items) / k,
            "Avg_Steps": sum(r["steps"] for r in items) / k,
            "Avg_Tokens": sum(r["tokens"] for r in items) / k,
        }

    return {
        "total_subtasks": n,
        "total_scenarios": len(scenario_metrics),
        "TF": round(avg_tf * 100, 1),
        "CS": round(avg_cs * 100, 1),
        "EA": round(avg_ea * 100, 1) if avg_ea is not None else None,
        "EA_applicable_subtasks": ea_applicable,
        "QP": round(avg_qp * 100, 1),
        "Avg_Steps": round(avg_steps, 1),
        "Avg_Tokens": round(avg_tokens, 0),
        "scenario_summary": scenario_summary,
    }


def print_summary(summary: Dict, model_label: str):
    """打印论文格式的评估摘要。"""
    print("\n" + "=" * 60)
    print("EVALUATION SUMMARY")
    print("=" * 60)
    print(f"Model: {model_label}")
    print(f"Scenarios: {summary['total_scenarios']}  |  Subtasks: {summary['total_subtasks']}")
    print()
    print("Task Performance:")
    print(f"  TF (Task Fulfillment):       {summary['TF']:.1f}%")
    print(f"  CS (Calculator Selection):   {summary['CS']:.1f}%")
    ea_val = summary.get('EA')
    ea_n = summary.get('EA_applicable_subtasks', 0)
    if ea_val is None:
        print(f"  EA (Evidence Acquisition):   N/A  (0 subtasks called run_read_only_sql)")
    else:
        print(f"  EA (Evidence Acquisition):   {ea_val:.1f}%  (over {ea_n}/{summary['total_subtasks']} subtasks that called run_read_only_sql)")
    print(f"  QP (Quantitative Precision): {summary['QP']:.1f}%")
    print()
    print("Efficiency:")
    print(f"  Avg Steps:  {summary['Avg_Steps']:.1f}")
    print(f"  Avg Tokens: {summary['Avg_Tokens']:.0f}")
    print("=" * 60)


def _overall(parts):
    """从 (TF, CS, EA, QP) 计算 Overall, 跳过 None. 全 None 返回 None."""
    vals = [p for p in parts if p is not None]
    return (sum(vals) / len(vals)) if vals else None


def save_results(results: List[Dict], summary: Dict, output_dir: Path):
    """保存评估结果到文件。"""
    # 逐 case 行
    detail_rows = []
    for r in results:
        ovr = _overall([r["TF"], r["CS"], r["EA"], r["QP"]])
        detail_rows.append({
            "task_id": r["task_id"],
            "subtask_id": r.get("subtask_id", ""),
            "scenario": r["scenario"],
            "calculator_name": r["calculator_name"],
            "calculator_order": r.get("calculator_order", 1),
            "patient_id": r.get("patient_id", ""),
            "TF": r["TF"],
            "CS": r["CS"],
            "EA": "" if r["EA"] is None else r["EA"],
            "QP": r["QP"],
            "Overall": "" if ovr is None else round(ovr, 4),
            "steps": r["steps"],
            "tokens": r["tokens"],
        })

    # overall 汇总行 (汇总后的 EA 可能是 None, 此时 Overall 用 TF/CS/QP 三项)
    s_ovr = _overall([summary["TF"], summary["CS"], summary["EA"], summary["QP"]])
    overall_row = {
        "task_id": "OVERALL",
        "subtask_id": "",
        "scenario": "",
        "calculator_name": "",
        "calculator_order": "",
        "patient_id": "",
        "TF": summary["TF"],
        "CS": summary["CS"],
        "EA": "" if summary["EA"] is None else summary["EA"],
        "QP": summary["QP"],
        "Overall": "" if s_ovr is None else round(s_ovr, 1),
        "steps": summary["Avg_Steps"],
        "tokens": summary["Avg_Tokens"],
    }
    detail_rows.append(overall_row)

    detail_df = pd.DataFrame(detail_rows)
    detail_path = output_dir / "eval_detail.csv"
    detail_df.to_csv(detail_path, index=False)
    logger.info(f"Detail + Overall saved to: {detail_path}")

    # 汇总 JSON
    summary_path = output_dir / "eval_summary.json"
    summary_copy = {k: v for k, v in summary.items() if k != "scenario_summary"}
    summary_copy["Overall"] = None if s_ovr is None else round(s_ovr, 1)
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary_copy, f, ensure_ascii=False, indent=2)
    logger.info(f"Summary saved to: {summary_path}")

    # 按 scenario 的 CSV
    scenario_rows = []
    for scenario, metrics in summary.get("scenario_summary", {}).items():
        row = {"scenario": scenario}
        # EA 可能是 None, 替换为空串便于 CSV 阅读
        row.update({k: ("" if v is None else v) for k, v in metrics.items()})
        ovr = _overall([metrics["TF"], metrics["CS"], metrics["EA"], metrics["QP"]])
        row["Overall"] = "" if ovr is None else round(ovr, 4)
        scenario_rows.append(row)
    if scenario_rows:
        scenario_df = pd.DataFrame(scenario_rows)
        scenario_path = output_dir / "eval_by_scenario.csv"
        scenario_df.to_csv(scenario_path, index=False)
        logger.info(f"Scenario breakdown saved to: {scenario_path}")


# ──────────────────────────── 主函数 ──────────────────────────────────────────


def analyze_from_eval_results(eval_results_path: Path, output_dir: Path):
    """从已有的 eval_results.jsonl 读取结果，只做统计。"""
    import jsonlines

    results = []
    with jsonlines.open(eval_results_path) as reader:
        for obj in reader:
            results.append(obj)

    summary = aggregate_results(results)
    model_label = output_dir.name
    print_summary(summary, model_label)
    save_results(results, summary, output_dir)


async def main_async(args):
    output_dir = Path(args.output_dir)
    if not output_dir.exists():
        logger.error(f"Output directory not found: {output_dir}")
        return

    eval_results_path = output_dir / "eval_results.jsonl"

    # ── Stats-only 模式 ──
    if args.stats_only:
        if not eval_results_path.exists():
            logger.error(f"No eval_results.jsonl found at {eval_results_path}")
            return
        analyze_from_eval_results(eval_results_path, output_dir)
        return

    # ── 检测本轮 benchmark 是否走 skill 流程 (从 bench_meta.json 读 use_skill) ──
    # 走 skill 的 case 模型可能通过 `bash python scripts/main.py` 隐式跑 SQL,
    # 这种 SQL 对 messages 不可见 → EA 标 N/A 而不是 0;
    # 不走 skill 的 case 模型必须直接调 run_read_only_sql, 没调即真失败, 按 0 算.
    bench_meta_path = output_dir / "bench_meta.json"
    uses_skill = False
    if bench_meta_path.exists():
        try:
            meta = json.loads(bench_meta_path.read_text(encoding="utf-8"))
            uses_skill = bool(meta.get("use_skill", False))
            model_str = meta.get("model", "") or meta.get("model_name", "") or "?"
            logger.info(f"Detected model='{model_str}' use_skill={uses_skill} "
                        f"({'EA will skip subtasks without direct SQL (skill flow may hide SQL in bash)' if uses_skill else 'EA computed for all subtasks (no skill flow)'})")
        except Exception as e:
            logger.warning(f"Failed to read bench_meta.json: {e}; assuming use_skill=False")
    args.uses_skill = uses_skill

    # ── 扫描输出目录 ──
    logger.info("Scanning benchmark output directory...")
    items = scan_output_dir(output_dir)
    if not items:
        logger.error("No benchmark results found.")
        return

    logger.info(f"Found {len(items)} subtasks across scenarios")

    # ── Resume 逻辑 ──
    processed_ids = set()
    if args.resume and eval_results_path.exists():
        import jsonlines
        with jsonlines.open(eval_results_path) as reader:
            for obj in reader:
                key = f"{obj.get('task_id','')}_{obj.get('subtask_id','')}"
                processed_ids.add(key)
        logger.info(f"Resuming: {len(processed_ids)} subtasks already evaluated")

    items = [
        it for it in items
        if f"{it['data'].get('task_id','')}_{it['data'].get('subtask_id','')}" not in processed_ids
    ]
    logger.info(f"Remaining: {len(items)} subtasks to evaluate")

    if args.limit and args.limit > 0:
        items = items[:args.limit]
        logger.info(f"Limit applied: evaluating {len(items)} subtasks")

    if not items:
        logger.info("All subtasks already evaluated. Use --stats-only to view results.")
        return

    # ── 并行评估 ──
    results = list(processed_ids)  # placeholder; we'll collect properly below
    # 重新加载已有结果
    all_results = []
    if args.resume and eval_results_path.exists():
        import jsonlines
        with jsonlines.open(eval_results_path) as reader:
            for obj in reader:
                all_results.append(obj)

    from tqdm import tqdm

    logger.info(f"Starting evaluation with {args.num_workers} workers, model={args.model}...")
    with ThreadPoolExecutor(max_workers=args.num_workers) as executor:
        futures = {executor.submit(process_subtask_sync, item, args): item for item in items}
        for future in tqdm(as_completed(futures), total=len(items), desc="Evaluating"):
            item = futures[future]
            sid = item["data"].get("subtask_id", "?")
            try:
                eval_result = future.result()
                all_results.append(eval_result)
                # 实时写入
                with open(eval_results_path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(eval_result, ensure_ascii=False) + "\n")
            except Exception as e:
                logger.exception(f"Error evaluating subtask {sid}: {e}")

    # ── 汇总输出 ──
    summary = aggregate_results(all_results)
    model_label = output_dir.name
    print_summary(summary, model_label)
    save_results(all_results, summary, output_dir)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Benchmark Evaluation - Compute TF/CS/EA/QP metrics for run_benchmark.py output"
    )

    # ── 输入配置 ──
    parser.add_argument(
        "--output-dir", type=str, required=True,
        help="run_benchmark.py 的输出目录"
    )

    # ── 模型配置 ──
    model_group = parser.add_argument_group("Model Configuration")
    model_group.add_argument(
        "--model", type=str, default="qwen36-27b-judger",
        choices=["glm", "qwen36-27b-judger", "custom"],
        help="LLM-as-Judge 模型预设 (默认: glm)"
    )
    model_group.add_argument(
        "--model-name", type=str, default=None,
        help="自定义模型名称 (--model custom 时)"
    )
    model_group.add_argument(
        "--base-url", type=str, default=None,
        help="自定义 API base URL (--model custom 时)"
    )
    model_group.add_argument(
        "--api-key", type=str, default="",
        help="API key"
    )

    # ── 运行配置 ──
    run_group = parser.add_argument_group("Run Configuration")
    run_group.add_argument(
        "--num-workers", type=int, default=4,
        help="并行 worker 数量 (默认: 4)"
    )
    run_group.add_argument(
        "--stats-only", action="store_true",
        help="只统计已有 eval 结果，不调用 LLM"
    )
    run_group.add_argument(
        "--resume", action="store_true",
        help="跳过已评估的 subtask"
    )
    run_group.add_argument(
        "--limit", type=int, default=0,
        help="最多评估的 subtask 数量 (0=全部)"
    )

    args = parser.parse_args()

    if args.model == "custom":
        if not args.model_name:
            parser.error("--model custom requires --model-name")
        if not args.base_url:
            parser.error("--model custom requires --base-url")

    return args


if __name__ == "__main__":
    args = parse_args()
    asyncio.run(main_async(args))
