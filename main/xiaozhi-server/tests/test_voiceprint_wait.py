import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from core.utils.voiceprint_wait import (
    chat_wait_seconds, close_voiceprint_wait, recognize_with_voiceprint,
)


async def _delay(seconds, result=None):
    # tests/conftest.py replaces asyncio.sleep with a no-op under pytest.
    loop = asyncio.get_running_loop()
    done = loop.create_future()
    handle = loop.call_later(seconds, done.set_result, result)
    try:
        return await done
    finally:
        handle.cancel()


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
                self.conn, _delay(0, result="text"), lambda: _delay(0.05, result="id")
            )
            self.assertEqual(tuple(result), ("text", "id"))

    async def test_voiceprint_finishes_during_long_asr(self):
        result = await recognize_with_voiceprint(
            self.conn, _delay(0.1, result="text"), lambda: _delay(0.05, result="id")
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
                self.conn, _delay(0, result="first"), slow
            ), 1)
            self.assertEqual(result, ("first", None))
            await asyncio.wait_for(cancelled.wait(), 1)
            old_task = self.conn._chat_voiceprint
            factory = Mock(side_effect=AssertionError("orphan lookup"))
            for _ in range(10):
                self.assertEqual(await recognize_with_voiceprint(
                    self.conn, _delay(0, result="another"), factory
                ), ("another", None))
            factory.assert_not_called()
        finally:
            cleanup.set()
        await old_task
        result = await recognize_with_voiceprint(
            self.conn, _delay(0, result="next"), lambda: _delay(0, result="new")
        )
        self.assertEqual(result, ("next", "new"))

    async def test_provider_error(self):
        async def fail():
            raise RuntimeError("offline")

        text, identity = await recognize_with_voiceprint(
            self.conn, _delay(0, result="text"), fail
        )
        self.assertEqual(text, "text")
        self.assertIsInstance(identity, RuntimeError)

    async def test_child_cancellation_is_not_an_identity(self):
        async def cancelled():
            raise asyncio.CancelledError

        self.assertEqual(await recognize_with_voiceprint(
            self.conn, _delay(0, result="text"), cancelled
        ), ("text", None))
        self.conn.intent_type = "function_call"
        with self.assertRaises(asyncio.CancelledError):
            await recognize_with_voiceprint(
                self.conn, _delay(0, result="text"), cancelled
            )

    async def test_parent_cancellation_releases_slot(self):
        started = asyncio.Event()

        async def identify():
            started.set()
            await asyncio.Event().wait()

        caller = asyncio.create_task(recognize_with_voiceprint(
            self.conn, asyncio.Event().wait(), identify
        ))
        await asyncio.wait_for(started.wait(), 1)
        caller.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await caller
        await _delay(0)
        self.assertIsNone(self.conn._chat_voiceprint)

    async def test_close_cancels_active_voiceprint(self):
        started = asyncio.Event()

        async def identify():
            started.set()
            await asyncio.Event().wait()

        caller = asyncio.create_task(recognize_with_voiceprint(
            self.conn, _delay(0, result="text"), identify
        ))
        await asyncio.wait_for(started.wait(), 1)
        close_voiceprint_wait(self.conn)
        with self.assertRaises(asyncio.CancelledError):
            await asyncio.wait_for(caller, 1)
        self.assertIsNone(self.conn._chat_voiceprint)
