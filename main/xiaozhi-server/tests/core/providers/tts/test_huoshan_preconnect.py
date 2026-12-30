"""Use the actual FIRST worker and stream lifecycle with an in-memory socket."""
import asyncio
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from core.providers.tts import huoshan_double_stream as hs
from core.providers.tts.dto.dto import ContentType, SentenceType, TTSMessageDTO


class Socket:
    def __init__(self):
        self.close_code = None
        self.events = []

    async def recv(self):
        await asyncio.Future()

    async def close(self):
        self.close_code = 1000

    async def send(self, packet):
        assert self.close_code is None
        self.events.append(int.from_bytes(packet[4:8], "big"))


@pytest.fixture
def setup(monkeypatch):
    sockets = []

    async def connect(*args, **kwargs):
        socket = Socket()
        sockets.append(socket)
        return socket

    monkeypatch.setattr(hs.websockets, "connect", connect)
    monkeypatch.setattr(hs, "check_model_key", lambda *_: None)
    provider = hs.TTSProvider({"enable_ws_reuse": False, "speaker": "test"}, True)
    provider.ensure_encoder = Mock()
    provider.conn = SimpleNamespace(
        sentence_id="A", client_abort=False, stop_event=threading.Event(), sample_rate=24000
    )
    return provider, sockets


async def first(provider):
    provider.conn.loop = asyncio.get_running_loop()
    msg = TTSMessageDTO(provider.conn.sentence_id, SentenceType.FIRST, ContentType.ACTION)
    # Run exactly one iteration without stopping the WebSocket monitor.
    loop_thread = threading.current_thread()
    provider.tts_text_queue.put(msg)
    provider.conn.stop_event.is_set = lambda: (
        threading.current_thread() is not loop_thread and provider.tts_text_queue.empty()
    )
    await asyncio.to_thread(provider.tts_text_priority_thread)
    assert provider.ws is not None and provider.ws.close_code is None


@pytest.mark.parametrize("reuse", [False, True])
def test_one_connection_from_first_to_text(setup, reuse):
    provider, sockets = setup
    provider.enable_ws_reuse = reuse

    async def run():
        try:
            await first(provider)
            assert len(sockets) == 1 and not sockets[0].events
            await provider.text_to_speak("hello", None, "A")
            assert len(sockets) == 1
            assert sockets[0].events == [hs.EVENT_StartSession, hs.EVENT_TaskRequest]
            assert provider._monitor_task and not provider._monitor_task.done()
        finally:
            await provider.close()

    asyncio.run(run())


@pytest.mark.parametrize("reason", ["closed", "new_turn", "finished"])
def test_never_adopt_stale_socket(setup, reason):
    provider, sockets = setup

    async def run():
        try:
            await first(provider)
            if reason == "closed":
                await sockets[0].close()
            elif reason == "finished":
                await provider.finish_connection()
            else:
                provider.conn.sentence_id = "B"
            await provider.start_session(provider.conn.sentence_id)
            assert len(sockets) == 2
            assert sockets[0].close_code is not None
            assert sockets[1].events == [hs.EVENT_StartSession]
        finally:
            await provider.close()

    asyncio.run(run())


def test_new_first_gets_fresh_connection_when_reuse_is_off(setup):
    provider, sockets = setup

    async def run():
        try:
            await first(provider)
            await provider.text_to_speak("one", None, "A")
            provider.conn.sentence_id = "B"
            await first(provider)
            await provider.text_to_speak("two", None, "B")
            assert len(sockets) == 2
            assert sockets[0].close_code is not None
            for sock in sockets:
                assert sock.events == [hs.EVENT_StartSession, hs.EVENT_TaskRequest]
        finally:
            await provider.close()

    asyncio.run(run())


def test_abort_during_monitor_handoff_releases_prepared_socket(setup):
    provider, sockets = setup
    cancel = provider._cancel_monitor_task

    async def interrupt(keep_connection=False):
        await cancel(keep_connection)
        provider.conn.client_abort = True

    async def run():
        try:
            await first(provider)
            provider._cancel_monitor_task = interrupt
            await provider.start_session("A")
            assert not sockets[0].events
            assert sockets[0].close_code is not None
            assert provider._monitor_task is None
        finally:
            await provider.close()

    asyncio.run(run())
