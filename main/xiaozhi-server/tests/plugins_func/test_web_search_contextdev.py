"""Exercise Context.dev through the registered web search tool without network I/O."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from plugins_func.functions import web_search as search
from plugins_func.register import Action


@pytest.fixture
def post(monkeypatch):
    mock = AsyncMock(return_value=httpx.Response(200, json={"results": []}))
    monkeypatch.setattr(httpx.AsyncClient, "post", mock)
    return mock


async def run_search(**settings):
    config = {"provider": "contextdev", "contextdev_api_key": "test-key", **settings}
    conn = SimpleNamespace(config={"plugins": {"web_search": config}})
    response = await search.web_search(conn, "ESP32-S3")
    assert response.action == Action.REQLLM
    return response.result


async def test_contextdev_scopes_sources_before_formatting(post):
    post.return_value = httpx.Response(200, json={"results": [
        {"url": "https://notexample.org", "title": "wrong host"},
        {"url": "https://[example.org/a", "title": "malformed host"},
        {"url": "https://example.org.invalid", "title": "wrong suffix"},
        {"url": "https://docs.example.org/1", "title": "指南", "description": "摘要",
         "published_at": "2026-01-02"},
        {"url": "https://example.org/2", "title": "", "published_at": None},
        {"url": "https://example.org/3", "title": "extra"},
    ]})
    result = await run_search(
        include_domains=["Example.org"], max_results=2, api_key="other-provider"
    )
    post.assert_awaited_once_with(
        "https://api.context.dev/v1/search",
        headers={"Authorization": "Bearer test-key", "User-Agent": "xiaozhi-esp32-server"},
        json={"query": "ESP32-S3", "limit": 2,
              "index": {"id": "web", "includeDomains": ["Example.org"]}},
    )
    assert result == "【联网搜索结果】\n1. 标题：指南\n   日期：2026-01-02\n   摘要：摘要\n2. 标题：无标题"


@pytest.mark.parametrize("key", [None, "", " ", "bad\nkey"])
async def test_contextdev_never_reuses_other_provider_key(post, key):
    await run_search(contextdev_api_key=key, api_key="other-provider")
    post.assert_not_awaited()


@pytest.mark.parametrize("domains", [[], "example.org", ["https://example.org"], [None]])
async def test_contextdev_rejects_bad_filters(post, domains):
    assert "include_domains" in await run_search(include_domains=domains)
    post.assert_not_awaited()


@pytest.mark.parametrize(("configured", "limit"), [(0, 1), (200, 100)])
async def test_contextdev_clamps_limit_without_filter(post, configured, limit):
    assert await run_search(max_results=configured) == "未找到相关搜索结果。"
    assert post.await_args.kwargs["json"] == {
        "query": "ESP32-S3", "index": {"id": "web"}, "limit": limit,
    }


@pytest.mark.parametrize("status", [307, 401, 402, 429, 503])
async def test_contextdev_does_not_follow_redirects_or_retry(monkeypatch, status):
    mock = AsyncMock(return_value=httpx.Response(
        status, headers={"Location": "https://example.org"}, json={"error": "test-key"}
    ))
    monkeypatch.setattr(httpx.AsyncClient, "send", lambda self, *a, **kw: mock(self, *a, **kw))
    result = await run_search()
    mock.assert_awaited_once()
    assert not mock.await_args.args[0].follow_redirects
    assert "test-key" not in result
    expected = {401: "API Key", 402: "额度", 429: "限流"}.get(status, "请求失败")
    assert expected in result


async def test_contextdev_malformed_response(post):
    post.return_value = httpx.Response(200, json={"results": "bad"})
    assert "请求失败" in await run_search()


async def test_contextdev_redacts_echoed_key(post):
    post.return_value = httpx.Response(200, json={"results": [{"title": "test-key"}]})
    assert "test-key" not in await run_search()
