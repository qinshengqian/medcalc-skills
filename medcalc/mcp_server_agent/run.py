import os
import argparse
import asyncio
import logging
import jsonlines

from tqdm import tqdm
from rich import print

from mymcp.manager_one4all import MCPManager
from agent.llm import MyOpenAILLM
from agent.react import ReAct


proxy_url = "<MODEL_BASE_URL>"

os.environ["http_proxy"] = proxy_url
os.environ["https_proxy"] = proxy_url
os.environ["all_proxy"] = proxy_url # 部分库识别这个
# 可选：防止本地 localhost 的流量也走代理（导致连接不上 MCP Server）
os.environ["no_proxy"] = "localhost,127.0.0.1,0.0.0.0"

class Args:
    def parseargs(self):
        parser = argparse.ArgumentParser()
        
        # --- data ---
        parser.add_argument('--input_path', type=str, default="./task_118_1221_benchmark.jsonl")
        parser.add_argument("--l", type=int, default=0)
        parser.add_argument("--r", type=int, default=None)
        parser.add_argument("--max_workers", type=int, default=1)
        
        # --- llm model ---
        parser.add_argument('--llm_api_test', action='store_true')
        parser.add_argument("--think_switch", type=int, default=0)
        
        
        # parser.add_argument('--model_name', type=str, default="Qwen3-30B-A3B-Instruct-2507-FP8")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="<API_KEY>")
        
        # # gpt-oss-120b
        # parser.add_argument('--model_name', type=str, default="gpt-oss-120b-bf16")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="<API_KEY>")
        
        # # deepseek-v3.1
        # parser.add_argument('--model_name', type=str, default="deepseek-v3-ep")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="")
        
        # # deepseek-v3.1-fp8
        # parser.add_argument('--model_name', type=str, default="dsv3.1")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="<API_KEY>")
        
        # Qwen3-235B-A22B
        parser.add_argument('--model_name', type=str, default="Qwen3-235B-A22B")
        parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        parser.add_argument("--api_key", type=str, default="<API_KEY>")

        
        # # qwen3-vl-235b
        # parser.add_argument('--model_name', type=str, default="Qwen3-VL-235B-A22B-Instruct")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="<API_KEY>")
        
        # # qwen3-next
        # parser.add_argument('--model_name', type=str, default="qwen3-next")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="<API_KEY>")
        
        # # qwen2.5-72b
        # parser.add_argument('--model_name', type=str, default="qwen2.5-72b")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="<API_KEY>")
        
        # # qwen2.5-vl-72b
        # parser.add_argument('--model_name', type=str, default="qwen2.5-vl-72b")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="<API_KEY>")
        
        # # gpt-5
        # parser.add_argument('--model_name', type=str, default="gpt-5-high")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="<API_KEY>")
        
        # # gpt-5
        # parser.add_argument('--model_name', type=str, default="gemini-3-pro-preview")
        # # parser.add_argument('--model_name', type=str, default="gpt-5")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="<API_KEY>")
        # # parser.add_argument("--api_key", type=str, default="<API_KEY>")
        
        # # qwen3-8b
        # parser.add_argument('--model_name', type=str, default="Qwen3-8B")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="<API_KEY>")
        
        # qwen2.5-7b-ins
        # parser.add_argument('--model_name', type=str, default="Qwen2.5-7B-Instruct")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="<API_KEY>")
        
        # # Qwen3-4B-Instruct-2507
        # parser.add_argument('--model_name', type=str, default="Qwen3-4B-Instruct-2507")
        # parser.add_argument("--base_url", type=str, default="<MODEL_BASE_URL>")
        # parser.add_argument("--api_key", type=str, default="<API_KEY>")
        
        # --- Agent ---
        parser.add_argument("--max_iterations", type=int, default=80)
        parser.add_argument("--prompt_path", type=str, default="./agent/react_prompt.j2")
        parser.add_argument(
            "--agent_type",
            type=str,
            default="react",
            choices=["react", "reflection"],
            help="Agent type: 'react' or 'reflection'"
        )
        parser.add_argument(
            "--reflection_prompt_path",
            type=str,
            default="./agent/reflection_prompt.j2"
        )
        
        # --- MCP ---
        parser.add_argument('--mcp_test', action='store_true')
        parser.add_argument("--config_path", type=str, default="./mymcp/servers_config.json")
        
        self.pargs = parser.parse_args()
        for key, value in vars(self.pargs).items():
            setattr(self, key, value)

    def __init__(self) -> None:
        self.parseargs()
        if self.agent_type == "reflection":
            self.output_path = f"../../outputs/bench_118/{self.model_name}_reflection_results.jsonl"
        elif self.think_switch == 0:
            self.output_path = f"../../outputs/bench_118/{self.model_name}_results.jsonl"
        elif self.think_switch == 1:
            self.output_path = f"../../outputs/bench_118/{self.model_name}_think_results.jsonl"
        elif self.think_switch == -1:
            self.output_path = f"../../outputs/bench_118/{self.model_name}_nonthink_results.jsonl"
        # self.output_path = f"../../outputs/{self.model_name}_results.jsonl"

