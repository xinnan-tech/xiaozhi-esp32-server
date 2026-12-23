"""FastGPT provider 流式链路上的思考块过滤接线测试。"""

from core.providers.llm.fastgpt import fastgpt
from core.providers.llm.fastgpt.fastgpt import LLMProvider


class _FakeSSE:
    def __init__(self, lines):
        self._lines = lines

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def iter_lines(self):
        return iter(self._lines)


def test_response_filters_think_content_and_tolerates_bad_data(monkeypatch):
    lines = [
        b'data: {"choices": [{"delta": {"content": "<think>"}}]}',
        b"data: null",
        'data: {"choices": [{"delta": {"content": "推理</think>"}}]}'.encode("utf-8"),
        'data: {"choices": [{"delta": {"content": "你好"}}]}'.encode("utf-8"),
        b"data: [DONE]",
    ]
    monkeypatch.setattr(fastgpt.requests, "post", lambda url, **kwargs: _FakeSSE(lines))

    provider = LLMProvider({"api_key": "sk-test", "base_url": "http://localhost:8080"})
    out = list(provider.response("s1", [{"role": "user", "content": "hi"}]))

    assert out == ["你好"]
