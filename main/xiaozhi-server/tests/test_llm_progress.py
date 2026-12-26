import threading
import time
import unittest
from types import SimpleNamespace

from core.utils.llm_progress import StreamTimeout, has_progress, watch_stream


class ProgressTests(unittest.TestCase):
    def setUp(self):
        self.slots = threading.BoundedSemaphore(1)
        self.config = {"llm_progress_timeout": {"first": 0.2, "idle": 0.1}}

    def watch(self, source):
        return watch_stream(lambda cancelled: source, self.config, self.slots, lambda: False)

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
        self.assertEqual(list(watch_stream(lambda cancelled: ["a"], {}, None, None)), ["a"])
        self.assertEqual(list(self.watch(["a", "b"])), ["a", "b"])

    def test_disabled_keeps_original_provider_stream_and_cancel_callback(self):
        source = iter(["one"])
        stale = threading.Event()

        def open_stream(cancelled):
            self.assertEqual(cancelled, stale.is_set)
            return source

        self.assertIs(watch_stream(open_stream, {}, None, stale.is_set), source)

    def test_partial_tool_arguments_timeout_does_not_reopen_or_complete(self):
        requests = []
        stop = threading.Event()

        def source(cancelled):
            requests.append("tool-request")
            yield None, [{"function": {"name": "lookup", "arguments": '{"key":'}}]
            stop.wait(2)
            yield None, [{"function": {"arguments": '"late"}'}}]

        stream = watch_stream(source, self.config, self.slots, lambda: False)
        try:
            self.assertIsNone(next(stream)[0])
            with self.assertRaisesRegex(StreamTimeout, "idle"):
                next(stream)
            self.assertEqual(list(stream), [])
            self.assertEqual(requests, ["tool-request"])
        finally:
            stop.set()

    def test_stale(self):
        self.assertEqual(list(watch_stream(
            lambda cancelled: self.fail("opened a stale turn"), self.config, self.slots, lambda: True,
        )), [])

    def test_slow_consumer_does_not_spend_model_budget(self):
        stream = self.watch(iter(["one", "two"]))
        self.assertEqual(next(stream), "one")
        time.sleep(0.2)
        self.assertEqual(next(stream), "two")
        time.sleep(0.2)
        self.assertEqual(list(stream), [])

    def test_slow_provider_does_timeout(self):
        def source():
            yield "one"
            time.sleep(0.2)
            yield "late"

        stream = self.watch(source())
        self.assertEqual(next(stream), "one")
        with self.assertRaisesRegex(StreamTimeout, "idle"):
            next(stream)

    def test_timeout_notifies_provider_and_reader_slot_recovers(self):
        closed = threading.Event()

        def source(cancelled):
            try:
                yield "one"
                while not cancelled():
                    time.sleep(0.005)
            finally:
                closed.set()

        stream = watch_stream(source, self.config, self.slots, lambda: False)
        self.assertEqual(next(stream), "one")
        with self.assertRaisesRegex(StreamTimeout, "idle"):
            next(stream)
        self.assertTrue(closed.wait(1))
        self.assertEqual(list(self.watch(["second"])), ["second"])

    def test_close_while_suspended_releases_provider(self):
        closed = threading.Event()

        def source():
            try:
                yield "one"
                self.fail("must not start another read")
            finally:
                closed.set()

        stream = self.watch(source())
        self.assertEqual(next(stream), "one")
        stream.close()
        self.assertTrue(closed.wait(1))

    def test_abort_ends_iteration_without_error_or_replay(self):
        stale = threading.Event()
        closed = threading.Event()

        def source(cancelled):
            try:
                yield "partial"
                stale.set()
                yield "late"
            finally:
                closed.set()

        self.assertEqual(list(watch_stream(source, self.config, self.slots, stale.is_set)), ["partial"])
        self.assertTrue(closed.wait(1))

    def test_empty_end(self):
        with self.assertRaisesRegex(StreamTimeout, "without content"):
            list(self.watch([" ", ""]))

    def test_blocking_open(self):
        release = threading.Event()
        try:
            with self.assertRaisesRegex(StreamTimeout, "first"):
                list(watch_stream(lambda cancelled: release.wait(3) and ["late"],
                                  self.config, self.slots, lambda: False))
        finally:
            release.set()

    def test_provider_error_not_retried(self):
        def source():
            yield "start"
            raise RuntimeError("failed")

        with self.assertRaisesRegex(RuntimeError, "failed"):
            list(self.watch(source()))
