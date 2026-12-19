import asyncio
import importlib
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

from core.providers.tools import dyclaw_client
from core.providers.tools.dyclaw_client import DyclawBusy, DyclawClient, DyclawSettings, _Reply
from core.providers.tools.server_plugins.plugin_executor import ServerPluginExecutor
from plugins_func.register import Action


plugin = importlib.import_module("plugins_func.functions.query_dyclaw_knowledge")
SESSION_ID = "12345678-1234-4321-8234-123456789abc"
URL = "https://dyclaw.invalid"


def plugin_config(url=URL, username="user", password="password", session_id=SESSION_ID):
    return {"url": url, "username": username, "password": password, "knowledge_session_id": session_id}


def event(seq, kind, **data):
    return {"event": {"seq": seq, "type": kind, "data": data}}


def test_reply_matches_only_the_requested_turn_across_pages():
    reply = _Reply(5, "ours")
    assert reply.read([
        event(5, "turn/end", turn="old"),
        event(6, "turn/start", turn="other"),
        event(7, "user/message", source={"rpcId": "other"}),
        event(8, "assistant/message", turn="other", content=[{"type": "text", "text": "不要使用"}]),
        event(9, "turn/end", turn="other"),
        event(10, "turn/start", turn="ours"),
        event(11, "user/message", source={"rpcId": "ours"}),
    ]) is None
    assert reply.read([
        event(11, "user/message", source={"rpcId": "ours"}),
        event(12, "assistant/message", turn="ours", content=[{"type": "text", "text": "政策依据"}]),
    ]) is None
    assert reply.read([event(13, "turn/end", turn="ours")]) == "政策依据"


async def test_demo_protocol_logs_in_and_posts_once():
    request_id = None
    seen = []

    def respond(request):
        nonlocal request_id
        seen.append(request.url.path)
        body = json.loads(request.content)
        if request.url.path == "/api/login":
            assert body == {"username": "test-user", "password": "test-password"}
            return httpx.Response(200, json={}, headers={"Set-Cookie": "dsh=test; Path=/; Secure"})
        assert request.headers["cookie"] == "dsh=test"
        assert body["type"] == "client-request"
        assert "/api/" + body["method"] == request.url.path
        payload = body["payload"]["args"]["request"]
        if body["method"] == "session/prompt":
            assert payload["sessionId"] == SESSION_ID
            assert payload["mode"] == "queue"
            assert payload["content"] == [{"type": "text", "text": "差旅标准"}]
            request_id = payload["requestId"]
            value = {"accepted": True}
        else:
            assert payload["address"] == {"kind": "session", "sessionId": SESSION_ID}
            records = [] if request_id is None else [
                event(2, "turn/start", turn="current"),
                event(3, "user/message", source={"rpcId": request_id}),
                event(4, "assistant/message", turn="current", content=[{"type": "text", "text": "知识库答案"}]),
                event(5, "turn/end", turn="current"),
            ]
            value = {"cursor": 1 if request_id is None else 5, "records": records}
        return httpx.Response(200, json={"type": "server-response", "rpcId": body["rpcId"],
                                        "result": {"ok": True, "value": value}})

    class MockClient(httpx.AsyncClient):
        async def send(self, request, **kwargs):
            response = await self._send_single_request(request)
            await response.aread()
            return response

    async with MockClient(base_url="https://dyclaw.invalid", transport=httpx.MockTransport(respond)) as http:
        client = DyclawClient(http)
        await client.login("test-user", "test-password")
        assert await client.ask(SESSION_ID, "差旅标准") == "知识库答案"
    assert seen == ["/api/login", "/api/session/page", "/api/session/prompt", "/api/session/page"]


async def test_busy_session_never_posts():
    client = DyclawClient(None)
    client.session = AsyncMock(return_value={"cursor": 1, "records": [event(1, "turn/start", turn="busy")]})
    with pytest.raises(DyclawBusy):
        await client.ask(SESSION_ID, "差旅标准")
    assert client.session.await_count == 1


async def test_lookup_timeout_releases_lock(monkeypatch):
    settings = DyclawSettings("https://dyclaw.invalid", "user", "password", SESSION_ID)
    monkeypatch.setattr(DyclawClient, "login", AsyncMock())
    waiting = asyncio.Event()

    async def block(*args):
        await waiting.wait()

    ask = AsyncMock(side_effect=block)
    monkeypatch.setattr(DyclawClient, "ask", ask)
    with pytest.raises(asyncio.TimeoutError):
        await dyclaw_client.query_knowledge(settings, "question", 0.05)
    ask.side_effect = None
    ask.return_value = "answer"
    assert await dyclaw_client.query_knowledge(settings, "question", 1) == "answer"


