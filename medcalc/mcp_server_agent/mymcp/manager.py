import asyncio
import json
import logging
import os
import re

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
            
        self._client_pool: Dict[str, MCPClient] = {}
        self._initialized = False
       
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
    
    
    
    async def initialize(self):
        """
        初始化所有 MCP 客户端连接
        """
        if self._initialized:
            return
            
        self._logger.info("Initializing all MCP client connections...")
        
        # 并发建立所有客户端连接
        tasks = []
        for server_name in self._server_configs.keys():
            tasks.append(self._build_and_store_client(server_name))
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # 检查初始化结果
        for i, result in enumerate(results):
            server_name = list(self._server_configs.keys())[i]
            if isinstance(result, Exception):
                self._logger.error(f"Failed to initialize client for {server_name}: {result}")
            else:
                self._logger.info(f"Successfully initialized client for {server_name}")
        
        self._initialized = True
        
        
    async def _build_and_store_client(self, server_name: str, transport: str = "stdio"):
        """
        构建客户端并存储到连接池
        """
        try:
            client = await self.build_client(server_name, transport)
            self._client_pool[server_name] = client
            return True
        except Exception as e:
            self._logger.error(f"Failed to build client for {server_name}: {e}")
            raise e
     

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
        
    def get_client(self, server_name: str) -> MCPClient:
        """
        从连接池获取客户端
        """
        if not self._initialized:
            raise RuntimeError("Manager not initialized. Call initialize() first.")
            
        if server_name not in self._client_pool:
            raise ValueError(f"No client found for server: {server_name}")
            
        return self._client_pool[server_name]

    
    async def cleanup(self):
        """
        清理所有客户端连接
        """
        self._logger.info("Cleaning up all client connections...")
        
        cleanup_tasks = []
        for server_name, client in self._client_pool.items():
            cleanup_tasks.append(self._cleanup_client(server_name, client))
            
        await asyncio.gather(*cleanup_tasks, return_exceptions=True)
        
        self._client_pool.clear()
        self._initialized = False
        
    async def _cleanup_client(self, server_name: str, client: MCPClient):
        """
        清理单个客户端
        """
        try:
            await client.cleanup()
            self._logger.info(f"Successfully cleaned up client for {server_name}")
        except RuntimeError as e:
            # 忽略 anyio cancel scope 跨 task 的错误 (已知问题)
            if "cancel scope" in str(e):
                pass
            else:
                self._logger.error(f"Failed to cleanup client for {server_name}: {e}")
        except Exception as e:
            self._logger.error(f"Failed to cleanup client for {server_name}: {e}")
            
            
    async def execute(
        self,
        server_name: str,
        tool_name: str,
        arguments: Optional[Dict[str, Any]] = None,
        transport: str = "stdio"  # 这个参数可能不再需要
    ) -> Any:
        """
        执行工具的快捷方法: 使用已建立的连接调用工具。
        """
        client = self.get_client(server_name)
        
        try:
            # 调用工具
            result = await client.call_tool(tool_name, arguments or {})
            return result
        except Exception as e:
            self._logger.error(f"Failed to execute {tool_name} on {server_name}: {e}")
            raise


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
    
    async def list_tools(
        self, 
        servers: Union[str, List[str], None] = None,
        transport: str = "stdio"  # 这个参数可能不再需要
    ) -> Dict[str, Union[List[Any], Exception]]:
        """
        获取指定服务器（或所有服务器）的工具列表。
        """
        # 1. 如果未指定服务器，则获取所有已配置的服务器
        if servers is None:
            servers = list(self._server_configs.keys())
        # 2. 如果是单个server_name，则变成列表
        elif isinstance(servers, str):
            servers = [servers]
        # 3. 若是list[str]的 server_names，则不操作
        else:
            pass

        # 并发获取所有服务器的工具
        results = {}
        
        async def _fetch_one(server_name):
            try:
                client = self.get_client(server_name)
                tools = await client.list_tools()
                return server_name, tools
            except Exception as e:
                return server_name, e

        # 并发获取
        tasks = [_fetch_one(server) for server in servers]
        pairs = await asyncio.gather(*tasks)
        
        # 整理结果
        for server_name, result in pairs:
            results[server_name] = result
            
        return results
        
    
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
            
        