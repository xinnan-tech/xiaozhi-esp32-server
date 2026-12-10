import hashlib
import hmac
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from core.api import shared_mcp_handler as catalog


async def test_catalog_is_authenticated_lazy_and_only_returns_names(tmp_path, monkeypatch):
    settings = tmp_path / 'servers.json'
    settings.write_text(json.dumps({'mcpServers': {'huiyu': {'url': 'http://test.invalid'}, 'Calendar': {'command': 'fixture'}}}))
    monkeypatch.setattr(catalog, 'settings_path', lambda: settings)
    client = SimpleNamespace(discovery_complete=True, initialize=AsyncMock(), cleanup=AsyncMock(), tools=[SimpleNamespace(name='Check.Health')])
    factory = Mock(return_value=client)
    monkeypatch.setattr(catalog, 'ServerMCPClient', factory)
    app = web.Application()
    app.router.add_get('/catalog', catalog.SharedMcpHandler({'manager-api': {'secret': 'fixture'}}).get)
    auth = {'Authorization': 'Bearer ' + hmac.new(b'fixture', b'shared-mcp-catalog:v1', hashlib.sha256).hexdigest()}
    async with TestClient(TestServer(app)) as http:
        assert (await http.get('/catalog?server=huiyu')).status == 403
        assert await (await http.get('/catalog', headers=auth)).json() == ['huiyu', 'Calendar']
        assert (await http.get('/catalog?server=unconfigured', headers=auth)).status == 404
        factory.assert_not_called()
        assert await (await http.get('/catalog?server=huiyu', headers=auth)).json() == ['Check.Health']
        factory.assert_called_once_with({'url': 'http://test.invalid'})
        client.cleanup.assert_awaited_once()
        client.initialize.side_effect = RuntimeError('private upstream address')
        bad = await http.get('/catalog?server=huiyu', headers=auth)
        assert bad.status == 503 and 'private upstream address' not in await bad.text()
        assert client.cleanup.await_count == 2
        client.initialize.side_effect = None
        client.discovery_complete = False
        assert (await http.get('/catalog?server=huiyu', headers=auth)).status == 503
        settings.write_text('{broken')
        assert (await http.get('/catalog', headers=auth)).status == 503