@pytest.mark.parametrize("failure, expected", [
    (None, "政策答案"),
    (DyclawBusy(), "正在处理"),
    (asyncio.TimeoutError(), "规定时间"),
    (httpx.ConnectError("private detail"), "暂时无法"),
])
async def test_selected_tool_calls_fixed_session(monkeypatch, tmp_path, failure, expected):
    monkeypatch.setenv("XIAOZHI_DYCLAW_ALLOWED_ORIGINS", URL)
    monkeypatch.setattr(plugin, "get_project_dir", lambda: tmp_path)
    lookup = AsyncMock(return_value="政策答案", side_effect=failure)
    monkeypatch.setattr(plugin, "query_knowledge", lookup)
    conn = SimpleNamespace(
        config={"tool_call_timeout": 12, "selected_module": {"Intent": "selected"},
                "Intent": {"selected": {"functions": [plugin.TOOL_NAME]}}},
        dyclaw_knowledge_config=plugin_config(),
        logger=Mock(),
    )
    executor = ServerPluginExecutor(conn)
    assert plugin.TOOL_NAME in executor.get_tools()
    response = await executor.execute(conn, plugin.TOOL_NAME, {"question": "西安差旅标准？"})
    assert response.action is Action.RESPONSE
    assert expected in response.response
    settings, question, timeout = lookup.await_args.args
    assert settings.session_id == SESSION_ID
    assert question.endswith("西安差旅标准？")
    assert timeout == 10
    assert "private detail" not in response.response


@pytest.mark.parametrize("config", [None, plugin_config(password=""), plugin_config(url="https://other.invalid")])
async def test_missing_or_disallowed_config_does_not_call_remote(monkeypatch, tmp_path, config):
    data = tmp_path / "data"
    data.mkdir()
    (data / ".dyclaw.yaml").write_text(json.dumps(plugin_config()), encoding="utf-8")
    monkeypatch.setattr(plugin, "get_project_dir", lambda: tmp_path)
    monkeypatch.setenv("XIAOZHI_DYCLAW_ALLOWED_ORIGINS", URL)
    lookup = AsyncMock()
    monkeypatch.setattr(plugin, "query_knowledge", lookup)
    conn = SimpleNamespace(config={"plugins": {plugin.TOOL_NAME: plugin_config()}},
                           dyclaw_knowledge_config=config, logger=Mock())
    response = await plugin.query_dyclaw_knowledge(conn, question="差旅标准")
    assert "尚未配置" in response.response
    lookup.assert_not_awaited()


async def test_two_agents_use_their_own_credentials_and_sessions(monkeypatch):
    configs = [
        plugin_config(),
        plugin_config("https://second.invalid:8443", "user-two", "password-two", "9a57ff6d-6cc9-4162-a381-da717dd8a58f"),
    ]
    monkeypatch.setenv("XIAOZHI_DYCLAW_ALLOWED_ORIGINS", f"{URL}/, {configs[1]['url']}")
    lookup = AsyncMock(return_value="知识库答案")
    monkeypatch.setattr(plugin, "query_knowledge", lookup)
    for config in configs:
        conn = SimpleNamespace(config={}, dyclaw_knowledge_config=config, logger=Mock())
        result = await plugin.query_dyclaw_knowledge(conn, "差旅标准")
        assert result.response == "知识库答案"
    received = [call.args[0] for call in lookup.await_args_list]
    assert [(value.url, value.username, value.password, value.session_id) for value in received] == [
        (config["url"], config["username"], config["password"], config["knowledge_session_id"]) for config in configs
    ]


async def test_separate_sessions_do_not_block_each_other(monkeypatch):
    first = DyclawSettings(URL, "user", "secret", SESSION_ID)
    second = DyclawSettings(URL, "user-two", "secret-two", "9a57ff6d-6cc9-4162-a381-da717dd8a58f")
    started = asyncio.Event()
    release = asyncio.Event()

    async def ask(session_id, question):
        if session_id == first.session_id:
            started.set()
            await release.wait()
        return "answer"

    monkeypatch.setattr(DyclawClient, "login", AsyncMock())
    monkeypatch.setattr(DyclawClient, "ask", AsyncMock(side_effect=ask))
    pending = asyncio.create_task(dyclaw_client.query_knowledge(first, "question", 2))
    try:
        await asyncio.wait_for(started.wait(), 1)
        with pytest.raises(DyclawBusy):
            await dyclaw_client.query_knowledge(first, "question", 1)
        assert await dyclaw_client.query_knowledge(second, "question", 1) == "answer"
    finally:
        release.set()
        assert await pending == "answer"
