import hashlib
import hmac
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from aiohttp import web

from core.api import intent_test
from core.api.model_test_handler import ModelTestHandler
from core.utils import llm


TOOL = {"type": "function", "function": {"name": "query_dyclaw_knowledge", "description": "查询政策"}}


@pytest.fixture
def provider(monkeypatch):
    provider = Mock()
    monkeypatch.setattr(llm, "create_instance", Mock(return_value=provider))
    monkeypatch.setattr(intent_test, "_tool_examples", lambda: [TOOL])
    return provider


def request(mode, text="西安差旅政策是什么", *, authorized=True, llm_type="openai"):
    digest = hmac.new(b"test-secret", b"model-test:v1", hashlib.sha256).hexdigest()
    return SimpleNamespace(
        headers={"Authorization": f"Bearer {digest}"} if authorized else {},
        json=AsyncMock(return_value={"modelType": "intent", "providerType": mode,
                                     "config": {}, "text": text, "llmConfig": {"type": llm_type}}),
    )


async def preview(mode, text="西安差旅政策是什么", **kwargs):
    handler = ModelTestHandler({"manager-api": {"secret": "test-secret"}})
    response = await handler.post(request(mode, text, **kwargs))
    return response.status, json.loads(response.body)


async def test_disabled_mode_does_not_use_an_llm(provider):
    status, result = await preview("nointent")
    assert status == 200
    assert result["toolCalls"] == []
    assert "未启用" in result["text"]
    llm.create_instance.assert_not_called()


async def test_external_intent_uses_classifier_prompt(provider):
    provider.response_no_stream.return_value = (
        '```json\n{"function_call":{"name":"query_dyclaw_knowledge",'
        '"arguments":{"question":"西安差旅政策"}}}\n```'
    )
    status, result = await preview("intent_llm")
    assert status == 200
    assert result["toolCalls"] == [{"name": "query_dyclaw_knowledge", "arguments": {"question": "西安差旅政策"}}]
    system_prompt, user_prompt = provider.response_no_stream.call_args.args
    assert "query_dyclaw_knowledge" in system_prompt
    assert "西安差旅政策是什么" in user_prompt


async def test_native_tool_call_joins_argument_fragments(provider):
    def chunk(name, arguments):
        return None, [SimpleNamespace(index=0, function=SimpleNamespace(name=name, arguments=arguments))]

    provider.response_with_functions.return_value = [
        chunk("query_dyclaw_knowledge", '{"question":'), chunk(None, '"差旅政策"}'),
    ]
    status, result = await preview("function_call")
    assert status == 200
    assert result["toolCalls"][0]["arguments"] == {"question": "差旅政策"}
    assert provider.response_with_functions.call_args.kwargs["functions"] == [TOOL]


async def test_native_text_routes_to_chat(provider):
    provider.response_with_functions.return_value = [("你好", None)]
    status, result = await preview("function_call", "你好")
    assert status == 200
    assert result["toolCalls"] == []
    assert "普通聊天" in result["text"]


async def test_unknown_tool_is_not_reported_as_a_match(provider):
    provider.response_no_stream.return_value = '{"function_call":{"name":"book_meeting"}}'
    status, result = await preview("intent_llm")
    assert status == 502
    assert "未返回有效的意图" in result["message"]


async def test_invalid_input_and_workflow_provider_are_rejected(provider):
    assert (await preview("function_call", "  "))[0] == 400
    assert (await preview("intent_llm", llm_type="homeassistant"))[0] == 400
    with pytest.raises(web.HTTPForbidden):
        await preview("function_call", authorized=False)
    llm.create_instance.assert_not_called()
