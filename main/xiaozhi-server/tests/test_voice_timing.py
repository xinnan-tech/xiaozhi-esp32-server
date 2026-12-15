import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from core.utils.voice_timing import VoiceTiming, mark_sentence


class TimingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.logger = Mock()
        self.trace = VoiceTiming(self.logger)

    async def test_preserves_result_without_logging_text(self):
        result = await self.trace.measure(asyncio.sleep(0, result="private"), "asr_done")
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
        for _ in range(3):
            mark_sentence(conn, "new", "first_audio_sent")
        mark_sentence(conn, "new", "abort_vad", final=True)
        mark_sentence(conn, "new", "stop_sent", final=True)
        self.assertEqual(self.logger.info.call_count, 3)
        self.assertIn("abort_vad", self.logger.info.call_args.args[0])

    def test_elapsed(self):
        with patch("core.utils.voice_timing.time.monotonic", return_value=self.trace.start + 0.25):
            self.trace.mark("chat_start")
        self.assertIn("elapsed_ms=250.0", self.logger.info.call_args.args[0])
