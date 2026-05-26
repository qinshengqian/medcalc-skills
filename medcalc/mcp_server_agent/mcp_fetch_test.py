from mymcp.manager import MCPManager
import asyncio
import os


proxy_url = "http://127.0.0.1:7890"

os.environ["http_proxy"] = proxy_url
os.environ["https_proxy"] = proxy_url
os.environ["all_proxy"] = proxy_url # 部分库识别这个
# 可选：防止本地 localhost 的流量也走代理（导致连接不上 MCP Server）
os.environ["no_proxy"] = "localhost,127.0.0.1"


async def main():
    print("\n 开始 MCP Manager 集成测试...\n")

    # 1. 初始化 Manager
    try:
        manager = MCPManager(config_path="./mymcp/servers_config.json")
    except Exception as e:
        print(f"❌ 配置文件加载失败: {e}")
        return

    # --- 测试 1: Google Search ---
    print("--------------------------------------------------")
    print("🔎 测试 Server: google_search")
    # A. 获取工具列表
    print("   正在获取工具列表...")
    tools = await manager.list_tools("google_search")
    tool_names = [t.name for t in tools["google_search"]]
    print(f"   ✅ 发现工具: {tool_names}")

    # # B. 执行工具 (search)
    # if "search" in tool_names:
    #     print("   正在执行工具 'search' (query='calculation method for NIH Stroke Scale/Score (NIHSS)')...")
    #     result = await manager.execute(
    #         server_name="google_search",
    #         tool_name="search",
    #         arguments={"query": "calculation method for NIH Stroke Scale/Score (NIHSS)"}
    #     )
    #     # 截取部分结果打印，避免刷屏
    #     result_str = str(result)
    #     print(f"   ✅ 执行成功! 结果预览: {result_str}...")
    # else:
    #     print("   ⚠️ 未找到 'search' 工具")
    
    # C. 执行工具 (fetch)
    if "fetch" in tool_names:
        print("   正在执行工具 'fetch' NIH Stroke Scale/Score (NIHSS)...")
        result = await manager.execute(
            server_name="google_search",
            tool_name="fetch",
            # arguments={"url": "https://www.mdcalc.com/calc/715/nih-stroke-scale-score-nihss"},
            arguments={"url": "https://www.mdcalc.com/calc/64/glasgow-coma-scale-score-gcs"},
            # arguments={"url": "https://qxmd.com/calculate/calculator_273/nih-stroke-scale-score-nihss"}
            # arguments={"url": "https://reference.medscape.com/calculator/273/nih-stroke-scale-score-nihss?_gl=1*2sydos*_gcl_au*MTAwMTEwMTY1Ny4xNzY0MzEwMDY3"}
            # arguments={"url": "https://reference.medscape.com/calculator/773/bladder-cancer-tnm-staging"}
        )
        # 截取部分结果打印，避免刷屏
        result_str = str(result)
        print(f"   ✅ 执行成功! 结果预览: {result_str}...")
    else:
        print("   ⚠️ 未找到 'fetch' 工具")
    
    
    # # --- 测试 2: Fetch ---
    # print("--------------------------------------------------")
    # print("🔎 测试 Server: mcp_server_fetch")
    # # A. 获取工具列表
    # print("   正在获取工具列表...")
    # tools = await manager.list_tools("mcp_server_fetch")
    # tool_names = [t.name for t in tools["mcp_server_fetch"]]
    # print(f"   ✅ 发现工具: {tool_names}")

    # # B. 执行工具 (fetch)
    # if "fetch" in tool_names:
        # print("   正在执行工具 'fetch' NIH Stroke Scale/Score (NIHSS)...")
        # result = await manager.execute(
        #     server_name="mcp_server_fetch",
        #     tool_name="fetch",
        #     arguments={"url": "https://www.mdcalc.com/calc/715/nih-stroke-scale-score-nihss"},
        #     # arguments={"url": "https://qxmd.com/calculate/calculator_273/nih-stroke-scale-score-nihss"}
        # )
    #     # 截取部分结果打印，避免刷屏
    #     result_str = str(result)
    #     print(f"   ✅ 执行成功! 结果预览: {result_str}...")
    # else:
    #     print("   ⚠️ 未找到 'fetch' 工具")
        
        
    print("\n🏁 测试结束。")
    
  
if __name__ == "__main__":
    asyncio.run(main())