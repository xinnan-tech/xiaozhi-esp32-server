"""服务端MCP管理器"""

import asyncio
import hashlib
import json
from collections import Counter
from core.utils.util import sanitize_tool_name
from typing import Dict, Any, List

from mcp.types import LoggingMessageNotificationParams

from .settings import read_servers, settings_path
from config.logger import setup_logging
from .mcp_client import ServerMCPClient

TAG = __name__
logger = setup_logging()


class ServerMCPManager:
    """管理多个服务端MCP服务的集中管理器"""

    def __init__(self, conn) -> None:
        """初始化MCP管理器"""
        self.conn = conn
        self.config_path = settings_path()
        self.clients: Dict[str, ServerMCPClient] = {}
        self.tools = []
        self._routes = {}
        policy = conn.config.get('mcp_server_disabled_tools', {})
        if isinstance(policy, dict) and all(
            isinstance(key, str) and key.strip() and isinstance(names, list)
            and all(isinstance(name, str) and name.strip() for name in names)
            for key, names in policy.items()
        ):
            self._disabled = {key: frozenset(names) for key, names in policy.items()}
        else:
            self._disabled = None
            logger.bind(tag=TAG).warning('共享MCP禁用策略不可用，本连接不开放共享工具')
        self._init_lock = asyncio.Lock()

    def load_config(self) -> Dict[str, Any]:
        """加载MCP服务配置"""
        try:
            return read_servers(self.config_path)
        except Exception as e:
            logger.bind(tag=TAG).error(
                f"Error loading MCP config from {self.config_path}: {e}"
            )
            return {}

    async def _init_server(self, name: str, srv_config: Dict[str, Any]):
        """初始化单个MCP服务"""
        client = None
        try:
            # 初始化服务端MCP客户端
            logger.bind(tag=TAG).info(f"初始化服务端MCP客户端: {name}")
            client = ServerMCPClient(srv_config)
            # 设置超时时间10秒
            await asyncio.wait_for(client.initialize(logging_callback=self.logging_callback), timeout=10)

            # 使用锁保护共享状态的修改
            async with self._init_lock:
                self.clients[name] = client

        except asyncio.TimeoutError:
            logger.bind(tag=TAG).error(
                f"Failed to initialize MCP server {name}: Timeout"
            )
            if client:
                await client.cleanup()
        except Exception as e:
            logger.bind(tag=TAG).error(
                f"Failed to initialize MCP server {name}: {e}"
            )
            if client:
                await client.cleanup()

    async def initialize_servers(self) -> None:
        """初始化所有MCP服务"""
        if self._disabled is None:
            return
        config = self.load_config()
        tasks = []
        for name, srv_config in config.items():
            if not srv_config.get("command") and not srv_config.get("url"):
                logger.bind(tag=TAG).warning(
                    f"Skipping server {name}: neither command nor url specified"
                )
                continue
            
            tasks.append(self._init_server(name, srv_config))
        
        if tasks:
            await asyncio.gather(*tasks)
        self._index_tools()

        # 输出当前支持的服务端MCP工具列表
        if hasattr(self.conn, "func_handler") and self.conn.func_handler:
            # 刷新工具缓存以确保服务端MCP工具被正确加载
            if hasattr(self.conn.func_handler, "tool_manager"):
                self.conn.func_handler.tool_manager.refresh_tools()
            self.conn.func_handler.current_support_functions()

    def _index_tools(self):
        # 先分配名称再过滤：勾选变化不能把一个已有名称路由到另一个服务。
        entries = {(server, tool.name): tool for server, client in self.clients.items() for tool in client.tools}
        counts = Counter(sanitize_tool_name(raw) for _, raw in entries)
        reserved = set(counts)
        self._routes.clear()
        self.tools.clear()
        for (server, raw), tool in sorted(entries.items()):
            visible = sanitize_tool_name(raw)
            if counts[visible] > 1:
                salt = 0
                while True:
                    suffix = hashlib.sha256(json.dumps([server, raw, salt]).encode()).hexdigest()[:12]
                    alias = f'{visible[:49]}__{suffix}'
                    if alias not in reserved:
                        break
                    salt += 1
                reserved.add(alias)
                visible = alias
            self._routes[visible] = (server, raw)
            if raw not in self._disabled.get(server, ()):
                self.tools.append({'type': 'function', 'function': {
                    'name': visible, 'description': tool.description, 'parameters': tool.input_schema,
                }})

    def _prune_withdrawn_tools(self, server, client):
        names = {tool.name for tool in client.tools}
        removed = {alias for alias, route in self._routes.items()
                   if route and route[0] == server and route[1] not in names}
        if not removed:
            return
        # 本连接内保留已撤回的别名，不让旧请求重新解析到其他工具。
        for alias in removed:
            self._routes[alias] = None
        self.tools = [tool for tool in self.tools if tool['function']['name'] not in removed]
        handler = getattr(self.conn, 'func_handler', None)
        if handler:
            handler.tool_manager.refresh_tools()

    def get_all_tools(self) -> List[Dict[str, Any]]:
        return self.tools

    def _route(self, name):
        target = self._routes.get(name)
        if name not in self._routes and name.startswith('mcp_'):
            target = self._routes.get(name[4:])
        if target and self._disabled is not None and target[1] not in self._disabled.get(target[0], ()):
            return target
        return None

    def is_mcp_tool(self, tool_name: str) -> bool:
        return self._route(tool_name) is not None

    async def execute_tool(self, tool_name: str, arguments: Dict[str, Any]) -> Any:
        """执行工具调用，失败时会尝试重新连接"""
        logger.bind(tag=TAG).info(f"执行服务端MCP工具 {tool_name}，参数: {arguments}")

        max_retries = 3  # 最大重试次数
        retry_interval = 2  # 重试间隔(秒)

        target = self._route(tool_name)
        if target is None:
            raise ValueError(f"共享MCP工具 {tool_name} 不可用")
        client_name, raw_name = target
        target_client = self.clients[client_name]

        # 带重试机制的工具调用
        for attempt in range(max_retries):
            if self._route(tool_name) != target:
                raise ValueError(f"共享MCP工具 {tool_name} 不可用")
            try:
                return await target_client.call_tool(raw_name, arguments, progress_callback=self.progress_callback)
            except Exception as e:
                # 最后一次尝试失败时直接抛出异常
                if attempt == max_retries - 1:
                    raise

                logger.bind(tag=TAG).warning(
                    f"执行工具 {tool_name} 失败 (尝试 {attempt+1}/{max_retries}): {e}"
                )

                # 尝试重新连接
                logger.bind(tag=TAG).info(
                    f"重试前尝试重新连接 MCP 客户端 {client_name}"
                )
                try:
                    # 关闭旧的连接
                    await target_client.cleanup()

                    # 重新初始化客户端
                    config = self.load_config()
                    if client_name in config:
                        client = ServerMCPClient(config[client_name])
                        try:
                            # 与首次初始化一致，避免翻页卡住时挂死重试路径
                            await asyncio.wait_for(
                                client.initialize(logging_callback=self.logging_callback),
                                timeout=10,
                            )
                        except Exception:
                            # 失败时关掉刚建的 client，否则 worker 与 stdio 子进程无人回收
                            await client.cleanup()
                            raise
                        self.clients[client_name] = client
                        self._prune_withdrawn_tools(client_name, client)
                        target_client = client
                        logger.bind(tag=TAG).info(
                            f"成功重新连接 MCP 客户端: {client_name}"
                        )
                    else:
                        logger.bind(tag=TAG).error(
                            f"Cannot reconnect MCP client {client_name}: config not found"
                        )
                except Exception as reconnect_error:
                    logger.bind(tag=TAG).error(
                        f"Failed to reconnect MCP client {client_name}: {reconnect_error}"
                    )

                # 等待一段时间再重试
                await asyncio.sleep(retry_interval)

    async def cleanup_all(self) -> None:
        """关闭所有 MCP客户端"""
        for name, client in list(self.clients.items()):
            try:
                if hasattr(client, "cleanup"):
                    await asyncio.wait_for(client.cleanup(), timeout=20)
                logger.bind(tag=TAG).info(f"服务端MCP客户端已关闭: {name}")
            except (asyncio.TimeoutError, Exception) as e:
                logger.bind(tag=TAG).error(f"关闭服务端MCP客户端 {name} 时出错: {e}")
        self.clients.clear()

    # 可选回调方法

    async def logging_callback(self, params: LoggingMessageNotificationParams):
        logger.bind(tag=TAG).info(f"[Server Log - {params.level.upper()}] {params.data}")

    async def progress_callback(self, progress: float, total: float | None, message: str | None) -> None:
        logger.bind(tag=TAG).info(f"[Progress {progress}/{total}]: {message}")