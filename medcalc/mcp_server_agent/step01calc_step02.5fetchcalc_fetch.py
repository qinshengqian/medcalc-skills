import json
import os
import jsonlines
import asyncio
import random
from rich import print
from tqdm.asyncio import tqdm as async_tqdm  # 使用异步的 tqdm
from mymcp.manager import MCPManager


proxy_url = "http://127.0.0.1:7890"

os.environ["http_proxy"] = proxy_url
os.environ["https_proxy"] = proxy_url
os.environ["all_proxy"] = proxy_url # 部分库识别这个
# 可选：防止本地 localhost 的流量也走代理（导致连接不上 MCP Server）
os.environ["no_proxy"] = "localhost,127.0.0.1"


# 设置单个请求的最大超时时间 (秒)
TIMEOUT_SECONDS = 30 

async def main():
    manager = MCPManager("./mymcp/servers_config.json")
    
    # 1. 初始化工具 (假设这一步是必要的连接过程)
    print("正在初始化 MCP Manager...")
    tools = await manager.list_tools("google_search")
    tool_names = [t.name for t in tools["google_search"]]
    print(f"   ✅ 发现工具: {tool_names}")

    # 2. 读取数据
    input_path = "../step01_calcdata_collect_&_scenario_build/step2.5/calc_with_url.json"
    output_path = "./step01calc_step02.5fetchcalc_fetch.jsonl"
    deleted_1173_path = "./step01calc_step02.5fetchcalc_fetch_v2.jsonl"
    
    with open(input_path, encoding="utf-8") as file:
        data = json.loads(file.read())
    
    # 在v2中，我删去了几个没有结果的计算器，大概20来个，留下1173个计算器
    with jsonlines.open(deleted_1173_path) as reader:
        names_1173 = [obj["name"] for obj in reader]
        
    # 3. 过滤数据
    processed_ids = set()
    if os.path.exists(output_path):
        with jsonlines.open(output_path, "r") as reader:
            outputed_data = [obj for obj in reader]
        new_output_withour_error = []
        for outs in outputed_data:
            if outs["fetch_result"][:6] == "ERROR:":
                continue
            elif "\\n[#### Login](https://login.medscape.com/login/sso/getlogin?wcode=102&client=206602&scode=qmd&" in outs["fetch_result"]:
                continue
            elif "status code 403</error>" in outs["fetch_result"]:
                continue
            elif "<error>Page content appeared empty after conversion" in outs["fetch_result"]:
                continue
            # 增加针对1173的筛选，只保留1173中的计算器
            # 该命令会把不在1173中的计算器的结果删除
            elif outs["name"] not in names_1173:
                continue
            else:
                new_output_withour_error.append(outs)
        with jsonlines.open(output_path, "w") as writer:
            writer.write_all(new_output_withour_error)
    
        with jsonlines.open(output_path, "r") as reader:
            processed_ids = {obj["name"] for obj in reader}
            
    rest_data = [obj for obj in data if obj["name"] not in processed_ids]
    print(f"剩余待处理数据: {len(rest_data)}")

    # 4. 异步处理循环
    # 使用 append 模式打开文件，避免每次循环都开关文件
    with jsonlines.open(output_path, "a") as writer:
        # 使用 async_tqdm 显示进度
        async for obj in async_tqdm(rest_data):
            url = obj["url"]
            try:
                # [关键点1]：增加随机延时，模拟人类行为，给服务器喘息时间
                delay = random.uniform(1.0, 3.0) 
                await asyncio.sleep(delay)

                # [关键点2]：增加超时控制
                # 如果 manager.execute 超过 30秒没反应，强制报错跳过
                result = await asyncio.wait_for(
                    manager.execute(
                        server_name="google_search",
                        tool_name="fetch",
                        arguments={"url": url},
                    ),
                    timeout=TIMEOUT_SECONDS
                )
                
                result_str = str(result)
                obj["fetch_result"] = result_str
                
                # 写入成功结果
                writer.write(obj)

            except asyncio.TimeoutError:
                print(f"\n[Timeout] 抓取超时: {url}")
                # 可以在这里记录错误日志，或者写入一个只有 url 和 error 的记录
                obj["fetch_result"] = "ERROR: Timeout"
                writer.write(obj)
                
            except Exception as e:
                print(f"\n[Error] 抓取失败: {url}, 原因: {str(e)}")
                obj["fetch_result"] = f"ERROR: {str(e)}"
                writer.write(obj)

if __name__ == "__main__":
    asyncio.run(main())