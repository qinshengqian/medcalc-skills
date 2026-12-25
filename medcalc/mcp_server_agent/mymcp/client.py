import asyncio
import os
import shutil
import logging
from contextlib import AsyncExitStack
from datetime import timedelta
from typing import Any, Optional, Dict, List

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.sse import sse_client
import sys


class MCPClient:
    """
    一个用于与 MCP (Model Control Protocol) 服务器交互的通用客户端。
    支持 Stdio 和 SSE 传输协议, list available tools, and execute tools.
    """

    def __init__(self, name: str, timeout: int = 60):
        """
        初始化客户端。
        
        Args:
            name: 客户端名称，用于日志标识
            timeout: 会话读取超时时间（秒）
        """
        self._name = name
        self._timeout = timeout
        self._session: Optional[ClientSession] = None
        self._exit_stack = AsyncExitStack()
        self._cleanup_lock = asyncio.Lock()
        self._logger = logging.getLogger(self.__class__.__name__)

    async def connect_to_stdio_server(self, command: str, args: List[str], env: Optional[Dict[str, str]] = None):
        """
        使用 Stdio 传输协议连接到 MCP 服务器。
        """
        
        # 检查命令是否存在 (处理 npx, python 等情况)
        executable = shutil.which(command)
        if not executable:
            # 如果不是系统路径命令，则直接使用传入的 command (可能是绝对路径)
            executable = command

        if not executable:
            raise ValueError(f"Command '{command}' not found.")

        # 合并环境变量
        current_env = os.environ.copy()
        if env:
            current_env.update(env)

        server_params = StdioServerParameters(
            command=executable,
            args=args,
            env=current_env
        )

        try:
            self._logger.info(f"Connecting to stdio server: {command} {args}")
            
            # 使用 ExitStack 管理上下文，确保连接在 cleanup 前一直保持打开
            transport = await self._exit_stack.enter_async_context(
                stdio_client(server_params)
            )
            read, write = transport
            
            self._session = await self._exit_stack.enter_async_context(
                ClientSession(read, write, read_timeout_seconds=timedelta(seconds=self._timeout))
            )
            
            await self._session.initialize()
            self._logger.info("Stdio connection initialized successfully.")
            
        except Exception as e:
            self._logger.error(f"Failed to connect to stdio server: {e}")
            await self.cleanup()
            raise e

    async def connect_to_sse(self, url: str):
        """
        使用 SSE (Server-Sent Events) 传输协议连接到 MCP 服务器。
        """
        try:
            self._logger.info(f"Connecting to SSE server: {url}")
            
            transport = await self._exit_stack.enter_async_context(
                sse_client(url=url)
            )
            read, write = transport
            
            self._session = await self._exit_stack.enter_async_context(
                ClientSession(read, write, read_timeout_seconds=timedelta(seconds=self._timeout))
            )
            
            await self._session.initialize()
            self._logger.info("SSE connection initialized successfully.")
            
        except Exception as e:
            self._logger.error(f"Failed to connect to SSE server: {e}")
            await self.cleanup()
            raise e

    async def list_tools(self) -> List[Any]:
        """
        获取服务器上可用的工具列表。
        """
        if not self._session:
            raise RuntimeError(f"Client {self._name} is not connected.")

        result = await self._session.list_tools()
        # 根据 MCP SDK 版本，返回结构通常在 result.tools 中
        return result.tools if hasattr(result, 'tools') else []

    async def call_tool(
        self, 
        tool_name: str, 
        arguments: Optional[Dict[str, Any]] = None,
        retries: int = 3, 
        delay: float = 1.0
    ) -> Any:
        """
        调用工具并执行，包含重试机制。
        """
        if not self._session:
            raise RuntimeError(f"Client {self._name} is not connected.")
        
        arguments = arguments or {}
        
        attempt = 0
        while attempt < retries:
            try:
                self._logger.debug(f"Calling tool '{tool_name}' (Attempt {attempt + 1}/{retries})")
                
                result = await self._session.call_tool(tool_name, arguments)
                
                # 1. 提取文本内容
                # result.content 是一个列表，通常只有一项，但也可能有多项文本
                # 我们只提取 type 为 'text' 的部分，并拼接起来
                text_content = "".join([
                    content.text 
                    for content in result.content 
                    if content.type == "text"
                ])

                # 2. 处理工具内部报错 (isError)
                # 即便没有抛出 Python 异常，工具也可能返回 isError=True (比如 SQL 查不到表)
                # 这种情况下，我们需要把错误信息也作为字符串返回给 LLM，让 LLM 知道它错了，从而进行自我修正
                if result.isError:
                    self._logger.warning(f"Tool '{tool_name}' returned an error: {text_content}")
                    # 可以选择加上前缀，强化 LLM 的感知
                    return f"Tool Execution Error: {text_content}"

                # 3. 返回干净的 JSON 字符串
                return text_content

            except Exception as e:
                attempt += 1
                self._logger.warning(f"Tool execution failed: {e}. Retrying in {delay}s...")
                if attempt >= retries:
                    self._logger.error(f"Max retries reached for tool '{tool_name}'.")
                    raise e
                await asyncio.sleep(delay)

    async def cleanup(self):
        """
        清理资源，关闭连接。
        """
        async with self._cleanup_lock:
            if self._session:
                self._logger.info("Cleaning up MCP client resources...")
                try:
                    # AsyncExitStack 会自动关闭 session 和 transport
                    await self._exit_stack.aclose()
                    self._session = None
                except RuntimeError as e:
                    # 忽略 anyio cancel scope 跨 task 的错误 (已知问题)
                    if "cancel scope" in str(e):
                        self._session = None
                        pass
                    else:
                        raise
                except Exception as e:
                    self._logger.error(f"Error during cleanup: {e}")