from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from core.providers.tools.server_mcp import mcp_manager
from core.providers.tools.server_mcp.mcp_executor import ServerMCPExecutor
from plugins_func.register import Action


async def executor_with(monkeypatch, config):
    services = {key: {'url': key} for key in ('huiyu', 'calendar')}
    calls = []

    class Client(mcp_manager.ServerMCPClient):
        def __init__(self, cfg):
            self.service = cfg['url']
            names = ['shared', 'query.health', 'mcp_query'] if self.service == 'huiyu' else ['shared']
            self.tools = [SimpleNamespace(name=n, description=self.service + '/' + n, input_schema={}) for n in names]
            self.tools_dict = {t.name.replace('.', '_'): t for t in self.tools}

        initialize = AsyncMock()
        cleanup = AsyncMock()

        async def call_tool(self, name, arguments, **kwargs):
            calls.append((self.service, name))
            return 'ok'

    monkeypatch.setattr(mcp_manager, 'ServerMCPClient', Client)
    monkeypatch.setattr(mcp_manager.ServerMCPManager, 'load_config', lambda self: services)
    conn = SimpleNamespace(config=config)
    executor = ServerMCPExecutor(conn)
    await executor.initialize()
    return executor, conn, calls


async def test_raw_names_and_duplicate_services_are_independently_selectable(monkeypatch):
    old, _, _ = await executor_with(monkeypatch, {})
    legacy = {tool.description['function']['description']: name for name, tool in old.get_tools().items()}
    assert set(legacy) == {'huiyu/shared', 'calendar/shared', 'huiyu/query.health', 'huiyu/mcp_query'}
    assert legacy['huiyu/query.health'] == 'query_health'
    assert legacy['huiyu/mcp_query'] == 'mcp_query'
    ex, conn, calls = await executor_with(monkeypatch, {'mcp_server_disabled_tools': {'huiyu': ['shared', 'query.health']}})
    for blocked in (legacy['huiyu/shared'], 'query_health'):
        assert blocked not in ex.get_tools() and not ex.has_tool(blocked)
        assert (await ex.execute(conn, blocked, {})).action is Action.NOTFOUND
    assert calls == []
    assert (await ex.execute(conn, legacy['calendar/shared'], {})).result == 'ok'
    assert (await ex.execute(conn, 'mcp_query', {})).result == 'ok'
    assert calls == [('calendar', 'shared'), ('huiyu', 'mcp_query')]
    assert set(old.get_tools()) == set(legacy.values())


async def test_withdrawn_tool_is_not_sent_after_reconnect(monkeypatch):
    ex, conn, _ = await executor_with(monkeypatch, {})
    conn.func_handler = SimpleNamespace(tool_manager=SimpleNamespace(refresh_tools=Mock()))
    old_client = ex.mcp_manager.clients['huiyu']
    old_client.call_tool = AsyncMock(side_effect=OSError('closed'))
    replacement = SimpleNamespace(initialize=AsyncMock(), tools=[], call_tool=AsyncMock(return_value='wrong'), cleanup=AsyncMock())
    monkeypatch.setattr(mcp_manager, 'ServerMCPClient', lambda config: replacement)
    assert (await ex.execute(conn, 'query_health', {})).action is Action.NOTFOUND
    replacement.call_tool.assert_not_awaited()
    assert not ex.has_tool('query_health') and 'query_health' not in ex.get_tools()
    conn.func_handler.tool_manager.refresh_tools.assert_called_once()


@pytest.mark.parametrize('bad', [None, [], {'huiyu': 'call'}, {'huiyu': [1]}])
async def test_corrupt_policy_never_opens_shared_source(monkeypatch, bad):
    ex, conn, calls = await executor_with(monkeypatch, {'mcp_server_disabled_tools': bad})
    assert ex.get_tools() == {}
    assert (await ex.execute(conn, 'query_health', {})).action is Action.NOTFOUND
    assert not calls
