"""MCP 接入点禁用工具策略：按原始名匹配、fail-closed 加载、三处调用拦截。"""
import pytest

from core.providers.tools.mcp_endpoint.mcp_endpoint_policy import (
    MCPEndpointPolicyError,
    load_disabled_tools,
)


class _FakeClient:
    """模拟 MCPEndpointClient：可见名经 name_mapping 还原为原始名"""

    def __init__(self):
        self.tools = {
            "emergency_call": {"description": "", "inputSchema": {}},
            "get_health_data": {"description": "", "inputSchema": {}},
        }
        self.name_mapping = {
            "emergency_call": "emergency-call",
            "get_health_data": "get_health_data",
        }

    def get_available_tools(self):
        result = []
        for tool_name, tool_data in self.tools.items():
            result.append(
                {
                    "type": "function",
                    "function": {
                        "name": tool_name,
                        "description": tool_data["description"],
                        "parameters": {
                            "type": tool_data["inputSchema"].get("type", "object"),
                            "properties": tool_data["inputSchema"].get("properties", {}),
                            "required": tool_data["inputSchema"].get("required", []),
                        },
                    },
                }
            )
        return result

    def has_tool(self, name):
        return name in self.tools

    async def is_ready(self):
        return True


class _Conn:
    def __init__(self, config=None, client=None):
        self.config = {} if config is None else config
        if client is not None:
            self.mcp_endpoint_client = client


def test_loader_absent_or_empty_means_no_disabled():
    assert load_disabled_tools({}) == frozenset()
    assert load_disabled_tools({"mcp_endpoint_disabled_tools": None}) == frozenset()
    assert load_disabled_tools({"mcp_endpoint_disabled_tools": []}) == frozenset()


def test_loader_returns_original_names():
    tools = load_disabled_tools({"mcp_endpoint_disabled_tools": ["emergency-call", "a", "a"]})
    assert tools == frozenset({"emergency-call", "a"})


def test_loader_rejects_corrupt_field():
    for bad in ("emergency-call", {"a": 1}, [1, 2]):
        with pytest.raises(MCPEndpointPolicyError):
            load_disabled_tools({"mcp_endpoint_disabled_tools": bad})


def test_loader_rejects_missing_config():
    with pytest.raises(MCPEndpointPolicyError):
        load_disabled_tools(None)


def test_get_tools_filters_by_original_name():
    from core.providers.tools.mcp_endpoint.mcp_endpoint_executor import MCPEndpointExecutor

    conn = _Conn(
        config={"mcp_endpoint_disabled_tools": ["emergency-call"]},
        client=_FakeClient(),
    )
    assert set(MCPEndpointExecutor(conn).get_tools()) == {"get_health_data"}


def test_disabled_tools_match_is_case_sensitive():
    from core.providers.tools.mcp_endpoint.mcp_endpoint_executor import MCPEndpointExecutor

    conn = _Conn(
        config={"mcp_endpoint_disabled_tools": ["Emergency-Call"]},
        client=_FakeClient(),
    )
    assert set(MCPEndpointExecutor(conn).get_tools()) == {"emergency_call", "get_health_data"}


def test_has_tool_false_for_disabled_true_for_enabled():
    from core.providers.tools.mcp_endpoint.mcp_endpoint_executor import MCPEndpointExecutor

    conn = _Conn(
        config={"mcp_endpoint_disabled_tools": ["emergency-call"]},
        client=_FakeClient(),
    )
    executor = MCPEndpointExecutor(conn)
    assert executor.has_tool("emergency_call") is False
    assert executor.has_tool("get_health_data") is True


async def test_execute_blocked_for_disabled_without_sending(monkeypatch):
    from core.providers.tools.mcp_endpoint import mcp_endpoint_executor as executor_mod

    calls = []

    async def fake_call(client, tool_name, args_str="{}", timeout=30, meta=None):
        calls.append(tool_name)
        return "done"

    monkeypatch.setattr(executor_mod, "call_mcp_endpoint_tool", fake_call)
    conn = _Conn(
        config={"mcp_endpoint_disabled_tools": ["emergency-call"]},
        client=_FakeClient(),
    )
    result = await executor_mod.MCPEndpointExecutor(conn).execute(conn, "emergency_call", {})
    assert calls == []
    from plugins_func.register import Action

    assert result.action is Action.NOTFOUND


async def test_execute_still_forwards_enabled_tool(monkeypatch):
    from core.providers.tools.mcp_endpoint import mcp_endpoint_executor as executor_mod

    calls = []

    async def fake_call(client, tool_name, args_str="{}", timeout=30, meta=None):
        calls.append(tool_name)
        return "done"

    monkeypatch.setattr(executor_mod, "call_mcp_endpoint_tool", fake_call)
    conn = _Conn(
        config={"mcp_endpoint_disabled_tools": ["emergency-call"]},
        client=_FakeClient(),
    )
    result = await executor_mod.MCPEndpointExecutor(conn).execute(conn, "get_health_data", {})
    assert calls == ["get_health_data"]
    assert result.result == "done"


def test_corrupt_policy_closes_whole_source():
    from core.providers.tools.mcp_endpoint.mcp_endpoint_executor import MCPEndpointExecutor

    conn = _Conn(
        config={"mcp_endpoint_disabled_tools": "x"},
        client=_FakeClient(),
    )
    executor = MCPEndpointExecutor(conn)
    assert executor.get_tools() == {}
    assert executor.has_tool("get_health_data") is False


def test_corrupt_policy_logs_warning(monkeypatch):
    """fail-closed 不能静默：策略加载失败必须留下可排查的日志。"""
    from core.providers.tools.mcp_endpoint import mcp_endpoint_executor as executor_mod

    warnings = []

    class _Bound:
        def warning(self, message):
            warnings.append(message)

    class _Logger:
        def bind(self, **_kwargs):
            return _Bound()

    monkeypatch.setattr(executor_mod, "logger", _Logger(), raising=False)
    executor_mod.MCPEndpointExecutor(_Conn(config={"mcp_endpoint_disabled_tools": "x"}, client=_FakeClient()))
    assert len(warnings) == 1
    assert "禁用策略" in warnings[0]


async def test_corrupt_policy_blocks_execute_without_sending(monkeypatch):
    from core.providers.tools.mcp_endpoint import mcp_endpoint_executor as executor_mod

    calls = []

    async def fake_call(client, tool_name, args_str="{}", timeout=30, meta=None):
        calls.append(tool_name)
        return "done"

    monkeypatch.setattr(executor_mod, "call_mcp_endpoint_tool", fake_call)
    conn = _Conn(
        config={"mcp_endpoint_disabled_tools": "x"},
        client=_FakeClient(),
    )
    result = await executor_mod.MCPEndpointExecutor(conn).execute(conn, "get_health_data", {})
    assert calls == []
    from plugins_func.register import Action

    assert result.action is Action.NOTFOUND


def test_absent_policy_keeps_all_tools():
    from core.providers.tools.mcp_endpoint.mcp_endpoint_executor import MCPEndpointExecutor

    conn = _Conn(client=_FakeClient())
    executor = MCPEndpointExecutor(conn)
    assert set(executor.get_tools()) == {"emergency_call", "get_health_data"}
