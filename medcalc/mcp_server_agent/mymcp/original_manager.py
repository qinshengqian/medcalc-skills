import asyncio
import json
import logging
import os
import re

from rich import print
from typing import Dict, List, Any, Optional, Union
from contextlib import AsyncExitStack
from .client import MCPClient

class MCPManager:
    """
    MCPManager 用于管理 MCP 服务器配置并构建客户端。
    支持 Stdio 和 SSE 传输协议。
    """

    def __init__(self, config_path: str = None):
        """
        初始化 MCPManager。

        Args:
            config_path: 配置文件路径 (JSON)。
        """
        self._server_configs: Dict[str, Dict] = {}
        self._logger = logging.getLogger(self.__class__.__name__)
        
        if config_path:
            self.load_server_config(config_path)
        
    def load_server_config(self, config_path: str):
        if not os.path.exists(config_path):
            raise FileNotFoundError(f"Config file not found: {config_path}")
            
        with open(config_path, 'r', encoding='utf-8') as f:
            try:
                data = json.load(f)
                # 兼容两种常见的配置格式：
                # 1. {"mcpServers": { "name": {...} }} (标准 MCP 格式)
                # 2. { "name": {...} } (扁平格式)
                configs = data.get("mcpServers", data)
                
                for name, conf in configs.items():
                    self.add_server_config(name, conf)
            except json.JSONDecodeError as e:
                self._logger.error(f"Failed to parse config file: {e}")
                raise

    def add_server_config(self, server_name: str, config: Dict[str, Any]):
        """动态添加服务器配置"""
        self._server_configs[server_name] = config
        self._logger.info(f"Added server config: {server_name}")

    def get_server_config(self, server_name: str) -> Dict[str, Any]:
        """获取并渲染特定服务器的配置"""
        if server_name not in self._server_configs:
            raise ValueError(f"Server '{server_name}' not found.")
        return self._server_configs[server_name]

    async def build_client(self, server_name: str, transport: str = "stdio", timeout: int = 60) -> MCPClient:
        """
        为指定的服务器构建并连接 MCP 客户端。

        Args:
            server_name: 服务器名称
            transport: 'stdio' 或 'sse'
            timeout: 超时时间

        Returns:
            已连接的 MCPClient 实例。
        """
        config = self.get_server_config(server_name)
        client = MCPClient(name=f"{server_name}_client", timeout=timeout)

        try:
            if transport == "stdio":
                # 解析 Stdio 参数
                # 假设配置结构包含 'command', 'args', 'env'
                command = config.get("command")
                args = config.get("args", [])
                env = config.get("env", {})

                if not command:
                    raise ValueError(f"Missing 'command' in config for server {server_name}")

                await client.connect_to_stdio_server(command=command, args=args, env=env)

            elif transport == "sse":
                # 解析 SSE 参数
                url = config.get("url")
                if not url:
                     raise ValueError(f"Missing 'url' in config for server {server_name}")
                
                await client.connect_to_sse(url=url)

            else:
                raise ValueError(f"Unsupported transport: {transport}")

            return client

        except Exception as e:
            self._logger.error(f"Failed to build client for {server_name}: {e}")
            # 如果连接失败，确保清理资源
            await client.cleanup()
            raise e

    async def execute(
        self,
        server_name: str,
        tool_name: str,
        arguments: Optional[Dict[str, Any]] = None,
        transport: str = "stdio"
    ) -> Any:
        """
        执行工具的快捷方法：建立连接 -> 调用工具 -> 关闭连接。
        """
        async with AsyncExitStack() as stack:
            # 构建客户端并注册清理回调（虽然 build_client 内部处理了连接，
            # 但在这里我们确保使用完后调用 cleanup）
            client = await self.build_client(server_name, transport)
            
            # 确保退出时清理 client
            stack.push_async_callback(client.cleanup)

            try:
                result = await client.call_tool(tool_name, arguments)
                return result
            except Exception as e:
                self._logger.error(f"Error executing tool {tool_name} on {server_name}: {e}")
                raise e


    async def list_tools(
        self,
        server_names: Union[str, List[str], None] = None, # 可选参数
        transport: str = "stdio"
    ) -> Union[List[Any], Dict[str, List[Any]]]:
        """
        获取一个或多个服务器的工具列表。
        如果不传 server_names，则获取所有可用服务器的工具。
        """
        
        # 1. 如果未指定服务器，则获取所有已配置的服务器
        if server_names is None:
            server_names = self._server_configs.keys()
        # 2. 如果是单个server_name，则变成列表
        elif isinstance(server_names, str):
            server_names = [server_names]
        # 3. 若是list[str]的 server_names，则不操作
        else:
            pass

        # 并发获取所有服务器的工具
        results = {}
        async def _fetch_one(server_name):
            try:
                async with AsyncExitStack() as stack:
                    # print(f"anon testing === {server_name}===")
                    client = await self.build_client(server_name, transport)
                    stack.push_async_callback(client.cleanup)
                    
                    tools = await client.list_tools()
                    # print(f"anon testing === {server_name}===")
                    return server_name, tools
            except Exception as e:
                return server_name, e

        tasks = [_fetch_one(name) for name in server_names]
        try:
            # 收集结果
            completed = await asyncio.gather(*tasks, return_exceptions=True)
            
            for result in completed:
                # 处理 gather 本身的异常
                if isinstance(result, Exception):
                    self._logger.error(f"Error executing task: {result}")
                    continue
                
                # 解包 _fetch_one 的返回
                name, tools_or_err = result
    
                if isinstance(tools_or_err, Exception):
                    self._logger.error(f"Error listing tools for {name}: {tools_or_err}")
                    continue
                    
                results[name] = tools_or_err
            
            return results

        except Exception as e:
            self._logger.error(f"Fatal error in list_tools: {e}")
            raise e
        
    
    async def list_tools_str(
        self,
        server_names: Union[str, List[str], None] = None,
        transport: str = "stdio"
    ) -> str:
        """
        获取服务器工具列表的json str。
        """
        
        try:
            tools = await self.list_tools(server_names, transport)

            tools_data = []
            # 使用 .items() 同时获取 server_name 和对应的 tool_list
            for server_name, tool_list in tools.items():
                for t in tool_list:
                    # 1. 转成字典
                    # 注意：如果是 Pydantic 模型，model_dump() 通常返回副本；
                    # 如果是普通对象用 __dict__，copy() 一下防止修改原对象
                    t_dict = t.model_dump() if hasattr(t, 'model_dump') else t.__dict__.copy()
                    
                    # 2. 把 Server 名称注入进去，以便 Agent 或 Manager 识别
                    t_dict['server_name'] = server_name 
                    
                    # 3. 加入总列表
                    tools_data.append(t_dict)

            return json.dumps(tools_data, ensure_ascii=False, indent=2)
        except Exception:
            return "No tools available or failed to fetch tools."
            
        