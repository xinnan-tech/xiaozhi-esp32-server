import asyncio
import base64
import io
import json
import threading
import wave
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest

from core.providers.tts import mimo
from core.providers.tts.dto.dto import SentenceType


def make_provider(**settings):
    provider = mimo.TTSProvider({"api_key": "fixture-key", **settings}, True)
    provider.conn = SimpleNamespace(
        sample_rate=24000,
        audio_format="pcm",
        sentence_id="reply",
        client_abort=False,
        stop_event=threading.Event(),
    )
    return provider


def mock_client(monkeypatch, lines=None, response=None):
    client = MagicMock()
    client.__aenter__.return_value = client
    if lines:
        client.stream.return_value.__aenter__.return_value = SimpleNamespace(
            aiter_lines=lines, raise_for_status=lambda: None
        )
    if response:
        client.post = AsyncMock(return_value=response)
    monkeypatch.setattr(mimo.httpx, "AsyncClient", Mock(return_value=client))
    return client


def pcm_event(pcm):
    data = base64.b64encode(pcm).decode()
    return "data: " + json.dumps({"choices": [{"delta": {"audio": {"data": data}}}]})


@pytest.mark.parametrize("audio_format", ["pcm", "opus"])
def test_emits_audio_before_the_stream_ends(monkeypatch, audio_format):
    provider = make_provider(voice="Chloe", volume=75)
    provider.conn.audio_format = audio_format
    frames = []
    pcm = b"\xe8\x03" * 1440

    async def lines():
        yield pcm_event(pcm[:401])
        assert not frames
        yield pcm_event(pcm[401:])
        assert len(frames) == 1
        yield "data: [DONE]"

    client = mock_client(monkeypatch, lines=lines)
    provider.to_tts_stream("Hello", frames.append)
    assert len(frames) == 1
    if audio_format == "pcm":
        assert frames[0] == b"\xdc\x05" * 1440
    assert provider.tts_audio_queue.get_nowait() == (SentenceType.FIRST, None, "Hello", "reply")
    assert client.stream.call_args.kwargs["json"]["audio"] == {"format": "pcm16", "voice": "Chloe"}


def test_voice_description_can_style_or_design_a_voice():
    designed = make_provider(voice="Chloe", private_voice="", voice_description="Warm tone")
    styled = make_provider(voice="Chloe", voice_description="Warm tone")

    assert designed._payload("Speak this", stream=True) == {
        "model": mimo.VOICE_DESIGN_MODEL,
        "messages": [
            {"role": "user", "content": "Warm tone"},
            {"role": "assistant", "content": "Speak this"},
        ],
        "audio": {"format": "pcm16"},
        "stream": True,
    }
    assert styled._payload("Speak this", stream=True)["audio"]["voice"] == "Chloe"
    assert styled.wakeup_voice != designed.wakeup_voice


def test_cancelled_stream_sends_no_frames(monkeypatch):
    provider = make_provider()
    frames = []

    async def lines():
        provider.conn.client_abort = True
        yield pcm_event(b"\xe8\x03" * 1440)
        await asyncio.Event().wait()

    mock_client(monkeypatch, lines=lines)
    provider.to_tts_stream("Hello", frames.append)
    assert not frames
    assert provider.tts_audio_queue.empty()


def test_empty_stream_still_sends_subtitle(monkeypatch):
    provider = make_provider()

    async def lines():
        yield "data: [DONE]"

    mock_client(monkeypatch, lines=lines)
    provider.to_tts_stream("Still visible", lambda _: pytest.fail("unexpected audio"))
    assert provider.tts_audio_queue.get_nowait() == (SentenceType.FIRST, None, "Still visible", "reply")


def test_downloaded_wav_respects_agent_volume_override(monkeypatch, tmp_path):
    provider = make_provider(volume=80, ttsVolume=-50)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
        wav.writeframes(b"\xe8\x03" * 16)
    reply = Mock()
    reply.json.return_value = {
        "choices": [{"message": {"audio": {"data": base64.b64encode(buffer.getvalue()).decode()}}}],
    }
    client = mock_client(monkeypatch, response=reply)

    path = tmp_path / "speech.wav"
    asyncio.run(provider.text_to_speak("Hello", path))

    with wave.open(str(path), "rb") as wav:
        assert wav.getframerate() == 24000
        assert wav.readframes(16) == b"\xf4\x01" * 16
    assert client.post.call_args.kwargs["json"]["audio"]["format"] == "wav"
