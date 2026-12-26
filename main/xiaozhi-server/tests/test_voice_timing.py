import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from core.utils.voice_timing import VoiceTiming, mark_sentence


class TimingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.logger = Mock()
        self.trace = VoiceTiming(self.logger)

    async def test_preserves_result_without_logging_text(self):
        result = await self.trace.measure(AsyncMock(return_value="private")(), "asr_done")
        self.assertEqual(result, "private")
        self.assertNotIn("private", str(self.logger.info.call_args_list))
        self.assertIn(self.trace.turn, self.logger.info.call_args.args[0])

    async def test_error_is_not_swallowed(self):
        async def fail():
            raise ValueError("private")

        with self.assertRaises(ValueError):
            await self.trace.measure(fail(), "voiceprint_done")
        self.assertIn("voiceprint_done_error", self.logger.info.call_args.args[0])
        self.assertNotIn("private", str(self.logger.info.call_args_list))

    def test_repeated_and_late_frames(self):
        conn = SimpleNamespace(sentence_id="new", _voice_timing=("new", self.trace))
        mark_sentence(conn, "old", "first_audio_sent")
        self.assertEqual(self.logger.info.call_count, 1)
        mark_sentence(conn, "new", "first_audio_sent")
        self.assertEqual(self.logger.info.call_count, 1)
        mark_sentence(conn, "new", "audio_ready")
        for _ in range(3):
            mark_sentence(conn, "new", "first_audio_sent")
        mark_sentence(conn, "new", "abort_vad", final=True)
        mark_sentence(conn, "new", "stop_sent", final=True)
        self.assertEqual(self.logger.info.call_count, 4)
        self.assertIn("abort_vad", self.logger.info.call_args.args[0])

    def test_elapsed(self):
        with patch("core.utils.voice_timing.time.monotonic", return_value=self.trace.start + 0.25):
            self.trace.mark("chat_start")
        self.assertIn("elapsed_ms=250.0", self.logger.info.call_args.args[0])

    async def test_stop_notification_is_not_the_first_reply_packet(self):
        from core.handle.sendAudioHandle import _do_send_audio

        conn = SimpleNamespace(sentence_id="turn", _voice_timing=("turn", self.trace),
                               client_abort=False, conn_from_mqtt_gateway=False, websocket=AsyncMock())
        await _do_send_audio(conn, b"notification", {"sentence_id": "turn"})
        conn.websocket.send.assert_awaited_once()
        self.assertNotIn("first_audio_sent", self.trace.seen)
        self.trace.mark("audio_ready")
        await _do_send_audio(conn, b"reply", {"sentence_id": "turn"})
        self.assertIn("first_audio_sent", self.trace.seen)

    async def test_stale_device_abort_does_not_end_current_trace(self):
        from core.handle.abortHandle import handleAbortMessage

        conn = SimpleNamespace(sentence_id="turn", _voice_timing=("turn", self.trace),
                               logger=Mock(), audio_flow_control={"sentence_id": "old"})
        await handleAbortMessage(conn)
        self.assertFalse(self.trace.finished)
