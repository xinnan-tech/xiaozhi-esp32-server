import ast
import asyncio
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from core.utils.utterance import invalidate_utterances, utterance_expired


async def _tick():
    # conftest replaces asyncio.sleep; yield a real event-loop turn.
    loop = asyncio.get_running_loop()
    wake = loop.create_future()
    loop.call_soon(wake.set_result, None)
    await wake


class OverlapTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        path = Path(__file__).parents[1] / "core/providers/asr/base.py"
        tree = ast.parse(path.read_text(encoding="utf8"))
        methods = [n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef)
                   and n.name in ("receive_audio", "_dispatch_utterance")]
        scope = dict(asyncio=asyncio, InterfaceType=SimpleNamespace(STREAM="stream"),
                     logger=Mock(), TAG="test")
        exec(compile(ast.Module(body=methods, type_ignores=[]), str(path), "exec"), scope)
        self.asr = type("Provider", (), {m.name: scope[m.name] for m in methods})()
        self.asr.interface_type = "batch"
        self.conn = SimpleNamespace(config={"asr_overlap_vad": True}, asr=self.asr,
                                    client_listen_mode="auto", client_voice_stop=True,
                                    asr_audio=[], stop_event=asyncio.Event())
        self.conn.reset_audio_states = self.conn.asr_audio.clear
        self.release = asyncio.Event()
        self.seen = []

        async def recognize(conn, frames):
            self.seen.append(frames[0])
            await self.release.wait()

        self.asr.handle_voice_stop = recognize

    async def test_next_frames_buffer_while_first_is_busy(self):
        c = self.conn
        await asyncio.wait_for(self.asr.receive_audio(c, b"a" * 30000, True), 1)
        c.client_voice_stop = False
        await self.asr.receive_audio(c, b"b" * 30000, True)
        self.assertEqual(c.asr_audio, [b"b" * 30000])
        c.client_voice_stop = True
        second = asyncio.create_task(self.asr.receive_audio(c, b"c", True))
        await _tick()
        self.assertFalse(second.done())
        self.assertEqual(self.seen, [b"a" * 30000])
        self.release.set()
        await asyncio.wait_for(second, 1)
        await _tick()
        self.assertEqual(self.seen, [b"a" * 30000, b"b" * 30000 + b"c"])

    async def test_closed(self):
        self.conn._asr_closing = True
        await self.asr._dispatch_utterance(self.conn, b"late")
        self.assertFalse(self.seen)
        self.assertIsNone(getattr(self.conn, "_utterance_task", None))

    async def test_default_still_waits(self):
        self.conn.config.clear()
        task = asyncio.create_task(self.asr.receive_audio(self.conn, b"a" * 30000, True))
        await _tick()
        self.assertFalse(task.done())
        self.release.set()
        await asyncio.wait_for(task, 1)
        self.assertEqual(self.conn.asr_audio, [])

    async def test_interrupt_rejects_late_result_and_waiting_audio(self):
        c = self.conn
        started = asyncio.Event()
        accepted = []

        async def recognize(conn, frames):
            self.seen.extend(frames)
            started.set()
            try:
                await self.release.wait()
            except asyncio.CancelledError:
                pass  # model an ASR backend returning a result despite cancel()
            if not utterance_expired(conn):
                accepted.extend(frames)

        self.asr.handle_voice_stop = recognize
        await self.asr._dispatch_utterance(c, [b"old"])
        await asyncio.wait_for(started.wait(), 1)
        waiting = asyncio.create_task(self.asr._dispatch_utterance(c, [b"waiting"]))
        await _tick()
        invalidate_utterances(c)
        await asyncio.wait_for(waiting, 1)
        self.assertEqual(self.seen, [b"old"])
        self.assertFalse(accepted)
        self.release.set()
        await self.asr._dispatch_utterance(c, [b"new"])
        await asyncio.wait_for(c._utterance_task, 1)
        self.assertEqual(accepted, [b"new"])

    async def test_three_utterances_in_order_and_no_self_cancel(self):
        async def recognize(conn, frames):
            invalidate_utterances(conn)  # barge-in from this same utterance
            await _tick()
            self.assertFalse(utterance_expired(conn))
            self.seen.extend(frames)

        self.asr.handle_voice_stop = recognize
        for frame in (b"a", b"b", b"c"):
            await self.asr._dispatch_utterance(self.conn, [frame])
        await asyncio.wait_for(self.conn._utterance_task, 1)
        self.assertEqual(self.seen, [b"a", b"b", b"c"])

    async def test_disconnect_while_recognizing(self):
        await self.asr._dispatch_utterance(self.conn, [b"old"])
        await _tick()
        active = self.conn._utterance_task
        self.conn._asr_closing = True
        active.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await active
        await self.asr._dispatch_utterance(self.conn, [b"new"])
        self.assertEqual(self.seen, [b"old"])
        self.assertIsNone(self.conn._utterance_task)

    async def test_late_transcript_never_reaches_reporting_or_chat(self):
        path = Path(__file__).parents[1] / "core/providers/asr/base.py"
        tree = ast.parse(path.read_text(encoding="utf8"))
        body = next(n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef)
                    and n.name == "handle_voice_stop")
        report, chat = Mock(), AsyncMock()
        scope = dict(List=list, time=__import__("time"), logger=Mock(), TAG="test",
                     remove_punctuation_and_length=lambda text: (len(text), text),
                     SpeakerIdentification=SimpleNamespace, enqueue_asr_report=report,
                     startToChat=chat, utterance_expired=utterance_expired)
        exec(compile(ast.Module(body=[body], type_ignores=[]), str(path), "exec"), scope)
        self.asr.handle_voice_stop = scope["handle_voice_stop"].__get__(self.asr)
        self.asr._build_enhanced_text = lambda text, speaker: text
        self.asr.stop_ws_connection = Mock()
        self.conn.voiceprint_provider = None
        self.conn.session_id = "test"
        started = asyncio.Event()

        async def transcript(frames, session):
            started.set()
            try:
                await self.release.wait()
            except asyncio.CancelledError:
                return "old", None
            return "fresh", None

        self.asr.speech_to_text_wrapper = transcript
        await self.asr._dispatch_utterance(self.conn, [b"old"])
        await asyncio.wait_for(started.wait(), 1)
        old = self.conn._utterance_task
        invalidate_utterances(self.conn)
        await asyncio.wait_for(old, 1)
        report.assert_not_called()
        chat.assert_not_awaited()
        self.release.set()
        await self.asr._dispatch_utterance(self.conn, [b"fresh"])
        await asyncio.wait_for(self.conn._utterance_task, 1)
        report.assert_called_once_with(self.conn, "fresh", [b"fresh"])
        chat.assert_awaited_once_with(self.conn, "fresh", speaker=None)
