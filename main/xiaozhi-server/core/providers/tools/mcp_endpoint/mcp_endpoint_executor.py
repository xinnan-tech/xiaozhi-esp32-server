"""MCP接入点工具执行器"""

from typing import Dict, Any, Optional
from config.logger import setup_logging
from ..base import ToolType, ToolDefinition, ToolExecutor
from plugins_func.register import Action, ActionResponse
from core.utils.voiceprint_provider import SpeakerIdentification
from .mcp_endpoint_handler import call_mcp_endpoint_tool
from .mcp_endpoint_policy import MCPEndpointPolicyError, load_disabled_tools
from .mcp_speaker import should_forward_speaker, speaker_call_meta

TAG = __name__
logger = setup_logging()


class MCPEndpointExecutor(ToolExecutor):
    """MCP接入点工具执行器"""

    def __init__(self, conn):
        self.conn = conn
        # 按连接加载禁用集合；加载失败时对整个接入点来源 fail-closed，
        # 不当作空集合放行（旧版管理端缺字段则按空集合兼容）。
        self._policy_failed = False
        try:
            self._disabled_tools = load_disabled_tools(getattr(conn, "config", None))
        except MCPEndpointPolicyError as e:
            self._policy_failed = True
            self._disabled_tools = frozenset()
            logger.bind(tag=TAG).warning(
                f"MCP接入点禁用策略加载失败，对该来源整体关闭: {e}"
            )

    def _original_name(self, tool_name: str) -> str:
        """把模型可见名还原为 tools/list 原始名（禁用策略按原始名匹配）"""
        client = getattr(self.conn, "mcp_endpoint_client", None)
        if client is not None:
            return client.name_mapping.get(tool_name, tool_name)
        return tool_name

    def _is_disabled(self, tool_name: str) -> bool:
        if self._policy_failed:
            return True
        return self._original_name(tool_name) in self._disabled_tools

    async def execute(
        self, conn, tool_name: str, arguments: Dict[str, Any], speaker: Optional[SpeakerIdentification] = None
    ) -> ActionResponse:
        """执行MCP接入点工具。speaker: 本轮说话人快照。"""
        # 发送 tools/call 前再次检查：已禁用（含策略不可确认）则直接拦截
        if self._is_disabled(tool_name):
            return ActionResponse(
                action=Action.NOTFOUND,
                response=f"工具 {tool_name} 已禁用，未发送调用",
            )

        if not hasattr(conn, "mcp_endpoint_client") or not conn.mcp_endpoint_client:
            return ActionResponse(
                action=Action.ERROR,
                response="MCP接入点客户端未初始化",
            )

        if not await conn.mcp_endpoint_client.is_ready():
            return ActionResponse(
                action=Action.ERROR,
                response="MCP接入点客户端未准备就绪",
            )

        try:
            # 转换参数为JSON字符串。说话人身份不写入参数，只放在 _meta。
            import json

            meta = None
            if speaker is not None and should_forward_speaker(
                getattr(conn, "config", None)
            ):
                meta = speaker_call_meta(speaker.speaker_id, speaker.name)

            args_str = json.dumps(arguments) if arguments else "{}"

            # 调用MCP接入点工具
            result = await call_mcp_endpoint_tool(
                conn.mcp_endpoint_client, tool_name, args_str, meta=meta
            )

            resultJson = None
            if isinstance(result, str):
                try:
                    resultJson = json.loads(result)
                except Exception as e:
                    pass

            # 视觉大模型不经过二次LLM处理
            if (
                resultJson is not None
                and isinstance(resultJson, dict)
                and "action" in resultJson
            ):
                return ActionResponse(
                    action=Action[resultJson["action"]],
                    response=resultJson.get("response", ""),
                )

            return ActionResponse(action=Action.REQLLM, result=str(result))

        except ValueError as e:
            return ActionResponse(action=Action.NOTFOUND, response=str(e))
        except Exception as e:
            return ActionResponse(action=Action.ERROR, response=str(e))

    def get_tools(self) -> Dict[str, ToolDefinition]:
        """获取所有MCP接入点工具（不含已禁用项）"""
        if (
            not hasattr(self.conn, "mcp_endpoint_client")
            or not self.conn.mcp_endpoint_client
        ):
            return {}

        tools = {}
        mcp_tools = self.conn.mcp_endpoint_client.get_available_tools()

        for tool in mcp_tools:
            func_def = tool.get("function", {})
            tool_name = func_def.get("name", "")

            if tool_name and not self._is_disabled(tool_name):
                tools[tool_name] = ToolDefinition(
                    name=tool_name, description=tool, tool_type=ToolType.MCP_ENDPOINT
                )

        return tools

    def has_tool(self, tool_name: str) -> bool:
        """检查是否有指定的MCP接入点工具（已禁用视为不可用）"""
        if (
            not hasattr(self.conn, "mcp_endpoint_client")
            or not self.conn.mcp_endpoint_client
        ):
            return False

        if self._is_disabled(tool_name):
            return False

        return self.conn.mcp_endpoint_client.has_tool(tool_name)
