"""Run the real playback worker and report routing without a device."""
import asyncio
import queue
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from core.providers.tts import base
from core.providers.tts.dto.dto import SentenceType
from core.utils.report_queue import ReportQueue


def _play(monkeypatch, packets, *, on_last=True, **options):
    conn = SimpleNamespace(
        read_config_from_api=True, need_bind=False, report_tts_enable=True,
        chat_history_conf=2, stop_event=threading.Event(), client_abort=False,
        sentence_id="A", max_output_size=0, logger=Mock(), device_id="device",
        report_queue=ReportQueue(),
    )
    vars(conn).update(options)
    worker = SimpleNamespace(conn=conn, report_on_last=on_last, tts_audio_queue=queue.Queue())
    for packet in packets:
        worker.tts_audio_queue.put(packet)
    sent = []
    reports = Mock(wraps=base.enqueue_tts_report)
    monkeypatch.setattr(base, "enqueue_tts_report", reports)

    async def send(conn, kind, audio, text, turn):
        if kind is SentenceType.MIDDLE:
            sent.append(audio)
            if audio == b"interrupt":
                # The old LAST was cleared; no worker iteration sees client_abort.
                conn.sentence_id = "B"
        if kind is SentenceType.LAST:
            conn.stop_event.set()

    monkeypatch.setattr(base, "sendAudioMessage", send)

    async def run():
        conn.loop = asyncio.get_running_loop()
        try:
            await asyncio.wait_for(
                asyncio.to_thread(base.TTSProviderBase._audio_play_priority_thread, worker), 3
            )
        finally:
            conn.stop_event.set()

    asyncio.run(run())
    return sent, reports, conn.report_queue


@pytest.mark.parametrize("on_last", [True, False])
@pytest.mark.parametrize("late_frame", [True, False])
def test_replaced_turn_does_not_mix_or_erase_report(monkeypatch, on_last, late_frame):
    packets = [
        (SentenceType.FIRST, None, "old", "A"),
        (SentenceType.MIDDLE, b"interrupt", None, "A"),
        (SentenceType.FIRST, None, "new", "B"),
        (SentenceType.MIDDLE, b"first", None, "B"),
    ]
    if late_frame:
        packets.append((SentenceType.MIDDLE, b"stale", None, "A"))
    packets.extend([
        (SentenceType.MIDDLE, b"second", None, "B"),
        (SentenceType.LAST, [], None, "B"),
    ])
    sent, _, backlog = _play(monkeypatch, packets, on_last=on_last)
    assert sent == [b"interrupt", b"first", b"second"]
    assert backlog.get_nowait()[:3] == (2, "new", [b"first", b"second"])
    assert backlog.empty()


@pytest.mark.parametrize("options", [
    {"chat_history_conf": 0}, {"chat_history_conf": 1},
    {"need_bind": True}, {"read_config_from_api": False}, {"report_tts_enable": False},
])
def test_no_audio_retention_when_not_reporting_audio(monkeypatch, options):
    packets = [(SentenceType.FIRST, None, "text")]
    frames = [bytes([i]) * 1920 for i in range(32)]
    packets.extend((SentenceType.MIDDLE, frame, None) for frame in frames)
    packets.append((SentenceType.LAST, [], None))
    sent, reports, backlog = _play(monkeypatch, packets, **options)
    assert sent == frames
    assert reports.call_args.args[2] == []
    if options.get("chat_history_conf") == 1:
        assert backlog.get_nowait()[:3] == (2, "text", None)
    assert backlog.empty()


@pytest.mark.parametrize("on_last", [True, False])
def test_same_turn_keeps_audio_across_text_segments(monkeypatch, on_last):
    _, _, backlog = _play(monkeypatch, [
        (SentenceType.FIRST, None, "part", "A"),
        (SentenceType.MIDDLE, b"first", None, "A"),
        (SentenceType.FIRST, None, "full", "A"),
        (SentenceType.MIDDLE, b"second", None, "A"),
        (SentenceType.LAST, [], None, "A"),
    ], on_last=on_last)
    if on_last:
        assert backlog.get_nowait()[:3] == (2, "full", [b"first", b"second"])
    else:
        assert backlog.get_nowait()[:3] == (2, "part", [b"first"])
        assert backlog.get_nowait()[:3] == (2, "full", [b"second"])
    assert backlog.empty()
