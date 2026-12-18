import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from core.utils.voiceprint_wait import chat_wait_seconds, recognize_with_voiceprint


class VoiceprintWaitTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.conn = SimpleNamespace(intent_type="nointent", logger=Mock(), config={
            "selected_module": {"Intent": "plain"},
            "Intent": {"plain": {"type": "nointent"}},
            "voiceprint_chat_wait_ms": 20,
        })

    def test_fail_closed(self):
        for value in (None, False, -1, "nan", "inf", "bad", 0):
            self.conn.config["voiceprint_chat_wait_ms"] = value
            self.assertIsNone(chat_wait_seconds(self.conn))
        del self.conn.config["voiceprint_chat_wait_ms"]
        self.assertIsNone(chat_wait_seconds(self.conn))
        self.conn.config["voiceprint_chat_wait_ms"] = 150
        self.assertEqual(chat_wait_seconds(self.conn), 0.15)
        self.conn.func_handler = object()
        self.assertIsNone(chat_wait_seconds(self.conn))
        self.conn.func_handler = None
        self.conn.config["Intent"]["plain"]["type"] = "function_call"
        self.assertIsNone(chat_wait_seconds(self.conn))

    async def test_tools_keep_identity(self):
        for mode in ("function_call", "intent_llm"):
            self.conn.intent_type = mode
            result = await recognize_with_voiceprint(
                self.conn, asyncio.sleep(0, result="text"), asyncio.sleep(0.05, result="id")
            )
            self.assertEqual(tuple(result), ("text", "id"))

    async def test_voiceprint_finishes_during_long_asr(self):
        result = await recognize_with_voiceprint(
            self.conn, asyncio.sleep(0.1, result="text"), asyncio.sleep(0.05, result="id")
        )
        self.assertEqual(result, ("text", "id"))

    async def test_late_identity_discarded(self):
        cleanup = asyncio.Event()
        cancelled = asyncio.Event()

        async def slow():
            try:
                await asyncio.Event().wait()
            except asyncio.CancelledError:
                cancelled.set()
                await cleanup.wait()
                return "old"

        try:
            result = await asyncio.wait_for(recognize_with_voiceprint(
                self.conn, asyncio.sleep(0, result="first"), slow()
            ), 1)
            self.assertEqual(result, ("first", None))
            await asyncio.wait_for(cancelled.wait(), 1)
        finally:
            cleanup.set()
        result = await recognize_with_voiceprint(
            self.conn, asyncio.sleep(0, result="next"), asyncio.sleep(0, result="new")
        )
        self.assertEqual(result, ("next", "new"))

    async def test_provider_error(self):
        async def fail():
            raise RuntimeError("offline")

        text, identity = await recognize_with_voiceprint(
            self.conn, asyncio.sleep(0, result="text"), fail()
        )
        self.assertEqual(text, "text")
        self.assertIsInstance(identity, RuntimeError)
