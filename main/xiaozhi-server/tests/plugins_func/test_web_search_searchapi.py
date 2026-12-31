"""Tests for the SearchApi source of the web_search plugin.

The HTTP layer is replaced with a fake client and every request is recorded.
Nothing here touches the network.
"""
import httpx
import pytest

from plugins_func.functions import web_search as web_search_module
from plugins_func.register import Action


class FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self.payload = payload

    def json(self):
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
    FakeAsyncClient.response = FakeResponse(payload={"organic_results": []})
    monkeypatch.setattr(httpx, "AsyncClient", FakeAsyncClient)
    return FakeAsyncClient


class FakeConn:
    def __init__(self, web_search_config):
        self.config = {"plugins": {"web_search": web_search_config}}


async def test_searchapi_sends_bearer_key_and_engine(fake_http):
    await web_search_module._search_searchapi("sa-key", "上海天气", 5)

    [request] = fake_http.requests
    assert request["url"] == "https://www.searchapi.io/api/v1/search"
    assert request["params"] == {"engine": "google", "q": "上海天气"}
    assert request["headers"]["Authorization"] == "Bearer sa-key"
    assert request["headers"]["User-Agent"] == "xiaozhi-esp32-server"


@pytest.mark.parametrize(("max_results", "printed"), [(1, 1), (5, 5), (50, 10)])
async def test_searchapi_does_not_send_num_and_cuts_locally(fake_http, max_results, printed):
    # Google phased num out: a page holds up to 10 results and max_results is applied here
    fake_http.response = FakeResponse(
        payload={"organic_results": [{"position": i, "title": f"T{i}", "snippet": f"S{i}"} for i in range(1, 11)]}
    )

    result = await web_search_module._search_searchapi("sa-key", "q", max_results)

    assert "num" not in fake_http.requests[0]["params"]
    assert result.count("标题：") == printed
    assert f"{printed}. 标题：T{printed}\n   摘要：S{printed}" in result


async def test_searchapi_formats_titles_dates_and_snippets_without_urls(fake_http):
    fake_http.response = FakeResponse(
        payload={
            "search_metadata": {"id": "search_abc", "status": "Success"},
            "organic_results": [
                {
                    "position": 1,
                    "title": "标题一",
                    "link": "https://www.google.com/goto?url=CAESeAHEIkXX",
                    "source": "来源一",
                    "snippet": "摘要一",
                    "date": "Mar 14, 2025",
                },
                {"position": 2, "title": "", "link": "https://a.example/2", "snippet": ""},
                {"position": 3, "title": "标题三", "link": "https://a.example/3", "snippet": "摘要三"},
            ],
            "pagination": {"current": 1, "next": "https://www.google.com/search?q=q&start=10"},
        }
    )

    result = await web_search_module._search_searchapi("sa-key", "q", 2)

    assert result == "【联网搜索结果】\n1. 标题：标题一\n   日期：Mar 14, 2025\n   摘要：摘要一\n2. 标题：无标题"
    assert "https://" not in result


async def test_searchapi_leaves_inline_images_out(fake_http):
    image = "data:image/png;base64,iVBORw0KGgo="
    fake_http.response = FakeResponse(
        payload={
            "knowledge_graph": {"title": "标题", "image": image},
            "organic_results": [
                {
                    "position": 1,
                    "title": "标题一",
                    "link": "https://a.example/1",
                    "snippet": "摘要一",
                    "favicon": image,
                    "thumbnail": image,
                    "images": [{"image": image}],
                }
            ],
        }
    )

    result = await web_search_module._search_searchapi("sa-key", "q", 5)

    assert "data:image" not in result
    assert result == "【联网搜索结果】\n1. 标题：标题一\n   摘要：摘要一"


async def test_searchapi_no_results_is_a_200_with_error_text(fake_http):
    # SearchApi answers 200 without organic_results when Google has nothing to show
    fake_http.response = FakeResponse(
        payload={
            "search_metadata": {"id": "search_abc", "status": "Success"},
            "error": "Google didn't return any results.",
        }
    )

    assert await web_search_module._search_searchapi("sa-key", "q", 3) == "未找到相关搜索结果。"


async def test_searchapi_no_results_can_come_without_error_text(fake_http):
    # the other shape seen live: no organic_results and no error field either
    fake_http.response = FakeResponse(
        payload={
            "search_metadata": {"id": "search_abc", "status": "Success"},
            "search_information": {"query_displayed": "q", "has_no_results_for": False},
            "ai_overview": {"page_token": "token"},
            "pagination": {"current": 1, "next": "https://www.google.com/search?q=q&start=10"},
        }
    )

    assert await web_search_module._search_searchapi("sa-key", "q", 3) == "未找到相关搜索结果。"


async def test_searchapi_empty_organic_results(fake_http):
    fake_http.response = FakeResponse(payload={"organic_results": []})

    assert await web_search_module._search_searchapi("sa-key", "q", 3) == "未找到相关搜索结果。"


@pytest.mark.parametrize(
    ("status", "message"),
    [
        (401, "联网搜索请求失败，请检查API Key是否正确。"),
        (402, "联网搜索被限流或额度已用完，请稍后重试或检查SearchApi账户余额。"),
        (429, "联网搜索被限流或额度已用完，请稍后重试或检查SearchApi账户余额。"),
        (400, "联网搜索请求失败，请稍后重试。"),
        (503, "联网搜索请求失败，请稍后重试。"),
    ],
)
async def test_searchapi_error_status(fake_http, status, message):
    fake_http.response = FakeResponse(status_code=status, payload={"error": "Invalid API key."})

    assert await web_search_module._search_searchapi("sa-key", "q", 3) == message


async def test_web_search_dispatches_to_searchapi(fake_http):
    fake_http.response = FakeResponse(
        payload={"organic_results": [{"position": 1, "title": "T", "link": "https://a.example", "snippet": "S"}]}
    )
    conn = FakeConn({"provider": "SearchApi", "api_key": "sa-key", "max_results": 3})

    response = await web_search_module.web_search(conn, "q")

    assert response.action == Action.REQLLM
    assert response.result == "【联网搜索结果】\n1. 标题：T\n   摘要：S"
    assert fake_http.requests[0]["params"] == {"engine": "google", "q": "q"}
