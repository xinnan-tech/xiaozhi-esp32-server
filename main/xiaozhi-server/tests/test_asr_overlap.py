import ast
import asyncio
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock


class OverlapTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        path = Path(__file__).parents[1] / "core/providers/asr/base.py"
        tree = ast.parse(path.read_text(encoding="utf8"))
        methods = [n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef)
                   and n.name in ("receive_audio", "_dispatch_utterance")]
        scope = dict(asyncio=asyncio, InterfaceType=SimpleNamespace(STREAM="stream"),
                     logger=Mock(), TAG="test")
        exec(compile(ast.Module(body=methods, type_ignores=[]), str(path), "exec"), scope)
        self.asr = type("Provider", (), {m.name: scope[m.name] for m in methods})()
        self.asr.interface_type = "batch"
        self.conn = SimpleNamespace(config={"asr_overlap_vad": True}, asr=self.asr,
                                    client_listen_mode="auto", client_voice_stop=True,
                                    asr_audio=[], stop_event=asyncio.Event())
        self.conn.reset_audio_states = self.conn.asr_audio.clear
        self.release = asyncio.Event()
        self.seen = []

        async def recognize(conn, frames):
            self.seen.append(frames[0])
            await self.release.wait()

        self.asr.handle_voice_stop = recognize

    async def test_next_frames_buffer_while_first_is_busy(self):
        c = self.conn
        await asyncio.wait_for(self.asr.receive_audio(c, b"a" * 30000, True), 1)
        c.client_voice_stop = False
        await self.asr.receive_audio(c, b"b" * 30000, True)
        self.assertEqual(c.asr_audio, [b"b" * 30000])
        c.client_voice_stop = True
        second = asyncio.create_task(self.asr.receive_audio(c, b"c", True))
        await asyncio.sleep(0)
        self.assertFalse(second.done())
        self.assertEqual(self.seen, [b"a" * 30000])
        self.release.set()
        await asyncio.wait_for(second, 1)
        await asyncio.sleep(0)
        self.assertEqual(self.seen, [b"a" * 30000, b"b" * 30000 + b"c"])

    async def test_closed(self):
        self.conn._asr_closing = True
        await self.asr._dispatch_utterance(self.conn, b"late")
        self.assertFalse(self.seen)
        self.assertIsNone(getattr(self.conn, "_utterance_task", None))

    async def test_default_still_waits(self):
        self.conn.config.clear()
        task = asyncio.create_task(self.asr.receive_audio(self.conn, b"a" * 30000, True))
        await asyncio.sleep(0)
        self.assertFalse(task.done())
        self.release.set()
        await asyncio.wait_for(task, 1)
        self.assertEqual(self.conn.asr_audio, [])
