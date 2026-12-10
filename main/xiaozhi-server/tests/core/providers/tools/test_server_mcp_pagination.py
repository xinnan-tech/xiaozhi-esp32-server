"""服务端 MCP 初始化必须读取 tools/list 的全部分页。"""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from unittest.mock import Mock

import anyio
import pytest
from mcp import ClientSession
from mcp.types import ListToolsResult, Tool

from core.providers.tools.server_mcp import mcp_client


def _page(names, next_cursor=None):
    return ListToolsResult(
        tools=[Tool(name=name, description=name,
                    input_schema={"type": "object", "properties": {}})
               for name in names],
        next_cursor=next_cursor,
    )


def _session_fixture(monkeypatch, pages, exit_gate=None):
    """pages 可以是 {游标: 结果}，也可以是接收游标返回结果的函数。

    exit_gate 给定时，会话退出会卡在它上面，用来模拟"worker 抛错后还在关传输层"。
    """
    requests = []
    resolve = pages if callable(pages) else pages.__getitem__

    class Session(ClientSession):
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            if exit_gate is not None:
                await exit_gate.wait()

        async def initialize(self):
            pass

        async def send_request(self, request, response_type, **_kwargs):
            cursor = request.params.cursor if request.params else None
            requests.append(cursor)
            result = resolve(cursor)
            if isinstance(result, Exception):
                raise result
            return result

    @asynccontextmanager
    async def transport(_params):
        send, receive = anyio.create_memory_object_stream(10)
        async with send, receive:
            yield receive, send

    monkeypatch.setattr(mcp_client, "ClientSession", Session)
    monkeypatch.setattr(mcp_client, "stdio_client", transport)
    monkeypatch.setattr(mcp_client, "setup_logging", Mock())
    return requests


@pytest.mark.parametrize("pages,expected_cursors,expected_names", [
    ({None: _page(["first", "last.tool"])},
     [None], ["first", "last_tool"]),
    ({None: _page(["first"], "page2"),
      "page2": _page(["last.tool"])},
     [None, "page2"], ["first", "last_tool"]),
    ({None: _page(["first"], "page2"),
      "page2": _page([], "page3"),
      "page3": _page(["last.tool"])},
     [None, "page2", "page3"], ["first", "last_tool"]),
    # 空字符串游标不是有效游标，和 None 一样表示没有下一页：不再多发一次请求
    ({None: _page(["first"], "")},
     [None], ["first"]),
    ({None: _page([])}, [None], []),
])
def test_initialization_registers_all_pages(
    monkeypatch, pages, expected_cursors, expected_names
):
    requests = _session_fixture(monkeypatch, pages)

    async def run():
        client = mcp_client.ServerMCPClient({"command": "fixture"})
        try:
            await asyncio.wait_for(client.initialize(), timeout=2)
            assert client.is_connected()
            assert requests == expected_cursors
            assert list(client.tools_dict) == expected_names
            assert [tool["function"]["name"]
                    for tool in client.get_available_tools()] == expected_names
            if "last_tool" in expected_names:
                assert client.name_mapping["last_tool"] == "last.tool"
        finally:
            await client.cleanup()

    asyncio.run(run())


def test_page_error_fails_initialization(monkeypatch):
    """翻页中途报错仍然整体失败，不注册半套工具。"""
    _session_fixture(monkeypatch, {None: _page(["first"], "page2"),
                                   "page2": RuntimeError("page unavailable")})

    async def run():
        client = mcp_client.ServerMCPClient({"command": "fixture"})
        try:
            with pytest.raises(RuntimeError):
                await asyncio.wait_for(client.initialize(), timeout=2)
            assert not client.is_connected()
            assert client.get_available_tools() == []
        finally:
            await client.cleanup()

    asyncio.run(run())


def test_failure_reported_while_worker_still_unwinding(monkeypatch):
    """worker 抛错后还在关传输层，这期间 initialize() 必须已经把失败抛出来。"""
    gate = asyncio.Event()
    _session_fixture(monkeypatch, {None: _page(["first"], "page2"),
                                   "page2": RuntimeError("page unavailable")},
                     exit_gate=gate)

    async def run():
        client = mcp_client.ServerMCPClient({"command": "fixture"})
        try:
            with pytest.raises(RuntimeError):
                await asyncio.wait_for(client.initialize(), timeout=2)
            # 这时候 worker 还卡在关流，说明异常不是靠 done() 判出来的
            assert not client._worker_task.done()
        finally:
            gate.set()
            await client.cleanup()

    asyncio.run(run())


def test_repeated_cursor_keeps_collected_pages(monkeypatch):
    """游标回环时截断注册，已取到的工具不能因为服务器分页有问题被清零。"""
    requests = _session_fixture(monkeypatch, {None: _page(["first"], "page2"),
                                              "page2": _page([], "page2")})

    async def run():
        client = mcp_client.ServerMCPClient({"command": "fixture"})
        try:
            await asyncio.wait_for(client.initialize(), timeout=2)
            assert not client.discovery_complete
            assert requests == [None, "page2"]
            assert list(client.tools_dict) == ["first"]
        finally:
            await client.cleanup()

    asyncio.run(run())


def test_pagination_respects_time_budget(monkeypatch):
    """翻页超过时间预算就按已取到的页注册，不让整台服务器被外层超时判死。"""
    monkeypatch.setattr(mcp_client, "TOOL_LIST_TIME_BUDGET", 0)
    requests = _session_fixture(monkeypatch, {None: _page(["first"], "page2"),
                                              "page2": _page(["last.tool"])})

    async def run():
        client = mcp_client.ServerMCPClient({"command": "fixture"})
        try:
            await asyncio.wait_for(client.initialize(), timeout=2)
            assert requests == [None]
            assert list(client.tools_dict) == ["first"]
        finally:
            await client.cleanup()

    asyncio.run(run())


def test_pagination_stops_at_page_cap(monkeypatch):
    """服务器每次返回新游标时，翻到页数上限就停，不会无限翻。"""
    counter = {"n": 0}

    def resolve(_cursor):
        counter["n"] += 1
        return _page([f"tool{counter['n']}"], str(counter["n"]))

    requests = _session_fixture(monkeypatch, resolve)

    async def run():
        client = mcp_client.ServerMCPClient({"command": "fixture"})
        try:
            await asyncio.wait_for(client.initialize(), timeout=10)
            assert len(requests) == mcp_client.MAX_TOOL_LIST_PAGES
            assert len(client.tools_dict) == mcp_client.MAX_TOOL_LIST_PAGES
        finally:
            await client.cleanup()

    asyncio.run(run())
