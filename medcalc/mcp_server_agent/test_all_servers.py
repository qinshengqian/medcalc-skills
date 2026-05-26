"""
MCP Server 测试脚本

测试所有 MCP servers:
- google_search: Google 搜索
- postgres_executor: PostgreSQL 执行器
- python_executor: Python 执行器
- skill_search: 技能搜索
- file_manager: 文件管理

使用方法:
    python test_all_servers.py
    python test_all_servers.py --server google_search
    python test_all_servers.py --server postgres_executor
    python test_all_servers.py --server python_executor
    python test_all_servers.py --server skill_search
    python test_all_servers.py --server file_manager
"""
import os
import argparse
import asyncio
from rich import print

from mymcp.manager_one4all import MCPManager


# 代理配置
proxy_url = "<MODEL_BASE_URL>"
os.environ["http_proxy"] = proxy_url
os.environ["https_proxy"] = proxy_url
os.environ["all_proxy"] = proxy_url
os.environ["no_proxy"] = "localhost,127.0.0.1,0.0.0.0"


def parse_args():
    parser = argparse.ArgumentParser(description="测试所有 MCP Servers")
    parser.add_argument(
        "--config_path",
        type=str,
        default="./mymcp/servers_config.json",
        help="MCP 配置文件路径"
    )
    parser.add_argument(
        "--server",
        type=str,
        default="all",
        choices=["all", "google_search", "postgres_executor", "python_executor", "skill_search", "file_manager"],
        help="指定要测试的 server"
    )
    return parser.parse_args()


args = parse_args()


async def test_google_search(manager: MCPManager):
    """测试 google_search server"""
    print("\n" + "=" * 60)
    print("🔎 测试 Server: google_search")
    print("=" * 60)

    try:
        print("\n📋 正在获取工具列表...")
        tools = await manager.list_tools("google_search")
        tool_names = [t.name for t in tools["google_search"]]
        print(f"   ✅ 发现工具: {tool_names}")

        if "search" in tool_names:
            print("\n📌 测试工具 'search' (query='MDCalc BMI')...")
            result = await manager.execute(
                server_name="google_search",
                tool_name="search",
                arguments={"query": "MDCalc BMI calculator"}
            )
            result_str = str(result)
            print(f"   ✅ 结果预览: {result_str[:500]}...")

        if "fetch" in tool_names:
            print("\n📌 测试工具 'fetch'...")
            result = await manager.execute(
                server_name="google_search",
                tool_name="fetch",
                arguments={"url": "https://www.mdcalc.com/calc/2204/body-mass-index-bmi"}
            )
            result_str = str(result)
            print(f"   ✅ 结果预览: {result_str[:500]}...")

        print("\n✅ google_search 测试完成!")

    except Exception as e:
        print(f"   ❌ google_search 测试失败: {e}")
        import traceback
        traceback.print_exc()


async def test_postgres_executor(manager: MCPManager):
    """测试 postgres_executor server"""
    print("\n" + "=" * 60)
    print("🐘 测试 Server: postgres_executor")
    print("=" * 60)

    try:
        print("\n📋 正在获取工具列表...")
        tools = await manager.list_tools("postgres_executor")
        tool_names = [t.name for t in tools["postgres_executor"]]
        print(f"   ✅ 发现工具: {tool_names}")

        if "list_tables" in tool_names:
            print("\n📌 测试工具 'list_tables'...")
            result = await manager.execute(
                server_name="postgres_executor",
                tool_name="list_tables",
                arguments={}
            )
            print(f"   ✅ 结果:\n{result}")

        if "run_read_only_sql" in tool_names:
            print("\n📌 测试工具 'run_read_only_sql'...")
            result = await manager.execute(
                server_name="postgres_executor",
                tool_name="run_read_only_sql",
                arguments={"query": "SELECT 1 as test, version();"}
            )
            print(f"   ✅ 结果:\n{result}")

        print("\n✅ postgres_executor 测试完成!")

    except Exception as e:
        print(f"   ❌ postgres_executor 测试失败: {e}")
        import traceback
        traceback.print_exc()