args = Args()  


logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] [%(name)s] [%(filename)s:%(lineno)d] %(levelname)s: %(message)s',
    filename=f"./logs/run_{args.model_name}_bench_1223.log",
    filemode='w'
)
logger = logging.getLogger(__name__)
logger.setLevel(logging.INFO)


async def run_single_task(data_item: dict, args: Args, mcp: "MCPManager", llm: "MyOpenAILLM", semaphore: asyncio.Semaphore):
    """
    包装函数：用于控制并发量 (Semaphore) 和异常处理
    """
    async with semaphore:  # 限制同时运行的任务数量
        try:
            # 初始化 Agent
            if args.agent_type == "react":
                agent = ReAct(mcp, llm, args.max_iterations, args.prompt_path, use_skill=True)
            else:  # reflection
                from agent.react_reflection import ReActWithReflection
                agent = ReActWithReflection(
                    mcp, llm,
                    args.max_iterations,
                    args.prompt_path,
                    args.reflection_prompt_path,
                    use_skill=True
                )

            # 从数据中提取必要信息
            # 优先使用 current_state_question，否则使用 removed_fuzzy
            question = data_item.get("current_state_question")
            if not question:
                question = f"I am assessing the patient with patient_id '{data_item.get('patient_id', 'unknown')}'. Please explicitly identify and use applicable medical calculators to quantify the assessment. Show the calculated results. \n\n" + data_item.get("removed_fuzzy", "")

            # 获取已完成的计算器列表
            calcs_up_to_now = data_item.get("calcs_up_to_now", [])

            # 获取历史 messages（用于学习创建新 skill）
            history_messages = data_item.get("messages", [])

            # 获取之前计算器的结果
            previous_calc_results = data_item.get("previous_calc_results", "")

            # 调用 agent
            final_answer = await agent.run(
                question=question,
                calcs_up_to_now=calcs_up_to_now,
                history_messages=history_messages,
                previous_calc_results=previous_calc_results
            )

            # 构建返回结果
            result = {
                "task_id": data_item.get("task_id", "unknown"),
                "process_success": 1,
                "final_answer": final_answer,
                "messages": agent.get_messages(),
                "history_list": agent.agent_outputs,
                "failed_response": agent.failed_response,
                "calcs_up_to_now": calcs_up_to_now
            }
            return result

        except Exception as e:
            logger.error(f"Error processing ID {data_item.get('task_id')}: {e}")

            result = {
                "task_id": data_item.get("task_id", "unknown"),
                "process_success": 0,
                "final_answer": None,
                "messages": agent.get_messages() if 'agent' in dir() else [],
                "history_list": agent.agent_outputs if 'agent' in dir() else [],
                "failed_response": agent.failed_response if 'agent' in dir() else None,
                "calcs_up_to_now": data_item.get("calcs_up_to_now", [])
            }
            return result


async def main():
    # --- Data Reading ---
    with jsonlines.open(args.input_path, "r") as reader:
        data = [obj for obj in reader]
    print(f"Total data size: {len(data)}")
    
    # 过滤已处理的数据
    processed_ids = set()
    if os.path.exists(args.output_path):
        with jsonlines.open(args.output_path, "r") as reader:
            processed_ids = {obj["task_id"] for obj in reader}
            
    rest_data = [obj for obj in data if obj["task_id"] not in processed_ids]
    rest_data = rest_data[args.l: args.r]
    print(f"Remaining data size: {len(rest_data)}")
    
    # --- 初始化依赖 ---
    mcp = MCPManager(args.config_path)
    await mcp.initialize()
    llm = MyOpenAILLM(args.model_name, args.base_url, args.api_key, args.think_switch)
    
    # --- 核心：使用 Semaphore 控制并发 ---
    # 创建信号量，限制并发数为 args.max_workers
    sem = asyncio.Semaphore(args.max_workers)
    
    tasks = []
    for item in rest_data:
        # 创建任务列表
        task = run_single_task(item, args, mcp, llm, sem)
        tasks.append(task)

    # --- 执行并写入 ---
    # 使用 tqdm 包装 asyncio.as_completed 来显示进度
    # 注意：这里我们边执行边写入文件，防止程序崩溃导致数据丢失
    
    print(f"Starting execution with {args.max_workers} parallel workers...")
    
    with jsonlines.open(args.output_path, mode='a') as writer:
        # 使用 tqdm 监控异步任务完成情况
        for coro in tqdm(asyncio.as_completed(tasks), total=len(tasks)):
            result = await coro
            
            writer.write(result)


