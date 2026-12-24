"""仅供 manager-api 查询共享 MCP 的服务键或工具原名，不提供 tools/call。"""
import asyncio
import hashlib
import hmac

from aiohttp import web

from core.providers.tools.server_mcp.mcp_client import ServerMCPClient
from core.providers.tools.server_mcp.settings import read_servers, settings_path


class SharedMcpHandler:
    def __init__(self, config):
        self.config = config
        self.probes = asyncio.Semaphore(4)

    async def get(self, request):
        secret = self.config.get('manager-api', {}).get('secret')
        if not isinstance(secret, str) or not secret.strip() or '你的' in secret:
            raise web.HTTPForbidden()
        token = hmac.new(secret.encode(), b'shared-mcp-catalog:v1', hashlib.sha256).hexdigest()
        if not hmac.compare_digest(request.headers.get('Authorization', '').encode(), f'Bearer {token}'.encode()):
            raise web.HTTPForbidden()
        try:
            servers = read_servers(settings_path())
        except (OSError, ValueError, TypeError, KeyError):
            raise web.HTTPServiceUnavailable(text='Invalid shared MCP configuration')
        key = request.query.get('server')
        if key is None:
            return web.json_response(list(servers))
        if key not in servers:
            raise web.HTTPNotFound()
        if self.probes.locked():
            raise web.HTTPServiceUnavailable(text='Discovery busy')
        async with self.probes:
            client = ServerMCPClient(servers[key])
            try:
                await asyncio.wait_for(client.initialize(), timeout=10)
                if not client.discovery_complete:
                    raise ValueError('Incomplete tools/list')
                return web.json_response(sorted({tool.name for tool in client.tools}))
            except Exception:
                # SDK 异常可能包含上游地址或凭据，不传给页面。
                raise web.HTTPServiceUnavailable(text='Shared MCP discovery failed') from None
            finally:
                await client.cleanup()
