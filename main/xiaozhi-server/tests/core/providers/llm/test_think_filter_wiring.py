"""OpenAI 兼容 provider（openai/xinference/ollama）流式链路上的思考块过滤接线测试。"""

from types import SimpleNamespace

import pytest

from tests.core.providers.llm.stream_test_helper import FakeStream, fake_client, make_chunk
from core.providers.llm.openai.openai import LLMProvider as OpenAIProvider
from core.providers.llm.xinference.xinference import LLMProvider as XinferenceProvider
from core.providers.llm.ollama.ollama import LLMProvider as OllamaProvider

_PROVIDERS = [
    ("openai", OpenAIProvider, {
        "model_name": "test-model",
        "api_key": "sk-test",
        "base_url": "http://localhost:9999/v1",
    }),
    ("xinference", XinferenceProvider, {
        "model_name": "test-model",
        "base_url": "http://localhost:9997",
    }),
    ("ollama", OllamaProvider, {
        "model_name": "test-model",
        "base_url": "http://localhost:11434",
    }),
]


@pytest.fixture(params=_PROVIDERS, ids=[name for name, _, _ in _PROVIDERS])
def provider_factory(request):
    _, cls, config = request.param

    def _make(chunks):
        provider = cls(config)
        stream = FakeStream(chunks)
        provider.client = fake_client(stream)
        return provider, stream

    return _make


def test_response_filters_think_content_and_keeps_streaming(provider_factory):
    provider, stream = provider_factory(
        [
            make_chunk("<think>推理</think>你好"),
            make_chunk("<think>推理</th"),
            make_chunk("ink>世界"),
        ]
    )
    assert list(provider.response("s1", [{"role": "user", "content": "hi"}])) == [
        "你好",
        "世界",
    ]
    assert stream.closed


def test_response_with_functions_filters_think_content_and_keeps_tool_calls(provider_factory):
    tool_calls = [SimpleNamespace(index=0, id="call_1")]
    provider, stream = provider_factory(
        [
            make_chunk("<think>推理</think>", tool_calls=tool_calls),
            make_chunk("你好"),
            make_chunk("<think>abc</think>"),
            make_chunk("好的<"),
        ]
    )

    results = list(
        provider.response_with_functions(
            "s1", [{"role": "user", "content": "hi"}], functions=[]
        )
    )

    assert "".join(content for content, _ in results if content) == "你好好的<"
    assert all("think" not in content for content, _ in results if content)
    assert results[0][1] is tool_calls
    assert stream.closed
