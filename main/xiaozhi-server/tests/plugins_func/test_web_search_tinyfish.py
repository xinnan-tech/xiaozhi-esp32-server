"""Tests for the TinyFish source of the web_search plugin.

The HTTP layer is replaced with a fake client and every request is recorded.
Nothing here touches the network.
"""
import httpx
import pytest

from plugins_func.functions import web_search as web_search_module
from plugins_func.register import Action


class FakeResponse:
    def __init__(self, status_code=200, payload=None, invalid_json=False):
        self.status_code = status_code
        self.payload = payload
        self.invalid_json = invalid_json

    def json(self):
        if self.invalid_json:
            raise ValueError("not json")
        return self.payload


class FakeAsyncClient:
    """Stands in for httpx.AsyncClient and records what was requested."""

    requests = []
    response = None

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc_info):
        return False

    async def get(self, url, params=None, headers=None):
        FakeAsyncClient.requests.append({"url": url, "params": params, "headers": headers})
        return FakeAsyncClient.response


@pytest.fixture
def fake_http(monkeypatch):
    """Replace httpx.AsyncClient with the recording fake."""
    FakeAsyncClient.requests = []
    FakeAsyncClient.response = FakeResponse(payload={"query": "q", "results": [], "total_results": 0, "page": 0})
    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)
    return FakeAsyncClient


class FakeConn:
    def __init__(self, web_search_config):
        self.config = {"plugins": {"web_search": web_search_config}}


async def test_tinyfish_sends_key_header_and_query_only(fake_http):
    await web_search_module._search_tinyfish("tf-key", "上海天气", 5)

    [request] = fake_http.requests
    assert request["url"] == "https://api.search.tinyfish.ai"
    assert request["params"] == {"query": "上海天气"}
    assert request["headers"]["X-API-Key"] == "tf-key"
    assert request["headers"]["X-TF-Client-Name"] == "xiaozhi-esp32-server"
    assert request["headers"]["User-Agent"] == "xiaozhi-esp32-server"
    assert "Authorization" not in request["headers"]


async def test_tinyfish_formats_titles_dates_and_snippets_without_urls(fake_http):
    fake_http.response = FakeResponse(
        payload={
            "query": "q",
            "results": [
                {"position": 1, "site_name": "a.example", "url": "https://a.example/1", "title": "标题一", "snippet": "摘要一", "date": "2026-12-09"},
                {"position": 2, "site_name": "a.example", "url": "https://a.example/2", "title": "", "snippet": ""},
                {"position": 3, "site_name": "a.example", "url": "https://a.example/3", "title": "标题三", "snippet": "摘要三"},
            ],
            "total_results": 3,
            "page": 0,
        }
    )

    result = await web_search_module._search_tinyfish("tf-key", "q", 2)

    assert result == "【联网搜索结果】\n1. 标题：标题一\n   日期：2026-12-09\n   摘要：摘要一\n2. 标题：无标题"
    assert "https://" not in result


async def test_tinyfish_max_results_below_one_still_returns_one(fake_http):
    fake_http.response = FakeResponse(
        payload={"results": [{"title": "T1", "snippet": "S1"}, {"title": "T2", "snippet": "S2"}]}
    )

    assert await web_search_module._search_tinyfish("tf-key", "q", 0) == "【联网搜索结果】\n1. 标题：T1\n   摘要：S1"


async def test_tinyfish_empty_results(fake_http):
    assert await web_search_module._search_tinyfish("tf-key", "q", 3) == "未找到相关搜索结果。"


@pytest.mark.parametrize(
    ("status", "code", "message"),
    [
        (401, "INVALID_API_KEY", "联网搜索请求失败，请检查API Key是否正确。"),
        (401, "MISSING_API_KEY", "联网搜索请求失败，请检查API Key是否正确。"),
        (402, "INSUFFICIENT_CREDITS", "联网搜索请求被拒绝（TinyFish HTTP 402 INSUFFICIENT_CREDITS），请检查TinyFish账户。"),
        (400, "INVALID_INPUT", "联网搜索请求失败，请稍后重试。"),
        (429, "RATE_LIMIT_EXCEEDED", "联网搜索请求失败，请稍后重试。"),
        (503, "SERVICE_BUSY", "联网搜索请求失败，请稍后重试。"),
    ],
)
async def test_tinyfish_error_code(fake_http, status, code, message):
    fake_http.response = FakeResponse(
        status_code=status, payload={"error": {"code": code, "message": "denied"}}
    )

    assert await web_search_module._search_tinyfish("tf-key", "q", 3) == message


async def test_tinyfish_429_with_reason_asks_for_account_check(fake_http):
    fake_http.response = FakeResponse(
        status_code=429,
        payload={"error": {"code": "RATE_LIMIT_EXCEEDED", "message": "denied", "details": {"reason": "free_allowance_exhausted"}}},
    )

    assert (
        await web_search_module._search_tinyfish("tf-key", "q", 3)
        == "联网搜索请求被拒绝（TinyFish HTTP 429 RATE_LIMIT_EXCEEDED），请检查TinyFish账户。"
    )


async def test_tinyfish_non_json_error_body(fake_http):
    fake_http.response = FakeResponse(status_code=502, invalid_json=True)

    assert await web_search_module._search_tinyfish("tf-key", "q", 3) == "联网搜索请求失败，请稍后重试。"


async def test_web_search_dispatches_to_tinyfish(fake_http):
    fake_http.response = FakeResponse(
        payload={"results": [{"url": "https://a.example", "title": "T", "snippet": "S"}]}
    )
    conn = FakeConn({"provider": "TinyFish", "api_key": "tf-key", "max_results": 3})

    response = await web_search_module.web_search(conn, "q")

    assert response.action == Action.REQLLM
    assert response.result == "【联网搜索结果】\n1. 标题：T\n   摘要：S"
    assert fake_http.requests[0]["params"] == {"query": "q"}


async def test_tinyfish_402_without_json_body(fake_http):
    fake_http.response = FakeResponse(status_code=402, invalid_json=True)

    assert (
        await web_search_module._search_tinyfish("tf-key", "q", 3)
        == "联网搜索请求被拒绝（TinyFish HTTP 402），请检查TinyFish账户。"
    )
