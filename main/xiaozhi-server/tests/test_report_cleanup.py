import ast
import queue
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock


class ReportCleanupTests(unittest.TestCase):
    def test_interrupt_preserves_reports_and_close_drains_without_tts(self):
        path = Path(__file__).parents[1] / "core/connection.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        method = next(n for n in ast.walk(tree)
                      if isinstance(n, ast.FunctionDef) and n.name == "clear_queues")
        scope = {"queue": queue, "TAG": "test"}
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), "exec"), scope)
        tts = SimpleNamespace(tts_text_queue=queue.Queue(), tts_audio_queue=queue.Queue())
        conn = SimpleNamespace(tts=tts, report_queue=queue.Queue(), logger=Mock())
        for q in (tts.tts_text_queue, tts.tts_audio_queue, conn.report_queue):
            q.put("pending")
        scope["clear_queues"](conn)
        self.assertTrue(tts.tts_text_queue.empty())
        self.assertTrue(tts.tts_audio_queue.empty())
        self.assertEqual(conn.report_queue.qsize(), 1)
        conn.tts = None
        scope["clear_queues"](conn, include_reports=True)
        self.assertTrue(conn.report_queue.empty())
        self.assertEqual(conn.report_queue.unfinished_tasks, 0)
