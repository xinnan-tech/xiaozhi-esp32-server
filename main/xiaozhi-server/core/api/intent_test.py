import asyncio
import json
import re
import uuid

from aiohttp import web

from core.api.model_test_handler import MAX_TEXT_LENGTH


def _tool_examples():
    from plugins_func.functions.get_weather import GET_WEATHER_FUNCTION_DESC
    from plugins_func.functions.query_dyclaw_knowledge import TOOL_DESCRIPTION

    return [TOOL_DESCRIPTION, GET_WEATHER_FUNCTION_DESC]


def _parse_arguments(value):
    arguments = json.loads(value or "{}") if isinstance(value, str) else value
    if not isinstance(arguments, dict):
        raise ValueError("Expected an argument object")
    return arguments


def _predict(provider, mode, text, tools):
    if mode == "intent_llm":
        from core.providers.intent.intent_llm.intent_llm import IntentProvider

        prompt = IntentProvider.get_intent_system_prompt(tools)
        raw = provider.response_no_stream(prompt, f"current dialogue:\nUser: {text}\n")
        match = re.search(r"\{.*\}", raw, re.DOTALL)
        call = json.loads(match.group() if match else raw)["function_call"]
        return [{"name": call["name"], "arguments": _parse_arguments(call.get("arguments", {}))}]

    chunks = {}
    content_received = False
    messages = [
        {"role": "system", "content": "你是语音助手。根据用户输入判断是否需要调用已提供的工具；不需要时正常回复。"},
        {"role": "user", "content": text},
    ]
    for content, calls in provider.response_with_functions(uuid.uuid4().hex, messages, functions=tools):
        content_received |= bool(content and content.strip())
        for call in calls or []:
            index = getattr(call, "index", None)
            if index is None:
                index = len(chunks) if call.function.name else max(len(chunks) - 1, 0)
            current = chunks.setdefault(index, {"name": "", "arguments": ""})
            if call.function.name:
                current["name"] = call.function.name
            current["arguments"] += call.function.arguments or ""
    if not chunks and not content_received:
        raise ValueError("Empty model response")
    return [{"name": call["name"], "arguments": _parse_arguments(call["arguments"])} for call in chunks.values()]


async def test_intent(mode, payload):
    if mode not in {"nointent", "intent_llm", "function_call"}:
        raise web.HTTPBadRequest(text="不支持的意图识别模式")
    text = payload.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT_LENGTH:
        raise web.HTTPBadRequest(text="请输入不超过2000字的测试语句")
    if mode == "nointent":
        return {"text": "未启用意图识别：走普通聊天", "toolCalls": []}

    llm_config = payload.get("llmConfig")
    llm_type = llm_config.get("type") if isinstance(llm_config, dict) else None
    if not isinstance(llm_type, str) or llm_type not in {"openai", "ollama", "gemini", "xinference"}:
        raise web.HTTPBadRequest(text="请选择直连大语言模型；测试不会调用可能执行动作的工作流供应器")
    from core.utils.llm import create_instance

    tools = _tool_examples()

    def predict():
        return _predict(create_instance(llm_type, llm_config), mode, text.strip(), tools)

    try:
        calls = await asyncio.wait_for(asyncio.to_thread(predict), timeout=60)
        allowed = {tool["function"]["name"] for tool in tools}
        if mode == "intent_llm":
            allowed.update({"continue_chat", "result_for_context"})
        if any(call["name"] not in allowed for call in calls):
            raise ValueError("Unexpected tool")
    except (ValueError, KeyError, TypeError, AttributeError):
        raise web.HTTPBadGateway(text="模型未返回有效的意图结果，请检查所选模型及其工具调用能力") from None

    if not calls or calls[0]["name"] == "continue_chat":
        return {"text": "未匹配工具：走普通聊天", "toolCalls": []}
    if calls[0]["name"] == "result_for_context":
        return {"text": "识别为基础信息查询", "toolCalls": []}
    return {"text": "识别到工具意图（未执行）", "toolCalls": calls}
