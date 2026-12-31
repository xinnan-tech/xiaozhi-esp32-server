"""Exercise provider text dispatch with a recording socket and no remote service."""
import asyncio
import base64
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from core.providers.tts import alibl_stream, aliyun_stream, huoshan_double_stream, xunfei_stream


def _provider(module, words):
    config = dict(correct_words=words, api_key="test", app_id="test", api_secret="test",
                  appkey="test", speaker="test", access_token="test")
    provider = module.TTSProvider(config, True)
    provider.conn = SimpleNamespace(sentence_id="turn", client_abort=False, sample_rate=24000)
    provider.activate_session = True
    provider.ws = AsyncMock()
    return provider


def _sent_text(module, frame):
    if module is huoshan_double_stream:
        # Header, event, session ID length, session ID and payload length.
        return json.loads(frame[16 + len("turn"):])["req_params"]["text"]
    payload = json.loads(frame)["payload"]
    if module is xunfei_stream:
        return base64.b64decode(payload["text"]["text"]).decode()
    if module is alibl_stream:
        return payload["input"]["text"]
    return payload["text"]


@pytest.mark.parametrize("module", [huoshan_double_stream, aliyun_stream, alibl_stream, xunfei_stream])
@pytest.mark.parametrize("words, chunks, expected", [
    ([], ["Hello world."], ["Hello world."]),
    (["重庆|重庆市"], ["Change the mouse to red."], ["Change the mouse to red."]),
    (["重庆|重庆市"], ["今天天气很好，我们出去走走吧。"], ["今天天气很好，我们出去走走吧。"]),
    (["重庆|重庆市"], ["去重", "庆看重庆。"], ["去", "重庆市看重庆市。"]),
    (["重庆|重庆市"], ["重", "量很大"], ["重量很大"]),
    (["重庆|"], ["重庆"], []),
])
def test_one_send_per_confirmed_chunk(module, words, chunks, expected):
    provider = _provider(module, words)

    async def run():
        for chunk in chunks:
            await provider.text_to_speak(chunk, None, "turn")

    asyncio.run(run())
    assert [_sent_text(module, call.args[0]) for call in provider.ws.send.await_args_list] == expected
    assert provider._pending_prefix == ""


@pytest.mark.parametrize("module", [huoshan_double_stream, aliyun_stream, alibl_stream, xunfei_stream])
@pytest.mark.parametrize("words, pending_text, expected", [
    (["重庆市|X"], "重庆", "重庆"),
    (["重重|X"], "重", "重"),
])
def test_flush_pending_prefix_sends_raw_once(module, words, pending_text, expected):
    provider = _provider(module, words)

    async def run():
        await provider.text_to_speak(pending_text, None, "turn")
        assert provider.ws.send.await_count == 0
        await provider.flush_pending_prefix("turn")
        await provider.flush_pending_prefix("turn")

    asyncio.run(run())
    assert [_sent_text(module, call.args[0]) for call in provider.ws.send.await_args_list] == [expected]
    assert provider._pending_prefix == ""


@pytest.mark.parametrize("replace_turn", [False, True])
def test_huoshan_start_session_keeps_sliding_window(replace_turn):
    """开会话不清纠音滑窗,前缀跨会话首片保留。"""
    provider = _provider(huoshan_double_stream, ["重庆|重庆市"])
    provider.activate_session = False

    async def start(turn):
        provider.activate_session = True
        provider.current_sentence_id = turn
        if replace_turn:
            provider.conn.sentence_id = "next"

    provider.start_session = start
    asyncio.run(provider.text_to_speak("去重", None, "turn"))

    assert provider._pending_prefix == "重"
    if replace_turn:
        provider.ws.send.assert_not_awaited()
    else:
        provider.ws.send.assert_awaited_once()
