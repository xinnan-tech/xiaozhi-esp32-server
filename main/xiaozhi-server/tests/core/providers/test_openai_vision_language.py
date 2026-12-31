from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from core.providers.vllm import openai as vision


@pytest.mark.parametrize("config, expected", [
    ({}, "What is this?(请使用中文回复)"),
    ({"response_language": "English"}, "What is this?\nPlease respond in English."),
    ({"response_language": "  Español "}, "What is this?\nPlease respond in Español."),
    ({"response_language": " AUTO "}, "What is this?"),
    ({"response_language": ""}, "What is this?"),
    ({"response_language": None}, "What is this?"),
])
def test_openai_vision_language(monkeypatch, config, expected):
    client = Mock()
    monkeypatch.setattr(vision.openai, "OpenAI", Mock(return_value=client))
    monkeypatch.setattr(vision, "check_model_key", lambda *_: None)
    create = client.chat.completions.create
    create.return_value.choices = [SimpleNamespace(message=SimpleNamespace(content="answer"))]
    provider = vision.VLLMProvider(dict(config, model_name="test-model"))
    assert provider.response("What is this?", "sample") == "answer"
    create.assert_called_once()
    args = create.call_args.kwargs
    assert args["model"] == "test-model"
    content = args["messages"][0]["content"]
    assert content[0] == {"type": "text", "text": expected}
    assert content[1]["image_url"]["url"] == "data:image/jpeg;base64,sample"
