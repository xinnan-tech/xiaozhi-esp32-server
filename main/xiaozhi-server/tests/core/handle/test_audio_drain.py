"""Exercise the real audio controller and stop path without a device."""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from core.handle import sendAudioHandle
from core.handle.sendAudioHandle import send_tts_message
from core.utils.audioRateController import AudioRateController


def _connection():
    return SimpleNamespace(
        audio_rate_controller=AudioRateController(),
        sentence_id="A", session_id="session", client_abort=False,
        config={}, logger=Mock(), websocket=SimpleNamespace(send=AsyncMock()),
        clearSpeakStatus=Mock(),
    )


@pytest.mark.parametrize("kind", ["audio", "message", "cancel"])
def test_failed_sender_does_not_strand_stop(kind):
    async def scenario():
        conn = _connection()
        controller = conn.audio_rate_controller
        entered = asyncio.Event()
        release = asyncio.Event()

        async def fail(*_args):
            entered.set()
            await release.wait()
            raise OSError("connection lost")

        if kind == "message":
            controller.add_message(fail)
        else:
            controller.add_audio(b"audio")
        sender = controller.start_sending(fail)
        await asyncio.wait_for(entered.wait(), 1)
        stop = asyncio.create_task(send_tts_message(conn, "stop", sentence_id="A"))
        if kind == "cancel":
            sender.cancel()
        else:
            release.set()
        await asyncio.wait_for(stop, 1)
        assert sender.done()
        conn.clearSpeakStatus.assert_called_once()
        conn.websocket.send.assert_awaited_once()
        assert json.loads(conn.websocket.send.call_args.args[0])["state"] == "stop"

    asyncio.run(scenario())


@pytest.mark.parametrize("delay", [0, 40])
def test_success_waits_for_inflight_frame_and_tail(monkeypatch, delay):
    async def scenario():
        conn = _connection()
        conn.config["tts_audio_send_delay"] = delay
        controller = conn.audio_rate_controller = AudioRateController(send_delay=delay)
        tail = AsyncMock()
        monkeypatch.setattr(sendAudioHandle, "asyncio", SimpleNamespace(sleep=tail))
        entered = asyncio.Event()
        release = asyncio.Event()

        async def send(_packet):
            entered.set()
            await release.wait()

        controller.add_audio(b"audio")
        controller.start_sending(send)
        await asyncio.wait_for(entered.wait(), 1)
        stop = asyncio.create_task(send_tts_message(conn, "stop", sentence_id="A"))
        # The deque is empty already but the last send has not returned.
        assert not controller.queue
        barrier = asyncio.Event()
        asyncio.get_running_loop().call_soon(barrier.set)
        await barrier.wait()
        assert not stop.done()
        tail.assert_not_awaited()
        conn.websocket.send.assert_not_awaited()
        release.set()
        await asyncio.wait_for(stop, 1)
        frames = 2 if delay else sendAudioHandle.PRE_BUFFER_COUNT + 2
        tail.assert_awaited_once_with(frames * controller.interval_ms / 1000)
        conn.websocket.send.assert_awaited_once()

    asyncio.run(scenario())


def test_cancelled_waiter_does_not_cancel_sender():
    async def scenario():
        controller = AudioRateController()
        release = asyncio.Event()

        async def send(_packet):
            await release.wait()

        controller.add_audio(b"audio")
        sender = controller.start_sending(send)
        waiter = asyncio.create_task(controller.wait_until_drained())
        asyncio.get_running_loop().call_soon(waiter.cancel)
        with pytest.raises(asyncio.CancelledError):
            await waiter
        assert not sender.done()
        release.set()
        assert await asyncio.wait_for(controller.wait_until_drained(), 1)
        controller.stop_sending()

    asyncio.run(scenario())


def test_replaced_sender_does_not_finish_or_stop_new_turn():
    async def scenario():
        conn = _connection()
        controller = conn.audio_rate_controller
        release = asyncio.Event()

        async def send(_packet):
            await release.wait()

        controller.add_audio(b"old")
        controller.start_sending(send)
        stop = asyncio.create_task(send_tts_message(conn, "stop", sentence_id="A"))

        def replace():
            conn.sentence_id = "B"
            controller.reset()
            controller.add_audio(b"new")
            controller.start_sending(send)

        asyncio.get_running_loop().call_soon(replace)
        await asyncio.wait_for(stop, 1)
        assert not controller.pending_send_task.done()
        assert not controller.queue_empty_event.is_set()
        conn.clearSpeakStatus.assert_not_called()
        conn.websocket.send.assert_not_awaited()
        release.set()
        assert await asyncio.wait_for(controller.wait_until_drained(), 1)
        controller.stop_sending()

    asyncio.run(scenario())
