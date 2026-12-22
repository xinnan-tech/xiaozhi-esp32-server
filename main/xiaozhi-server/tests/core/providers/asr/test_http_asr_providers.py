import asyncio
import time
from types import SimpleNamespace

import httpx
import pytest

from core.providers.asr import aliyun as aliyun_asr
from core.providers.asr import aliyun_stream as aliyun_stream_asr
from core.providers.asr import http_client
from core.providers.asr import openai as openai_asr
from core.providers.asr import tencent as tencent_asr


class _MockAsyncClient(httpx.AsyncClient):
    async def send(self, request, **kwargs):
        # 绕过 conftest 对 httpx.AsyncClient.send 的全局网络 mock
        return await self._transport.handle_async_request(request)


def _mock_client(handler, timeout=None):
    return _MockAsyncClient(
        transport=httpx.MockTransport(handler),
        timeout=timeout or httpx.Timeout(5.0),
    )


def _openai_provider(tmp_path):
    return openai_asr.ASRProvider(
        dict(
            output_dir=str(tmp_path),
            model_name="test-model",
            base_url="http://example.test/v1/audio/transcriptions",
        ),
        True,
    )


def _aliyun_provider(module, tmp_path, **overrides):
    config = dict(
        access_key_id="id",
        access_key_secret="key",
        appkey="app",
        output_dir=str(tmp_path),
    )
    config.update(overrides)
    return module.ASRProvider(config, True)


def _token_response(token_id, expires_in=3600):
    return httpx.Response(
        200,
        json={
            "Token": {
                "Id": token_id,
                "ExpireTime": str(int(time.time()) + expires_in),
            }
        },
    )


async def test_openai_asr_request_non_blocking(tmp_path):
    wav = tmp_path / "test.wav"
    wav.write_bytes(b"audio")
    provider = _openai_provider(tmp_path)
    ticker_runs = 0
    started = asyncio.Event()
    tickers_done = [asyncio.Event() for _ in range(3)]
    seen = {}

    async def ticker(done):
        nonlocal ticker_runs
        await started.wait()
        ticker_runs += 1
        done.set()

    async def handler(request):
        seen["content_type"] = request.headers.get("content-type", "")
        seen["body"] = request.content
        started.set()
        await asyncio.gather(*(event.wait() for event in tickers_done))
        return httpx.Response(200, json={"text": "ok"})

    provider._http_client = _mock_client(handler)
    tasks = [asyncio.create_task(ticker(event)) for event in tickers_done]
    try:
        result = await asyncio.wait_for(
            provider.speech_to_text([], "test", SimpleNamespace(file_path=wav)),
            timeout=1,
        )
    finally:
        await provider.close()
        await asyncio.gather(*tasks)

    assert result == ("ok", wav)
    assert ticker_runs == 3
    assert "multipart/form-data" in seen["content_type"]
    assert b'filename="test.wav"' in seen["body"]
    assert b"audio" in seen["body"]
    assert b"test-model" in seen["body"]


async def test_openai_asr_timeout_does_not_retry(tmp_path):
    wav = tmp_path / "test.wav"
    wav.write_bytes(b"audio")
    provider = _openai_provider(tmp_path)
    calls = 0

    async def handler(request):
        nonlocal calls
        calls += 1
        raise httpx.ReadTimeout("timeout")

    client = provider._http_client = _mock_client(handler)
    try:
        result = await provider.speech_to_text(
            [], "test", SimpleNamespace(file_path=wav)
        )
    finally:
        await provider.close()

    assert result == ("", None)
    assert calls == 1
    assert provider._http_client is None
    assert client.is_closed


async def test_openai_asr_client_timeout_and_close(tmp_path):
    provider = _openai_provider(tmp_path)
    try:
        client = await provider._get_http_client()
        assert client.timeout.connect == 5.0
        assert client.timeout.read == 20.0
        assert client.follow_redirects is True
        assert client is await provider._get_http_client()
    finally:
        await provider.close()

    assert client.is_closed
    assert provider._http_client is None


async def test_http_client_not_recreated_after_close(tmp_path):
    provider = _openai_provider(tmp_path)
    await provider.close()
    with pytest.raises(RuntimeError, match="已关闭"):
        await provider._get_http_client()
    assert provider._http_client is None


