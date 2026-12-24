import ast
import queue
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock


class ReportDispatchTest(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).parents[1] / "core/connection.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        method = next(n for n in ast.walk(tree)
                      if isinstance(n, ast.FunctionDef) and n.name == "_report_worker")
        scope = {"queue": queue, "TAG": "test"}
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), "exec"), scope)
        self.run_worker = scope["_report_worker"]

    def test_failure_does_not_stop_next_report(self):
        reports = queue.Queue()
        for item in [(1,), (2,), None]:
            reports.put(item)
        process = Mock(side_effect=[RuntimeError("failed"), None])
        conn = SimpleNamespace(report_queue=reports, stop_event=threading.Event(),
                               logger=Mock(), _process_report=process)
        self.run_worker(conn)
        self.assertEqual(process.call_count, 2)
        self.assertEqual(reports.unfinished_tasks, 0)

    def test_stop_during_dequeue_skips_report(self):
        stop = threading.Event()
        reports = Mock()
        reports.get.side_effect = lambda timeout: stop.set() or (1,)
        conn = SimpleNamespace(report_queue=reports, stop_event=stop,
                               logger=Mock(), _process_report=Mock())
        self.run_worker(conn)
        conn._process_report.assert_not_called()
        reports.task_done.assert_called_once_with()

    def test_slow_report_leaves_chat_worker_available(self):
        started, release = threading.Event(), threading.Event()
        reports = queue.Queue()
        seen = []

        def process(item):
            seen.append(item)
            started.set()
            release.wait(5)

        with ThreadPoolExecutor(max_workers=1) as chat:
            conn = SimpleNamespace(report_queue=reports, executor=chat,
                                   stop_event=threading.Event(), logger=Mock(),
                                   _process_report=process)
            for item in [(1,), (2,), None]:
                reports.put(item)
            worker = threading.Thread(target=self.run_worker, args=(conn,), daemon=True)
            worker.start()
            try:
                self.assertTrue(started.wait(2))
                self.assertEqual(chat.submit(str, "reply").result(timeout=1), "reply")
            finally:
                release.set()
                worker.join(2)
            self.assertFalse(worker.is_alive())
            self.assertEqual(seen, [1, 2])
            self.assertEqual(reports.unfinished_tasks, 0)
