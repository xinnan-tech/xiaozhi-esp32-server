import asyncio
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from core.handle import helloHandle as hello
from core.handle import sendAudioHandle as audio


@pytest.fixture
def conn(monkeypatch):
    monkeypatch.setattr(hello.wakeup_words_config, "get_wakeup_response", lambda _: {
        "file_path": "cached.wav", "time": time.time(), "text": "hello",
    })
    return SimpleNamespace(
        config={"enable_wakeup_words_response_cache": True, "wakeup_words": ["hello"]},
        sentence_id="old", client_abort=False, session_id="session", logger=Mock(),
        tts=SimpleNamespace(voice="test", tts_audio_first_sentence=False),
        calling=False, close_after_chat=False, dialogue=Mock(), websocket=AsyncMock(),
        clearSpeakStatus=Mock(),
    )


@pytest.mark.parametrize("switch", [False, True])
def test_background_last_belongs_to_wakeup(conn, monkeypatch, switch):
    monkeypatch.setattr(hello, "audio_to_conn_data", AsyncMock(return_value=[b"hello"]))
    monkeypatch.setattr(audio, "sendAudio", AsyncMock())
    monkeypatch.setattr(audio, "send_tts_message", AsyncMock())

    async def run():
        assert await hello.checkWakeupWords(conn, "hello")
        wake_id = conn.sentence_id
        if switch:
            conn.sentence_id = "next"
        # Run the scheduled LAST only after the possible turn change.
        tick = asyncio.get_running_loop().create_future()
        asyncio.get_running_loop().call_soon(tick.set_result, None)
        await tick
        stops = [call.args[3] for call in audio.send_tts_message.await_args_list
                 if call.args[1] == "stop"]
        assert stops == ([] if switch else [wake_id])

    asyncio.run(run())


@pytest.mark.parametrize("abort", [True, False])
def test_late_wakeup_decode_does_not_take_over(conn, monkeypatch, abort):
    async def decode(*args):
        if abort:
            conn.client_abort = True
        else:
            conn.sentence_id = "next"
        return [b"late"]

    monkeypatch.setattr(hello, "audio_to_conn_data", decode)
    monkeypatch.setattr(hello, "sendAudioMessage", AsyncMock())
    assert asyncio.run(hello.checkWakeupWords(conn, "hello"))
    hello.sendAudioMessage.assert_not_awaited()
    conn.dialogue.put.assert_not_called()
    assert conn.client_abort if abort else conn.sentence_id == "next"


@pytest.mark.parametrize("abort", [True, False])
def test_late_stop_sound_is_discarded(conn, monkeypatch, abort):
    async def decode(*args):
        if abort:
            conn.client_abort = True
        else:
            conn.sentence_id = "next"
        return [b"late"]

    conn.config["enable_stop_tts_notify"] = True
    monkeypatch.setattr(audio, "audio_to_conn_data", decode)
    monkeypatch.setattr(audio, "sendAudio", AsyncMock())
    asyncio.run(audio.send_tts_message(conn, "stop", sentence_id="old"))
    audio.sendAudio.assert_not_awaited()
    conn.websocket.send.assert_not_awaited()
    conn.clearSpeakStatus.assert_not_called()
