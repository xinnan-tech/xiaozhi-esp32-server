"""MCP接入点禁用工具策略加载。

只读连接配置、返回禁用的原始工具名集合；不写任何进程级全局状态。
旧版管理端不下发 mcp_endpoint_disabled_tools 时按空集合兼容；
字段存在但格式损坏时抛错，由调用方对该接入点来源整体关闭（fail-closed），
不得当作空集合放行。
"""


class MCPEndpointPolicyError(Exception):
    """禁用集合字段存在但格式损坏，无法确认策略。"""


def load_disabled_tools(config) -> frozenset:
    """从连接配置加载禁用工具的原始名集合。

    :param config: 连接配置字典（conn.config）
    :return: 禁用的原始工具名集合；无禁用项时为空集合
    :raises MCPEndpointPolicyError: 配置缺失或字段损坏，无法确认策略
    """
    if not isinstance(config, dict):
        raise MCPEndpointPolicyError("连接配置缺失，无法确认禁用策略")
    raw = config.get("mcp_endpoint_disabled_tools")
    if raw is None:
        # 旧版管理端未下发该字段，按空集合兼容
        return frozenset()
    if not isinstance(raw, list) or not all(isinstance(name, str) for name in raw):
        raise MCPEndpointPolicyError("mcp_endpoint_disabled_tools 必须是字符串数组")
    return frozenset(raw)
