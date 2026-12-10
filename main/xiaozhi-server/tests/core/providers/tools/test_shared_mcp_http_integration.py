"""Exercise real Streamable HTTP sessions against a local, inert MCP service."""
import hashlib
import hmac
import json
from types import SimpleNamespace

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

from core.api import shared_mcp_handler as catalog
from core.providers.tools.server_mcp import mcp_client, mcp_manager
from core.providers.tools.server_mcp.mcp_executor import ServerMCPExecutor
from plugins_func.register import Action


async def test_shared_discovery_and_role_reconnect_over_streamable_http(tmp_path, monkeypatch):
    # Ignore host proxy settings: this transport test must stay on loopback.
    monkeypatch.setenv('NO_PROXY', '127.0.0.1,localhost,::1')
    calls = []
    methods = []

    async def rpc(request):
        msg = await request.json()
        method = msg['method']
        methods.append(method)
        if method == 'initialize':
            result = {'protocolVersion': msg['params']['protocolVersion'], 'capabilities': {'tools': {}},
                      'serverInfo': {'name': 'fixture (not the JSON key)', 'version': '1'}}
        elif method.startswith('notifications/'):
            return web.Response(status=202)
        elif method == 'tools/list':
            second_page = (msg.get('params') or {}).get('cursor') == 'more'
            name = 'sample.notify' if second_page else 'sample_read'
            result = {'tools': [{'name': name, 'description': 'fixture', 'inputSchema': {'type': 'object'}}]}
            if not second_page:
                result['nextCursor'] = 'more'
        elif method == 'tools/call':
            calls.append(msg['params']['name'])
            result = {'content': [{'type': 'text', 'text': 'test only'}]}
        else:
            raise web.HTTPBadRequest()
        return web.json_response({'jsonrpc': '2.0', 'id': msg['id'], 'result': result})

    settings = tmp_path / 'catalog.json'
    monkeypatch.setattr(catalog, 'settings_path', lambda: settings)
    monkeypatch.setattr(mcp_manager, 'settings_path', lambda: settings)
    monkeypatch.setattr(mcp_client, 'setup_logging', lambda: mcp_manager.logger)
    upstream = web.Application()
    upstream.router.add_post('/mcp', rpc)
    async with TestServer(upstream) as server:
        settings.write_text(json.dumps({'mcpServers': {'huiyu': {'url': str(server.make_url('/mcp')), 'transport': 'streamable-http'}}}))
        private = web.Application()
        private.router.add_get('/catalog', catalog.SharedMcpHandler({'manager-api': {'secret': 'test'}}).get)
        headers = {'Authorization': 'Bearer ' + hmac.new(b'test', b'shared-mcp-catalog:v1', hashlib.sha256).hexdigest()}
        async with TestClient(TestServer(private)) as manager:
            assert await (await manager.get('/catalog', headers=headers)).json() == ['huiyu']
            discovery = await manager.get('/catalog?server=huiyu', headers=headers)
            assert discovery.status == 200, methods
            assert await discovery.json() == ['sample.notify', 'sample_read']
            assert calls == []
        for config, allowed in [({'mcp_server_disabled_tools': {'huiyu': ['sample.notify']}}, False),
                                ({}, True), ({'mcp_server_disabled_tools': {}}, True)]:
            conn = SimpleNamespace(config=config)
            ex = ServerMCPExecutor(conn)
            await ex.initialize()
            try:
                assert ('sample_notify' in ex.get_tools()) == allowed
                before = len(calls)
                answer = await ex.execute(conn, 'sample_notify', {})
                assert answer.action is (Action.REQLLM if allowed else Action.NOTFOUND)
                assert calls[before:] == (['sample.notify'] if allowed else [])
            finally:
                await ex.cleanup()
