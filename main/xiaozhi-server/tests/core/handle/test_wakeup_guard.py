import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from core.handle import receiveAudioHandle as audio
from core.handle.textHandler import listenMessageHandler as listen
from core.utils import wakeup_guard


@pytest.fixture
def device(monkeypatch):
    monkeypatch.setattr(listen, "startToChat", AsyncMock())
    monkeypatch.setattr(listen, "enqueue_asr_report", Mock())
    return SimpleNamespace(
        config={"wakeup_words": ["hello"]}, reset_audio_states=Mock(),
        discard_queued_audio=Mock(), vad=Mock(), asr=AsyncMock(),
        client_aec=False, last_activity_time=0,
    )


async def wake(conn):
    await listen.ListenTextMessageHandler().handle(conn, {"state": "detect", "text": "hello"})


def test_first_frame_after_quiet_wakeup_is_not_discarded(device, monkeypatch):
    async def run():
        now = [10.0]
        monkeypatch.setattr(wakeup_guard, "time", SimpleNamespace(monotonic=lambda: now[0]))
        await wake(device)
        now[0] += 3
        await audio.handleAudioMessage(device, b"first")
        device.asr.receive_audio.assert_awaited_once_with(device, b"first", True)

    device.vad.is_vad.return_value = True
    asyncio.run(run())


def test_repeat_extends_guard_without_polluting_vad(device, monkeypatch):
    now = [10.0]
    monkeypatch.setattr(wakeup_guard, "time", SimpleNamespace(monotonic=lambda: now[0]))

    async def run():
        await wake(device)
        now[0] = 11.0
        await audio.handleAudioMessage(device, b"echo")
        await wake(device)
        now[0] = 12.5
        await audio.handleAudioMessage(device, b"still guarded")
        device.vad.is_vad.assert_not_called()
        device.asr.receive_audio.assert_not_awaited()
        now[0] = 13.0
        await audio.handleAudioMessage(device, b"speech")
        device.vad.is_vad.assert_called_once_with(device, b"speech")
        device.asr.receive_audio.assert_awaited_once()

    asyncio.run(run())


def test_no_wakeup_passes_first_frame(device):
    asyncio.run(audio.handleAudioMessage(device, b"normal"))
    device.asr.receive_audio.assert_awaited_once()