async def test_close_during_client_creation_leaves_no_client(tmp_path, monkeypatch):
    provider = _openai_provider(tmp_path)
    started = asyncio.Event()
    release = asyncio.Event()

    async def fake_to_thread(fn, *args):
        started.set()
        await release.wait()
        return fn(*args)

    monkeypatch.setattr(http_client.asyncio, "to_thread", fake_to_thread)
    task = asyncio.create_task(provider._get_http_client())
    await started.wait()
    await provider.close()
    release.set()
    with pytest.raises(RuntimeError, match="已关闭"):
        await task
    assert provider._http_client is None


async def test_aliyun_clients_disable_redirects(tmp_path):
    for module in (aliyun_asr, aliyun_stream_asr):
        provider = _aliyun_provider(module, tmp_path)
        try:
            client = await provider._get_http_client()
            assert client.follow_redirects is False
        finally:
            await provider.close()


async def test_openai_asr_injected_client_closed(tmp_path):
    provider = _openai_provider(tmp_path)
    injected = _MockAsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(200))
    )
    provider._http_client = injected
    await provider.close()

    assert provider._http_client is None
    assert injected.is_closed


async def test_tencent_asr_uses_httpx(tmp_path):
    provider = tencent_asr.ASRProvider(
        dict(secret_id="id", secret_key="key", output_dir=str(tmp_path)), True
    )
    seen = {}

    async def handler(request):
        seen["url"] = str(request.url)
        seen["content_type"] = request.headers.get("content-type", "")
        seen["body"] = request.content
        return httpx.Response(200, json={"Response": {"Result": "ok"}})

    client = provider._http_client = _mock_client(handler)
    try:
        result = await provider.speech_to_text(
            [b"x"], "sid", SimpleNamespace(pcm_bytes=b"audio", file_path="x.wav")
        )
    finally:
        await provider.close()

    assert result == ("ok", "x.wav")
    assert seen["url"].startswith("https://asr.tencentcloudapi.com")
    assert "application/json" in seen["content_type"]
    assert b"YXVkaW8=" in seen["body"]
    assert provider._http_client is None
    assert client.is_closed


async def test_aliyun_asr_lazily_refreshes_token_with_httpx(tmp_path):
    provider = _aliyun_provider(aliyun_asr, tmp_path, token="placeholder-token")
    assert provider.token is None
    calls = []
    tokens = iter(["tok1", "tok2"])

    async def handler(request):
        calls.append((request.method, str(request.url), request.headers, request.extensions))
        if "nls-meta" in str(request.url):
            return _token_response(next(tokens))
        return httpx.Response(200, json={"status": 20000000, "result": "ok"})

    client = provider._http_client = _mock_client(handler)
    artifacts = SimpleNamespace(pcm_bytes=b"audio", file_path="x.wav")
    try:
        first = await provider.speech_to_text([b"x"], "sid", artifacts)
        second = await provider.speech_to_text([b"x"], "sid", artifacts)
        provider.expire_time = time.time() - 1
        third = await provider.speech_to_text([b"x"], "sid", artifacts)
    finally:
        await provider.close()

    assert (first, second, third) == (
        ("ok", "x.wav"),
        ("ok", "x.wav"),
        ("ok", "x.wav"),
    )
    token_calls = [c for c in calls if "nls-meta" in c[1]]
    asr_calls = [c for c in calls if "nls-meta" not in c[1]]
    assert len(token_calls) == 2
    assert len(asr_calls) == 3
    assert all(
        c[3]["timeout"]
        == {"connect": 3.0, "read": 3.0, "write": 3.0, "pool": 3.0}
        for c in token_calls
    )
    assert asr_calls[0][0] == "POST"
    assert [c[2].get("X-NLS-Token") for c in asr_calls] == ["tok1", "tok1", "tok2"]
    assert "appkey=app" in asr_calls[0][1]
    assert provider._http_client is None
    assert client.is_closed