async def test_python_executor(manager: MCPManager):
    """测试 python_executor server"""
    print("\n" + "=" * 60)
    print("🐍 测试 Server: python_executor")
    print("=" * 60)

    try:
        print("\n📋 正在获取工具列表...")
        tools = await manager.list_tools("python_executor")
        tool_names = [t.name for t in tools["python_executor"]]
        print(f"   ✅ 发现工具: {tool_names}")

        if "run_python" in tool_names:
            print("\n📌 测试工具 'run_python'...")
            code = """
import math
print(f"sqrt(144) = {math.sqrt(144)}")
print(f"pi = {math.pi:.4f}")
"""
            result = await manager.execute(
                server_name="python_executor",
                tool_name="run_python",
                arguments={"code": code}
            )
            print(f"   ✅ 结果:\n{result}")

        print("\n✅ python_executor 测试完成!")

    except Exception as e:
        print(f"   ❌ python_executor 测试失败: {e}")
        import traceback
        traceback.print_exc()


async def test_skill_search(manager: MCPManager):
    """测试 skill_search server"""
    print("\n" + "=" * 60)
    print("🔍 测试 Server: skill_search")
    print("=" * 60)

    try:
        print("\n📋 正在获取工具列表...")
        tools = await manager.list_tools("skill_search")
        tool_names = [t.name for t in tools["skill_search"]]
        print(f"   ✅ 发现工具: {tool_names}")

        if "skill_search" in tool_names:
            test_queries = ["calculate bmi", "heart rate", "blood sugar"]
            for query in test_queries:
                print(f"\n📌 测试工具 'skill_search' (query='{query}')...")
                result = await manager.execute(
                    server_name="skill_search",
                    tool_name="skill_search",
                    arguments={"query": query, "top_n": 2}
                )
                print(f"   ✅ 结果:\n{result}")

        print("\n✅ skill_search 测试完成!")

    except Exception as e:
        print(f"   ❌ skill_search 测试失败: {e}")
        import traceback
        traceback.print_exc()


async def test_file_manager(manager: MCPManager):
    """测试 file_manager server"""
    print("\n" + "=" * 60)
    print("📁 测试 Server: file_manager")
    print("=" * 60)

    try:
        print("\n📋 正在获取工具列表...")
        tools = await manager.list_tools("file_manager")
        tool_names = [t.name for t in tools["file_manager"]]
        print(f"   ✅ 发现工具: {tool_names}")

        if "create_file" in tool_names:
            print("\n📌 测试工具 'create_file'...")
            result = await manager.execute(
                server_name="file_manager",
                tool_name="create_file",
                arguments={
                    "file_path": "test_output/test_file.txt",
                    "content": "Hello, MCP!\n测试中文。"
                }
            )
            print(f"   ✅ 结果:\n{result}")

        if "read_file" in tool_names:
            print("\n📌 测试工具 'read_file'...")
            result = await manager.execute(
                server_name="file_manager",
                tool_name="read_file",
                arguments={"file_path": "test_output/test_file.txt"}
            )
            print(f"   ✅ 结果:\n{result}")

        if "edit_file" in tool_names:
            print("\n📌 测试工具 'edit_file'...")
            result = await manager.execute(
                server_name="file_manager",
                tool_name="edit_file",
                arguments={
                    "file_path": "test_output/test_file.txt",
                    "old_string": "Hello, MCP!",
                    "new_string": "Hi, MCP!"
                }
            )
            print(f"   ✅ 结果:\n{result}")

        print("\n✅ file_manager 测试完成!")

    except Exception as e:
        print(f"   ❌ file_manager 测试失败: {e}")
        import traceback
        traceback.print_exc()


async def main():
    """主测试函数"""
    print("\n" + "=" * 60)
    print("🚀 开始 MCP Server 测试")
    print("=" * 60)
    print(f"\n📋 配置文件: {args.config_path}")
    print(f"📋 测试目标: {args.server}")

    # 初始化 Manager
    try:
        manager = MCPManager(args.config_path)
        await manager.initialize()
    except Exception as e:
        print(f"❌ 配置文件加载失败: {e}")
        return

    # 根据参数选择测试的 server
    if args.server in ["all", "google_search"]:
        await test_google_search(manager)

    if args.server in ["all", "postgres_executor"]:
        await test_postgres_executor(manager)

    if args.server in ["all", "python_executor"]:
        await test_python_executor(manager)

    if args.server in ["all", "skill_search"]:
        await test_skill_search(manager)

    if args.server in ["all", "file_manager"]:
        await test_file_manager(manager)

    print("\n" + "=" * 60)
    print("🏁 所有测试结束")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
