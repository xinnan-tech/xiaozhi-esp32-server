import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

from core.utils.report_queue import ReportQueue


class ReportQueueTests(unittest.TestCase):
    def test_overflow_preserves_fifo_and_recovers(self):
        backlog = ReportQueue("2")
        logger = Mock()
        self.assertTrue(backlog.offer("first", logger))
        self.assertTrue(backlog.offer("second", logger))
        self.assertFalse(backlog.offer("private text", logger))
        self.assertNotIn("private text", str(logger.warning.call_args))
        self.assertEqual(backlog.get_nowait(), "first")
        backlog.task_done()
        self.assertTrue(backlog.offer("third", logger))
        for expected in ("second", "third"):
            self.assertEqual(backlog.get_nowait(), expected)
            backlog.task_done()
        self.assertEqual(backlog.unfinished_tasks, 0)

    def test_concurrent_producers_without_consumer(self):
        backlog = ReportQueue(8)
        logger = Mock()
        with ThreadPoolExecutor(max_workers=5) as pool:
            accepted = list(pool.map(lambda i: backlog.offer(i, logger), range(1008)))
        self.assertEqual(sum(accepted), 8)
        self.assertEqual(backlog.qsize(), 8)
        self.assertEqual(backlog.dropped, 1000)
        self.assertEqual(logger.warning.call_count, 11)

    def test_invalid_size_never_means_unbounded(self):
        for value in (0, -1, None, "invalid", float("inf")):
            self.assertEqual(ReportQueue(value).maxsize, 64)