async def test_aliyun_stream_refreshes_token_with_httpx(tmp_path, monkeypatch):
    provider = _aliyun_provider(
        aliyun_stream_asr, tmp_path, token="placeholder-token"
    )
    assert provider.token is None
    calls = []
    tokens = iter(["tok1", "tok2"])

    async def handler(request):
        calls.append((str(request.url), request.extensions))
        return _token_response(next(tokens))

    captured = []

    async def fake_connect(url, **kwargs):
        captured.append(kwargs["additional_headers"]["X-NLS-Token"])
        raise RuntimeError("stop")

    client = provider._http_client = _mock_client(handler)
    monkeypatch.setattr(aliyun_stream_asr.websockets, "connect", fake_connect)
    try:
        with pytest.raises(RuntimeError, match="stop"):
            await provider._start_recognition(None)
        provider.expire_time = time.time() - 1
        with pytest.raises(RuntimeError, match="stop"):
            await provider._start_recognition(None)
    finally:
        await provider.close()

    assert provider.token == "tok2"
    assert captured == ["tok1", "tok2"]
    assert len(calls) == 2
    assert all("nls-meta" in url for url, _ in calls)
    assert all(
        extensions["timeout"]
        == {"connect": 3.0, "read": 3.0, "write": 3.0, "pool": 3.0}
        for _, extensions in calls
    )
    assert provider._http_client is None
    assert client.is_closed


def test_ssl_context_merges_system_trust_store(monkeypatch):
    calls = []

    class FakeContext:
        def load_default_certs(self):
            calls.append("load_default_certs")

    http_client._get_ssl_context.cache_clear()
    monkeypatch.setattr(http_client.httpx, "create_ssl_context", lambda: FakeContext())

    ctx = http_client._get_ssl_context()
    assert isinstance(ctx, FakeContext)
    assert calls == ["load_default_certs"]
    assert http_client._get_ssl_context() is ctx
    http_client._get_ssl_context.cache_clear()


@pytest.mark.parametrize(
    "module", [aliyun_asr, aliyun_stream_asr], ids=["aliyun", "aliyun_stream"]
)
async def test_aliyun_prepare_prefetches_token_once(module, tmp_path):
    provider = _aliyun_provider(module, tmp_path)
    calls = 0

    async def handler(request):
        nonlocal calls
        calls += 1
        return _token_response("tok")

    provider._http_client = _mock_client(handler)
    try:
        await provider.prepare()
        await provider.prepare()
    finally:
        await provider.close()

    assert provider.token == "tok"
    assert provider.expire_time is not None
    assert calls == 1


@pytest.mark.parametrize(
    "module", [aliyun_asr, aliyun_stream_asr], ids=["aliyun", "aliyun_stream"]
)
async def test_aliyun_prepare_raises_on_invalid_credentials(module, tmp_path):
    provider = _aliyun_provider(module, tmp_path)

    async def handler(request):
        return httpx.Response(403, text="InvalidAccessKeyId.NotFound")

    provider._http_client = _mock_client(handler)
    try:
        with pytest.raises(ValueError, match="HTTP 403"):
            await provider.prepare()
    finally:
        await provider.close()

    assert provider.token is None
    assert provider.expire_time is None


@pytest.mark.parametrize(
    "module", [aliyun_asr, aliyun_stream_asr], ids=["aliyun", "aliyun_stream"]
)
async def test_aliyun_token_http_error_keeps_state(module, tmp_path):
    provider = _aliyun_provider(module, tmp_path)

    async def handler(request):
        return httpx.Response(403, text="InvalidAccessKeyId.NotFound: bad key")

    provider._http_client = _mock_client(handler)
    try:
        with pytest.raises(ValueError, match=r"HTTP 403.*InvalidAccessKeyId"):
            await provider._refresh_token()
    finally:
        await provider.close()

    assert provider.token is None
    assert provider.expire_time is None


@pytest.mark.parametrize(
    "module", [aliyun_asr, aliyun_stream_asr], ids=["aliyun", "aliyun_stream"]
)
async def test_aliyun_token_refresh_failure_is_atomic_and_retries(module, tmp_path):
    provider = _aliyun_provider(module, tmp_path)
    responses = iter(
        [
            httpx.Response(
                200, json={"Token": {"Id": "tok1", "ExpireTime": "bad-time"}}
            ),
            _token_response("tok2"),
        ]
    )

    async def handler(request):
        return next(responses)

    provider._http_client = _mock_client(handler)
    try:
        with pytest.raises(ValueError):
            await provider._refresh_token()
        assert provider.token is None
        assert provider.expire_time is None

        await provider._refresh_token()
    finally:
        await provider.close()

    assert provider.token == "tok2"
    assert provider.expire_time is not None
