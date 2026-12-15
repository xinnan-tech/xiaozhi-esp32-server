import threading
import unittest
from types import SimpleNamespace

from core.utils.llm_progress import StreamTimeout, has_progress, watch_stream


class ProgressTests(unittest.TestCase):
    def setUp(self):
        self.slots = threading.BoundedSemaphore(1)
        self.config = {"llm_progress_timeout": {"first": 0.2, "idle": 0.1}}

    def watch(self, source):
        return watch_stream(lambda: source, self.config, self.slots, lambda: False)

    def test_stalled_first_and_bounded_readers(self):
        release = threading.Event()
        closed = threading.Event()

        def source():
            try:
                release.wait(3)
                yield "late"
            finally:
                closed.set()

        try:
            with self.assertRaisesRegex(StreamTimeout, "first"):
                list(self.watch(source()))
            with self.assertRaisesRegex(StreamTimeout, "previous"):
                list(self.watch(iter(["second"])))
        finally:
            release.set()
        self.assertTrue(closed.wait(1))

    def test_empty_chunks_do_not_extend_idle(self):
        def source():
            yield "hello"
            while True:
                yield " "

        stream = self.watch(source())
        self.assertEqual(next(stream), "hello")
        with self.assertRaisesRegex(StreamTimeout, "idle"):
            for _ in stream:
                pass

    def test_tool_progress(self):
        self.assertTrue(has_progress((None, [SimpleNamespace(
            function=SimpleNamespace(name=None, arguments='{"key":')
        )])))
        self.assertTrue(has_progress((None, [{"function": {"name": "lookup"}}])))
        self.assertFalse(has_progress((None, [{"function": {"arguments": ""}}])))

    def test_disabled_and_normal(self):
        self.assertEqual(list(watch_stream(lambda: ["a"], {}, None, None)), ["a"])
        self.assertEqual(list(self.watch(["a", "b"])), ["a", "b"])

    def test_stale(self):
        with self.assertRaisesRegex(StreamTimeout, "obsolete"):
            list(watch_stream(lambda: ["late"], self.config, self.slots, lambda: True))

    def test_empty_end(self):
        with self.assertRaisesRegex(StreamTimeout, "without content"):
            list(self.watch([" ", ""]))

    def test_blocking_open(self):
        release = threading.Event()
        try:
            with self.assertRaisesRegex(StreamTimeout, "first"):
                list(watch_stream(lambda: release.wait(3) and ["late"],
                                  self.config, self.slots, lambda: False))
        finally:
            release.set()

    def test_provider_error_not_retried(self):
        def source():
            yield "start"
            raise RuntimeError("failed")

        with self.assertRaisesRegex(RuntimeError, "failed"):
            list(self.watch(source()))
