import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from core.utils.memory_query import query_chat_memory


class ChatMemoryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.conn = SimpleNamespace(
            memory=SimpleNamespace(query_memory=AsyncMock(return_value="context")),
            config={}, loop=asyncio.get_running_loop(), logger=Mock(),
        )

    async def test_timeout_cancels_and_next_query_succeeds(self):
        cancelled = asyncio.Event()

        async def stalled(query):
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()

        self.conn.config["memory_query_timeout"] = 0.1
        self.conn.memory.query_memory.side_effect = stalled
        result = await asyncio.wait_for(
            asyncio.to_thread(query_chat_memory, self.conn, "first"), 2
        )
        self.assertIsNone(result)
        await asyncio.wait_for(cancelled.wait(), 1)
        self.conn.memory.query_memory.side_effect = None
        self.conn.config["memory_query_timeout"] = "nan"
        self.assertEqual(await asyncio.to_thread(query_chat_memory, self.conn, "next"), "context")

    async def test_skip(self):
        self.assertIsNone(query_chat_memory(self.conn, ""))
        self.conn.memory.query_memory.assert_not_called()
        self.conn.memory = None
        self.assertIsNone(query_chat_memory(self.conn, "hello"))

    async def test_provider_failures_do_not_log_query_or_prevent_retry(self):
        for error in (ConnectionError("private"), TimeoutError("private")):
            self.conn.memory.query_memory.side_effect = error
            result = await asyncio.to_thread(query_chat_memory, self.conn, "private")
            self.assertIsNone(result)
        self.assertNotIn("private", str(self.conn.logger.mock_calls))
        self.conn.memory.query_memory.side_effect = None
        self.assertEqual(await asyncio.to_thread(query_chat_memory, self.conn, "new"), "context")

    async def test_replaced_turn_cancels_pending_query(self):
        started = asyncio.Event()
        stopped = asyncio.Event()

        async def stalled(query):
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()

        self.conn.memory.query_memory.side_effect = stalled
        task = asyncio.create_task(asyncio.to_thread(
            query_chat_memory, self.conn, "old", started.is_set
        ))
        await asyncio.wait_for(started.wait(), 2)
        self.assertIsNone(await asyncio.wait_for(task, 2))
        await asyncio.wait_for(stopped.wait(), 1)
