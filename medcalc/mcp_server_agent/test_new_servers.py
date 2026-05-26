"""
MCP Server 测试脚本

专门用于测试新创建的 MCP servers:
- skill_search: 技能搜索
- file_manager: 文件管理
- bash: Bash命令执行

使用方法:
    python test_new_servers.py
    python test_new_servers.py --server skill_search
    python test_new_servers.py --server file_manager
    python test_new_servers.py --server bash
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
    parser = argparse.ArgumentParser(description="测试新创建的 MCP Servers")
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
        choices=["all", "skill_search", "file_manager", "bash"],
        help="指定要测试的 server"
    )
    return parser.parse_args()


args = parse_args()


async def test_skill_search(manager: MCPManager):
    """测试 skill_search server"""
    print("\n" + "=" * 60)
    print("🔍 测试 Server: skill_search")
    print("=" * 60)

    try:
        # 1. 获取工具列表
        print("\n📋 正在获取工具列表...")
        tools = await manager.list_tools("skill_search")
        tool_names = [t.name for t in tools["skill_search"]]
        print(f"   ✅ 发现工具: {tool_names}")

        # 2. 测试 skill_search
        if "skill_search" in tool_names:
            test_queries = ["calculate bmi", "heart rate", "blood sugar", "medicine dose"]
            for query in test_queries:
                print(f"\n📌 测试工具 'skill_search' (query='{query}')...")
                result = await manager.execute(
                    server_name="skill_search",
                    tool_name="skill_search",
                    arguments={"query": query, "top_n": 3}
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
        # 1. 获取工具列表
        print("\n📋 正在获取工具列表...")
        tools = await manager.list_tools("file_manager")
        tool_names = [t.name for t in tools["file_manager"]]
        print(f"   ✅ 发现工具: {tool_names}")

        # 2. 测试 create_file (自动创建目录)
        if "create_file" in tool_names:
            print("\n📌 测试工具 'create_file' (自动创建嵌套目录)...")
            result = await manager.execute(
                server_name="file_manager",
                tool_name="create_file",
                arguments={
                    "file_path": "test_output/nested/dir/test_file.txt",
                    "content": "Hello, this is a test file!\n测试中文内容。"
                }
            )
            print(f"   ✅ 结果:\n{result}")

        # 3. 测试 read_file
        if "read_file" in tool_names:
            print("\n📌 测试工具 'read_file'...")
            result = await manager.execute(
                server_name="file_manager",
                tool_name="read_file",
                arguments={"file_path": "test_output/nested/dir/test_file.txt"}
            )
            print(f"   ✅ 结果:\n{result}")

        # 4. 测试 edit_file
        if "edit_file" in tool_names:
            print("\n📌 测试工具 'edit_file'...")
            result = await manager.execute(
                server_name="file_manager",
                tool_name="edit_file",
                arguments={
                    "file_path": "test_output/nested/dir/test_file.txt",
                    "old_string": "Hello, this is a test file",
                    "new_string": "Hi, this is an edited file"
                }
            )
            print(f"   ✅ 结果:\n{result}")

            # 读取修改后的文件
            result = await manager.execute(
                server_name="file_manager",
                tool_name="read_file",
                arguments={"file_path": "test_output/nested/dir/test_file.txt"}
            )
            print(f"   📄 修改后的内容:\n{result}")

        print("\n✅ file_manager 测试完成!")

    except Exception as e:
        print(f"   ❌ file_manager 测试失败: {e}")
        import traceback
        traceback.print_exc()


async def test_bash(manager: MCPManager):
    """测试 bash server"""
    print("\n" + "=" * 60)
    print("💻 测试 Server: bash")
    print("=" * 60)

    try:
        # 1. 获取工具列表
        print("\n📋 正在获取工具列表...")
        tools = await manager.list_tools("bash")
        tool_names = [t.name for t in tools["bash"]]
        print(f"   ✅ 发现工具: {tool_names}")

        # 2. 测试 bash - 简单命令
        if "bash" in tool_names:
            test_commands = [
                ("echo 'Hello from bash MCP!'", "简单echo命令"),
                ("python -c \"print('Python via bash: ' + str(2**10))\"", "Python计算"),
                ("ls -la | head -5", "列出文件"),
            ]
            for command, desc in test_commands:
                print(f"\n📌 测试工具 'bash' ({desc})...")
                print(f"   命令: {command}")
                result = await manager.execute(
                    server_name="bash",
                    tool_name="bash",
                    arguments={"command": command, "timeout": 30}
                )
                print(f"   ✅ 结果:\n{result}")

        print("\n✅ bash 测试完成!")

    except Exception as e:
        print(f"   ❌ bash 测试失败: {e}")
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
    manager = None
    try:
        manager = MCPManager(args.config_path)
        await manager.initialize()
    except Exception as e:
        print(f"❌ 配置文件加载失败: {e}")
        return

    try:
        # 根据参数选择测试的 server
        if args.server in ["all", "skill_search"]:
            await test_skill_search(manager)

        if args.server in ["all", "file_manager"]:
            await test_file_manager(manager)

        if args.server in ["all", "bash"]:
            await test_bash(manager)

        print("\n" + "=" * 60)
        print("🏁 所有测试结束")
        print("=" * 60)
    finally:
        # 清理所有客户端连接
        if manager:
            await manager.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
