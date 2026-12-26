"""Delayed intent workers must not send a stale answer under another turn."""
import asyncio
import json
import queue
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from core.connection import ConnectionHandler
from core.handle import intentHandler
from core.providers.tts.base import TTSProviderBase
from core.providers.tts.dto.dto import SentenceType
from core.utils.dialogue import Dialogue
from plugins_func.register import Action, ActionResponse


@pytest.fixture
def conn(monkeypatch):
    monkeypatch.setattr(intentHandler, "send_stt_message", AsyncMock())
    monkeypatch.setattr(intentHandler, "enqueue_tool_report", Mock())
    c = ConnectionHandler.__new__(ConnectionHandler)
    c.config = {"tool_call_timeout": 2}
    c.logger = Mock()
    c.sentence_id = "A"
    c.client_abort = False
    c.dialogue = Dialogue()
    c.executor = Mock()
    c.tts = SimpleNamespace(tts_text_queue=queue.Queue(), store_tts_text=Mock())
    c.tts.tts_one_sentence = TTSProviderBase.tts_one_sentence.__get__(c.tts)
    c.func_handler = SimpleNamespace(handle_llm_function_call=AsyncMock(
        return_value=ActionResponse(Action.RESPONSE, response="old")
    ))
    c.intent = SimpleNamespace(replyResult=AsyncMock(return_value="old"))
    return c


async def submit(conn, name="lookup"):
    conn.loop = asyncio.get_running_loop()
    payload = json.dumps({"function_call": {"name": name}})
    assert await intentHandler.process_intent_result(conn, payload, "question")
    return conn.executor.submit.call_args.args[0]


def assert_silent(conn):
    conn.tts.store_tts_text.assert_not_called()
    assert conn.tts.tts_text_queue.empty()
    assert not any(m.role == "assistant" for m in conn.dialogue.dialogue)


@pytest.mark.parametrize("name", ["result_for_context", "lookup"])
def test_stt_cannot_clear_a_new_abort(conn, name):
    async def interrupt(*args):
        conn.client_abort = True

    intentHandler.send_stt_message.side_effect = interrupt
    payload = json.dumps({"function_call": {"name": name}})
    assert asyncio.run(intentHandler.process_intent_result(conn, payload, "question"))
    assert conn.client_abort
    conn.executor.submit.assert_not_called()
    assert_silent(conn)


@pytest.mark.parametrize("name", ["result_for_context", "lookup"])
def test_queue_delay_does_not_start_stale_work(conn, name):
    async def run():
        worker = await submit(conn, name)
        conn.sentence_id = "B"
        await asyncio.to_thread(worker)

    asyncio.run(run())
    conn.func_handler.handle_llm_function_call.assert_not_awaited()
    conn.intent.replyResult.assert_not_awaited()
    assert not conn.dialogue.dialogue
    assert_silent(conn)


@pytest.mark.parametrize("action", [Action.RESPONSE, Action.REQLLM, Action.ERROR])
def test_completed_tool_reported_but_not_spoken_after_replacement(conn, action):
    async def tool(*args, **kwargs):
        conn.sentence_id = "B"
        return ActionResponse(action, result="old", response="old")

    conn.func_handler.handle_llm_function_call.side_effect = tool

    async def run():
        await asyncio.to_thread(await submit(conn))

    asyncio.run(run())
    conn.func_handler.handle_llm_function_call.assert_awaited_once()
    assert intentHandler.enqueue_tool_report.call_args.kwargs["report_tool_call"] is False
    conn.intent.replyResult.assert_not_awaited()
    assert [m.role for m in conn.dialogue.dialogue] == ["user"]
    assert_silent(conn)


@pytest.mark.parametrize("name", ["result_for_context", "lookup"])
def test_abort_during_reply_suppresses_text(conn, name):
    async def reply(*args):
        conn.client_abort = True
        return "old"

    conn.intent.replyResult.side_effect = reply
    conn.func_handler.handle_llm_function_call.return_value = ActionResponse(
        Action.REQLLM, result="data"
    )

    async def run():
        await asyncio.to_thread(await submit(conn, name))

    asyncio.run(run())
    conn.intent.replyResult.assert_awaited_once()
    assert_silent(conn)


def test_current_answer_has_one_id_throughout(conn):
    conn.func_handler.handle_llm_function_call.return_value = ActionResponse(
        Action.RESPONSE, response="answer"
    )

    async def run():
        await asyncio.to_thread(await submit(conn))

    asyncio.run(run())
    conn.tts.store_tts_text.assert_called_once_with("A", "answer")
    messages = list(conn.tts.tts_text_queue.queue)
    assert [m.sentence_type for m in messages] == [
        SentenceType.FIRST, SentenceType.MIDDLE, SentenceType.LAST
    ]
    assert all(m.sentence_id == "A" for m in messages)
    assert conn.dialogue.dialogue[-1].content == "answer"


def test_turn_change_during_tts_cannot_retag_output(conn):
    conn.tts.store_tts_text.side_effect = lambda *_: setattr(conn, "sentence_id", "B")

    async def run():
        await asyncio.to_thread(await submit(conn))

    asyncio.run(run())
    conn.tts.store_tts_text.assert_called_once_with("A", "old")
    assert all(m.sentence_id == "A" for m in conn.tts.tts_text_queue.queue)
    assert [m.role for m in conn.dialogue.dialogue] == ["user"]