async def mcp_test():
    print("\n 开始 MCP Manager 集成测试...\n")

    # 1. 初始化 Manager
    try:
        manager = MCPManager(args.config_path)
        await manager.initialize()
    except Exception as e:
        print(f"❌ 配置文件加载失败: {e}")
        return
    
    tools = await manager.list_tools()
    print(tools)
    
    
    # --- 测试 1: Google Search ---
    print("--------------------------------------------------")
    print("🔎 测试 Server: google_search")
    try:
        # A. 获取工具列表
        print("   正在获取工具列表...")
        tools = await manager.list_tools("google_search")
        tool_names = [t.name for t in tools["google_search"]]
        print(f"   ✅ 发现工具: {tool_names}")

        # B. 执行工具 (search)
        if "search" in tool_names:
            print("   正在执行工具 'search' (query='Dog')...")
            result = await manager.execute(
                server_name="google_search",
                tool_name="search",
                arguments={"query": "dog"}
            )
            # 截取部分结果打印，避免刷屏
            result_str = str(result)
            print(f"   ✅ 执行成功! 结果预览: {result_str[:500]}...")
        else:
            print("   ⚠️ 未找到 'search' 工具")

    except Exception as e:
        print(f"   ❌ Google Search 测试失败: {e}")
    
    result = await manager.execute(
        server_name="google_search",
        tool_name="fetch",
        arguments={"url": "https://www.mdcalc.com/calc/3836/fisher-grading-scale-subarachnoid-hemorrhage-sah"}
    )
    # 截取部分结果打印，避免刷屏
    result_str = str(result)
    print(f"   ✅ 执行成功! 结果预览: {result_str[:500]}...")


    # --- 测试 2: Python Executor ---
    print("\n--------------------------------------------------")
    print("🐍 测试 Server: python_executor")
    try:
        # A. 获取工具列表
        print("   正在获取工具列表...")
        tools = await manager.list_tools("python_executor")
        tool_names = [t.name for t in tools["python_executor"]]
        print(f"   ✅ 发现工具: {tool_names}")

        # B. 执行工具 (run_python)
        if "run_python" in tool_names:
            code_snippet = "import math; print(f'Sqrt of 144 is {math.sqrt(144)}')"
            print(f"   正在执行工具 'run_python'...")
            result = await manager.execute(
                server_name="python_executor",
                tool_name="run_python",
                arguments={"code": code_snippet}
            )
            # mcp 库返回的结果通常包含 content 列表，这里直接打印
            print(f"   ✅ 执行结果:\n{result}")
        else:
            print("   ⚠️ 未找到 'run_python' 工具")

    except Exception as e:
        print(f"   ❌ Python Executor 测试失败: {e}")


    # --- 测试 3: Postgres Executor ---
    print("\n--------------------------------------------------")
    print("🐘 测试 Server: postgres_executor")
    try:
        # A. 获取工具列表
        print("   正在获取工具列表...")
        tools = await manager.list_tools("postgres_executor")
        tool_names = [t.name for t in tools["postgres_executor"]]
        print(f"   ✅ 发现工具: {tool_names}")

        # B. 执行工具 (run_read_only_sql)
        # 注意：这需要你的本地 Postgres 数据库正常运行且配置正确
        if "run_read_only_sql" in tool_names:
            # 使用一个非常简单的 SQL 测试连接
            # sql_query = "SELECT 1 as connection_test, version();"
            # sql_query = "SELECT schema_name FROM information_schema.schemata;"
            # SET search_path TO step0_mimiciv_sample;
            # sql_query = "SELECT * FROM patient_information LIMIT 5;"
            # sql_query = "SELECT lr.test_item_name, lr.test_result, lr.unit, lr.report_time FROM laboratory_result lr WHERE lr.patient_id = 'PAT20240001' AND lr.test_item_name IN ('Bilirubin', 'Albumin', 'INR', 'Creatinine') ORDER BY lr.report_time DESC LIMIT 5;"
            # sql_query = "SELECT * FROM admission_record WHERE patient_id = 'P002_024d4ec3';\nSELECT * FROM admission_record WHERE patient_id = 'P002_024d4ec3';"
            # sql_query = "SELECT * FROM admission_record WHERE patient_id = 'P000944_297f6c67';"
            # sql_query = "SELECT * FROM patient_information WHERE patient_id = 'P004_5e9098ea';"
            sql_query = "SELECT * FROM laboratory_result WHERE patient_id = 'P004_5e9098ea' LIMIT 1;"
            print(f"   正在执行 SQL: {sql_query}")
            
            result = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={"query": sql_query}
            )
            print(f"   ✅ 执行结果:\n{result}")
        else:
            print("   ⚠️ 未找到 'run_read_only_sql' 工具")
            
        
        result = await manager.execute(
            server_name="postgres_executor",
            tool_name="list_tables",
            arguments={}
        )
        print(f"   ✅ 执行结果:\n{result}")

    except Exception as e:
        print(f"   ❌ Postgres 测试失败 (可能是数据库未连接): {e}")

    print("\n🏁 测试结束。")
    
    
if __name__ == "__main__":
    
    
    if args.llm_api_test:
        async def llm_api_test():
            llm = MyOpenAILLM(args.model_name, args.base_url, args.api_key, args.think_switch)
            messages = [{"role": "user", "content": "Hello, introduce yourself briefly."}]
            res = await llm.generate(messages)
            print(res)
        asyncio.run(llm_api_test())
    elif args.mcp_test:
        asyncio.run(mcp_test())
    else:
        asyncio.run(main())