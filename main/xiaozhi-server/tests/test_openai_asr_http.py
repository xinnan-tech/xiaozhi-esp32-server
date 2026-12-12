import ast
import asyncio
import math
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import List, Optional, Tuple
from unittest.mock import Mock


class OpenAIASRTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        path = Path(__file__).parents[1] / "core/providers/asr/openai.py"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        tree.body = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
        self.http = Mock()
        scope = dict(globals(), requests=self.http, ASRProviderBase=object,
                     InterfaceType=Mock(), logger=Mock(), TAG="test")
        exec(compile(tree, str(path), "exec"), scope)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.wav = Path(tmp.name) / "test.wav"
        self.wav.write_bytes(b"audio")
        self.provider = scope["ASRProvider"](
            dict(output_dir=tmp.name, connect_timeout="2", read_timeout=7), True
        )
        self.timeout = scope["_timeout"]

    async def test_request_off_loop(self):
        loop_thread = threading.get_ident()
        threads = []

        def post(*args, **kwargs):
            threads.append(threading.get_ident())
            return SimpleNamespace(status_code=200, json=lambda: {"text": "ok"})

        self.http.post.side_effect = post
        result = await self.provider.speech_to_text([], "test", SimpleNamespace(file_path=self.wav))
        self.assertEqual(result, ("ok", self.wav))
        self.assertNotEqual(threads[0], loop_thread)
        kwargs = self.http.post.call_args.kwargs
        self.assertEqual(kwargs["timeout"], (2, 7))
        self.assertEqual(kwargs["files"]["file"], ("test.wav", b"audio"))

    async def test_timeout_does_not_retry(self):
        self.http.post.side_effect = TimeoutError()
        result = await self.provider.speech_to_text([], "test", SimpleNamespace(file_path=self.wav))
        self.assertEqual(result, ("", None))
        self.http.post.assert_called_once()

    def test_invalid_limits(self):
        for value in (None, "bad", -1, 0, "nan", "inf"):
            self.assertEqual(self.timeout(value, 5), 5)
