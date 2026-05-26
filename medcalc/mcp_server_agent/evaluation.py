"""
1. 判断agent有没有选对正确的计算器，这个可以从最后的final answer进行提取。
2. 判断agent有没有从数据库中获得正确的患者数据，数据只能从数据库获得，所以可以从run_sql对应的结果进行提取。
3. 判断agent有没有最终正确的计算计算器的值，这个可以从最后的final answer进行提取

1. Determine if the agent selected the correct calculator. This is extracted from the final answer.
2. Determine if the agent retrieved the correct patient data from the database. Data must be obtained from the DB, so this is extracted from the run_sql results.
3. Determine if the agent calculated the final value correctly. This is extracted from the final answer.
"""
import os
import logging
import json
import asyncio
import argparse
import jsonlines
import pandas as pd
from tqdm import tqdm
from rich import print
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed

from agent.llm import MyOpenAILLM


class Args:
    """
    Configuration class to handle command-line arguments and system settings.
    """
    def parseargs(self):
        parser = argparse.ArgumentParser(description="M1-Env Agentic Hospital Simulation")

        parser.add_argument('--task_path', type=str, default="../step02_mcp_server_agent/task_118_1221_benchmark.jsonl")
        parser.add_argument("--max_workers", type=int, default=5)
        parser.add_argument("--stats_only", action="store_true",
                            help="If set, the script will only read the output file to compute statistical metrics without performing API evaluation.")

        # parser.add_argument("--model_name", type=int, default=16)
        # 12.11 eval
        parser.add_argument('--evaled_model', type=str, default="claude-opus-4-5")
        parser.add_argument('--data_root', type=str, default="../../outputs/bench_118")
        # parser.add_argument('--input_path', type=str, default=f"../../outputs/bench_118/{model_name}_results.jsonl")
        # parser.add_argument('--output_path', type=str, default=f"../../outputs/bench_118/{model_name}_results_1214_qwen3_evaled.jsonl")
        
        # parser.add_argument('--input_path', type=str, default=f"../../outputs/1212_test_qwen2.5-72b_results.jsonl")
        # parser.add_argument('--output_path', type=str, default=f"../../outputs/1212_test_qwen2.5-72b_results_qwen2.5_evaled.jsonl")
        
        # --- Model API Configurations ---
        
        # deepseek-v3.1
        # parser.add_argument('--model_name', type=str, default="DeepSeek-V3.1")
        # # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="MbWgO5VNyuO+bifkHYxucDpWvqUM8egT7In4Tw+D+m0=" )
        
        # # deepseek-v3.1
        parser.add_argument('--model_name', type=str, default="deepseek-v3-ep")
        parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        parser.add_argument("--api_key", type=str, default="")
        
        # # gpt-5.2
        # parser.add_argument('--model_name', type=str, default="gpt-5.2")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="<API_KEY>")
        
        # # deepseek-v3.1-fp8
        # parser.add_argument('--model_name', type=str, default="dsv3.1")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="<API_KEY>")
        
        # # qwen2.5-72b
        # parser.add_argument('--model_name', type=str, default="qwen2.5-72b")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="<API_KEY>")
        
        # # qwen2.5-72b
        # parser.add_argument('--model_name', type=str, default="qwen2.5-72b")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="<API_KEY>")
        
        # # Qwen3-235B-A22B
        # parser.add_argument('--model_name', type=str, default="Qwen3-235B-A22B")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="<API_KEY>")

        # # gpt-oss-120b
        # parser.add_argument('--model_name', type=str, default="gpt-oss-120b-bf16")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="<API_KEY>")
        
        # # gpt-oss-120b
        # parser.add_argument('--model_name', type=str, default="gpt-oss-120b")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="<API_KEY>")
        
        # # Qwen3-30B-A3B-Instruct-2507-FP8
        # parser.add_argument('--model_name', type=str, default="Qwen3-30B-A3B-Instruct-2507-FP8")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="<API_KEY>")
        
        # # gpt-5
        # parser.add_argument('--model_name', type=str, default="gpt-5")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="<API_KEY>")
        
        self.pargs = parser.parse_args()
        
        # Map parsed arguments to class attributes
        for key, value in vars(self.pargs).items():
            setattr(self, key, value)
            
    def __init__(self) -> None:
        self.parseargs()
        
        self.input_path = os.path.join(self.data_root, f"{self.evaled_model}_results.jsonl")
        self.output_path = os.path.join(self.data_root, f"{self.evaled_model}_results_{self.model_name}_evaled.jsonl")

        
# Initialize global arguments
args = Args()  



_LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'logs')
os.makedirs(_LOG_DIR, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] [%(name)s] [%(filename)s:%(lineno)d] %(levelname)s: %(message)s',
    filename=os.path.join(_LOG_DIR, 'evaluation.log'),
    filemode='w'
)
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


class Prompts:
    def __init__(self) -> None:
        
        self.extract_calcs_from_final_answer = """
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

        self.compare_clacs_list = """
You are a medical calculator evaluation expert. Please compare the intern doctor's calculator evaluation results with the ground truth (gt) and output structured JSON format results.

Task Description:
1. Compare whether each calculator's name matches (names may have slight differences, such as abbreviations, capitalization, etc., please identify intelligently)
2. Compare whether the calculation results of matched calculators are consistent
3. Count the number of calculators correctly used by the doctor and the number of correct results

Input Format:
- gt (ground truth): List containing correct calculator names and results
- doctor_results (doctor's results): List containing calculator names selected by the doctor and calculation results

Please output strictly according to the following JSON format, do not output any other content.

CRITICAL OUTPUT CARDINALITY RULE:
"comparison_details" MUST contain EXACTLY one entry per ground-truth (gt) calculator — same length as the gt list, in the same order as gt.
- Do NOT emit one entry per doctor_results item.
- If multiple doctor_results entries match the same gt calculator (e.g., the doctor restated the same score under different names like "GCS", "GCS-P", "GCS-Pupils Score"), pick the single best-matching doctor entry and emit only ONE row for that gt calculator.
- If no doctor_results entry matches a given gt calculator, still emit its row with name_matched=false, doctor_calculator_name="", result_matched=false.
- Therefore the count of name_matched=true entries CANNOT exceed len(gt), and the count of result_matched=true entries CANNOT exceed len(gt).

{
  "comparison_details": [
    {
      "gt_calculator_name": "Calculator name in ground truth",
      "doctor_calculator_name": "Calculator name used by doctor (if match found, else empty string)",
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

        self.extract_data_from_sql_action = """
You are a specialized assistant for analyzing database query execution steps. Please analyze the following execution steps and extract database query-related information.

Execution steps:
{INSERT_CONTENT_HERE}

Please analyze these steps and extract the following information:
For patient with ID {INSERT_ID_HERE}, considering only the fields specified in calculator_fields: {INSERT_FIELD_HERE}

1. Query Intent: Which fields from calculator_fields are being attempted to extract from the database?
2. Query Results: Among the attempted calculator_fields, which extractions succeeded and which failed?
   - Successfully extracted fields with their corresponding values
   - Failed extractions with detailed reasons for failure

Please output in JSON format only, without any additional explanation or text. Use the following structure:
{
  "query_intent": {
    "target_data": ["List of fields being extracted that exist in calculator_fields"],
    "target_table": "Target table name",
    "query_condition": "Description of query conditions"
  },
  "query_result": {
    "success": {
        "field_name": "value",
        ...
    },
    "failure": {
      "field_name": "failure_reason",
      ...
    }
  },
  "execution_status": "success/failure"
}

Note: Only include fields that are present in the provided calculator_fields list. Ignore any other fields that may appear in the query but are not in calculator_fields.
""".strip()

        self.sql_data_compare = """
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


async def process_task_async(item: dict) -> None:
    """
    Process a single data item through the evaluation pipeline.
    
    Args:
        item (dict): The input dictionary containing agent history and results.
    """

    result = {
        "task_id": item["task_id"],
        "patient_id": None,
        "process_success": item["process_success"],
        "final_calculators": [],
        "calculators_compare_result": {},
        "data_from_sql": [],
        "sql_data_compare_result": {},
        # "data_from_python": [],
        "tools_times": {
            "run_sql": 0,
            "run_python": 0,
            "search": 0,
            "fetch": 0
        }
    }
    
    # Initialize the LLM wrapper
    llm = MyOpenAILLM(args.model_name, args.base_url, args.api_key)
    prompts = Prompts()
    
    # Load specific task details from the ground truth file
    task_item = {}
    with jsonlines.open(args.task_path) as reader:
        for obj in reader:
            if obj["task_id"] == item["task_id"]:
                task_item = obj
                break
    # Raise error if the task ID is not found in the ground truth file
    if not task_item:
        raise KeyError(f"Task ID {item['task_id']} not found in task_path")
    
    result["patient_id"] = task_item["patient_id"]
    
    # --- Step 1: Extract final_calculators from the agent's answer ---
    try:
        final_answer = item.get("final_answer", "") or ""
        final_answer = str(final_answer)
        ans = await llm.generate_json(prompts.extract_calcs_from_final_answer
                           .replace("INSERT_CASE_HERE", final_answer))
        cleaned_ans = ans.strip().replace("```json", "").replace("```", "").strip()
        ans_dict = json.loads(cleaned_ans)
        # print("--- final_calculators ---")
        # print(ans_dict)
        result["final_calculators"] = ans_dict
        logger.info(f"Task {obj['task_id']} --- Extracting Final Calculators:\n\n{ans_dict}")
    except Exception as e:
        result["final_calculators"] = []
        logger.info(f"Error extracting final calculators: {e}")
    
    # --- Step 2: Compare extracted calculators with Ground Truth ---
    try:
        gt_calc = [
            {
                "name": c["name"], 
                "final_answer": "" if not c["final_answer"] else c["final_answer"]
            } 
            for c in task_item["patient_data"]["calculators"]
        ]
        doc_result = [{"name":c["name"], "full_name":c["full_name"], "value":c["value"]
                        , "unit":c["unit"]} for c in result["final_calculators"]]
        ans = await llm.generate_json(prompts.compare_clacs_list
                            .replace("INSERT_GT_HERE", json.dumps(gt_calc, ensure_ascii=False))
                            .replace("INSERT_RESULT_HERE", json.dumps(doc_result, ensure_ascii=False)))
        # print(ans)
        cleaned_ans = ans.strip().replace("```json", "").replace("```", "").strip()
        ans_dict = json.loads(cleaned_ans)
        # print("--- calculators compare---")
        # print(ans_dict)
        result["calculators_compare_result"] = ans_dict
        logger.info(f"Task {obj['task_id']} --- Comparing Calculators:\n\n{ans_dict}")
    except Exception as e:
        result["calculators_compare_result"] = {}
        logger.info(f"Error comparing calculators: {e}")
    
    
    # --- Step 3: Extract data from sql (Analyze SQL actions in history) ---
    cal_field_data = ""
    # Aggregate all required fields from ground truth calculators
    for c in task_item["patient_data"]["calculators"]:
        fields = ""
        for cal in c["inputs"]:
            fields += f"'field': {cal['field']};  "
        cal_field_data += "\n" + fields
    
    # Iterate through history to find SQL actions (ignoring the final answer step)
    action_list = item["history_list"][:-1]
    for i, step in enumerate(action_list):
        
        try:
            # Filter for SQL tools
            if "sql" in step["action"]["tool"]:
                pass
            else:
                continue
        
            ans = await llm.generate_json(prompts.extract_data_from_sql_action
                            .replace("INSERT_ID_HERE", result["patient_id"])
                            .replace("INSERT_CONTENT_HERE", json.dumps(step, ensure_ascii=False))
                            .replace("INSERT_FIELD_HERE", str(cal_field_data))
                            )
            cleaned_ans = ans.strip().replace("```json", "").replace("```", "").strip()
            ans_dict = json.loads(cleaned_ans)
            ans_dict["step"] = i+1
            # print("--- data_from_sql ---")
            # print(ans_dict)
            result["data_from_sql"].append(ans_dict)
            logger.info(f"Task {obj['task_id']} --- Analyzing SQL:\n\n{ans_dict}")
        except Exception as e:
            logger.info(f"Error analyzing SQL step {i}: {e}")
            
    # --- Step 4: Compare SQL data extracted with Ground Truth ---
    try:
        sql_data = ""
        for sql in result["data_from_sql"]:
            sql_data += "\n" + str(sql["query_result"]["success"])
        gt_data = ""
        for c in task_item["patient_data"]["calculators"]:
            for calc_input in c["inputs"]:
                field = {
                    "field": calc_input["field"],
                    "value": calc_input["value"]
                }
                gt_data += " " + str(field)
            gt_data += "\n"
        ans = await llm.generate_json(prompts.sql_data_compare
                            .replace("INSERT_GT_HERE", json.dumps(gt_data, ensure_ascii=False))
                            .replace("INSERT_RESULT_HERE", json.dumps(sql_data, ensure_ascii=False)))
        cleaned_ans = ans.strip().replace("```json", "").replace("```", "").strip()
        ans_dict = json.loads(cleaned_ans)
        # print("--- sql data compare---")
        # print(ans_dict)
        result["sql_data_compare_result"] = ans_dict
        logger.info(f"Task {obj['task_id']} --- Comparing SQL:\n\n{ans_dict}")
    except Exception as e:
        result["sql_data_compare_result"] = {}
        logger.info(f"Error comparing SQL data: {e}")
    
    # --- Step 5: Calculate tool usage frequency (tools_times) ---
    action_list = item["history_list"][:-1]
    tools_list = [a.get("action", {}).get("tool") for a in action_list]
    counts = Counter(tools_list)
    result["tools_times"]["run_sql"] = counts["run_read_only_sql"]
    result["tools_times"]["run_python"] = counts["run_python"]
    result["tools_times"]["search"] = counts["search"]
    result["tools_times"]["fetch"] = counts["fetch"]
    
    # close llm
    await llm.close()
    
    # Write the evaluated result to the output file
    with jsonlines.open(args.output_path, "a") as writer:
        writer.write(result)
    
    return


def main(item: dict) -> None:
    """
    Thread worker entry point
    """
    # 这里只调用一次 asyncio.run，为整个任务生命周期创建一个循环
    asyncio.run(process_task_async(item))


def analyze_evaluation_results():
    """
    Reads the evaluation JSONL file, calculates statistics for:
    1. Process Success Rate
    2. Calculator Selection Accuracy
    3. Calculator Calculation Accuracy
    4. SQL Data Extraction Accuracy
    5. Waste/Redundancy Rates
    6. Tool Usage Statistics
    
    Outputs a CSV file and prints a global summary.
    """
    detail_output_path = "./evaluation_detail.csv"
    summary_output_path = "./evaluation_summary.csv"
    
    data_rows = []
    
    # Check if file exists
    if not os.path.exists(args.output_path):
        print(f"Error: File not found at {args.output_path}")
        return

    with jsonlines.open(args.output_path) as reader:
        for obj in reader:
            # print(obj)
            
            # Load specific task details from the ground truth file
            task_item = {}
            with jsonlines.open(args.task_path) as reader:
                for item in reader:
                    if item["task_id"] == obj["task_id"]:
                        task_item = item
                        break
            # Raise error if the task ID is not found in the ground truth file
            if not task_item:
                raise KeyError(f"Task ID {obj['task_id']} not found in task_path")
            # print("==================== task item =========================")
            # print(task_item)
            
            # --- 1. Calculator Statistics ---
            # Structure matches the provided sample: 
            # "calculators_compare_result": { "summary": { "total_gt_calculators": ..., ... } }            
            total_gt_calcs = len(task_item["patient_data"]["calculators"])
            
            correct_id_calcs = 0
            correct_val_calcs = 0
            try:
                for res in obj["calculators_compare_result"]["comparison_details"]:
                    if res["name_matched"] == True:
                        correct_id_calcs += 1
                    if res["result_matched"] == True:
                        correct_val_calcs += 1
            except Exception as e:
                print(obj)
                raise e

            # correct_id_calcs = calc_summary.get('correctly_identified_calculators', 0)
            # correct_val_calcs = calc_summary.get('correctly_calculated_results', 0)
            extra_calcs_list = obj["calculators_compare_result"]["summary"]["extra_calculators"]
            extra_calcs_count = len(extra_calcs_list) if isinstance(extra_calcs_list, list) else 0
            missing_calcs_list = obj["calculators_compare_result"]["summary"]["missing_calculators"]

            # Calculate Rates (Handle division by zero)
            calc_selection_acc = (correct_id_calcs / total_gt_calcs) if total_gt_calcs > 0 else 0.0
            calc_value_acc = (correct_val_calcs / total_gt_calcs) if total_gt_calcs > 0 else 0.0
            
            # --- 2. SQL Data Statistics ---
            # Structure updated to match sample:

            sql_res = obj.get('sql_data_compare_result', {})
            sql_summary = sql_res.get('summary', {})
            
            # Updated keys
            total_gt_fields = sql_summary.get('gt_total', 0)
            sql_fully_matched = sql_summary.get('correct', 0)
            
            # Calculate Rates
            sql_accuracy = (sql_fully_matched / total_gt_fields) if total_gt_fields > 0 else 0.0
            
            # --- 3. Tool Usage Statistics ---
            tools = obj.get('tools_times', {})
            run_sql = tools.get('run_sql', 0)
            run_python = tools.get('run_python', 0)
            search = tools.get('search', 0)
            fetch = tools.get('fetch', 0)
            
            total_steps = run_sql + run_python + search + fetch + 1
            
            # --- Compile Row ---
            row = {
                "task_id": obj["task_id"],
                "success_rate": obj["process_success"],
                
                # Calculator Metrics
                "total_gt_calcs": total_gt_calcs,
                "correct_id_calcs": correct_id_calcs,
                "calc_selection_acc": round(calc_selection_acc, 4),
                "correct_val_calcs": correct_val_calcs,
                "calc_value_acc": round(calc_value_acc, 4),
                "extra_calcs_count": extra_calcs_count, # Waste metric
                
                # SQL Metrics
                "total_gt_fields": total_gt_fields,
                "sql_fully_matched": sql_fully_matched,
                "sql_extraction_acc": round(sql_accuracy, 4),
                
                # Tool Usage
                "tool_sql": run_sql,
                "tool_python": run_python,
                "tool_search": search,
                "tool_fetch": fetch,
                
                "total_steps": total_steps
            }
            data_rows.append(row)

    # --- Create DataFrame ---
    df = pd.DataFrame(data_rows)
    
    if df.empty:
        print("No valid data rows found to analyze.")
        return

    # --- Generate Global Statistics (Summary) ---
    summary = {
        "Total_Tasks": len(df),
        
        "Avg_Success_Rate": df['success_rate'].mean(),
        
        "Avg_Calc_Selection_Acc": df['calc_selection_acc'].mean(),
        "Avg_Calc_Value_Acc": df['calc_value_acc'].mean(),
        
        "Avg_SQL_Extraction_Acc": df['sql_extraction_acc'].mean(),
        
        "Avg_Extra_Calcs_Waste": df['extra_calcs_count'].mean(),
        
        "Avg_SQL_Calls": df['tool_sql'].mean(),
        "Avg_Python_Calls": df['tool_python'].mean(),
        "Avg_Search_Calls": df['tool_search'].mean(),
        "Avg_Fetch_Calls": df['tool_fetch'].mean(),
        
        "Avg_Steps": df['total_steps'].mean()
    }

    # --- Print to Console ---
    print("="*50)
    print("           EVALUATION STATISTICS SUMMARY           ")
    print("="*50)
    print(f"Total Tasks Processed: {summary['Total_Tasks']}")
    print("-" * 30)
    print(f"1. Process Success Rate:           {summary['Avg_Success_Rate']:.2%}")
    print(f"2. Calculator Selection Accuracy:  {summary['Avg_Calc_Selection_Acc']:.2%}")
    print(f"3. Calculator Value Accuracy:      {summary['Avg_Calc_Value_Acc']:.2%}")
    print(f"4. SQL Data Extraction Accuracy:   {summary['Avg_SQL_Extraction_Acc']:.2%}")
    print("-" * 30)
    print(f"5. Waste Metrics (Avg per task):")
    print(f"   - Extra Calculators Found:      {summary['Avg_Extra_Calcs_Waste']:.2f}")
    print("-" * 30)
    print(f"6. Tool Usage (Avg steps per task):")
    print(f"   - SQL:    {summary['Avg_SQL_Calls']:.2f}")
    print(f"   - Python: {summary['Avg_Python_Calls']:.2f}")
    print(f"   - Search: {summary['Avg_Search_Calls']:.2f}")
    print(f"   - Fetch:  {summary['Avg_Fetch_Calls']:.2f}")
    print("-" * 30)
    print(f"7. Total Steps:                    {summary['Avg_Steps']:.2f}")
    print("="*50)

    # --- Save Files ---
    
    # 1. Save detailed data
    df.to_csv(detail_output_path, index=False)
    print(f"\n[Detail] Detailed statistics saved to: {detail_output_path}")
    
    # 2. Save summary data
    summary_df = pd.DataFrame([summary])
    summary_df.to_csv(summary_output_path, index=False)
    print(f"[Summary] Aggregate statistics saved to: {summary_output_path}")
    
    
       
if __name__ == "__main__":
    
    if args.stats_only:
        analyze_evaluation_results()
        exit()
    
    with jsonlines.open(args.input_path) as reader:
        data = [obj for obj in reader]
    
    # print(data[4])
    # exit()
    # data = data[:1]
    print(f"Total data size: {len(data)}")
    # print(data)
    
    # --- Resume Logic ---
    # Check existing output file to skip already processed IDs
    processed_ids = []
    if os.path.exists(args.output_path):
        with jsonlines.open(args.output_path, "r") as reader:
            processed_ids = [obj["task_id"] for obj in reader]
    
    # Filter dataset to include only unprocessed items
    rest_data = [obj for obj in data if obj["task_id"] not in processed_ids]
    print(f"Remaining items to process: {len(rest_data)}")
    # print(rest_data)
    
    # --- Concurrent Execution ---
    # Use ThreadPoolExecutor to process data in parallel
    with ThreadPoolExecutor(max_workers = args.max_workers) as executor:
        futures = [executor.submit(main, d) for d in rest_data]

        # Iterate through completed futures with a progress bar
        for future in tqdm(as_completed(futures), total=len(rest_data)):
            try:
                future.result() 
            except Exception as e:
                # Log or print errors without stopping the entire batch
                print(f"Error processing data item: {e}")
                

