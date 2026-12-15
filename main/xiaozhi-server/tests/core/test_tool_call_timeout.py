"""工具等待超时不代表操作失败，下一轮对话需要看到这次调用。"""

from concurrent.futures import Future
from types import SimpleNamespace
from unittest.mock import Mock

from core.connection import ConnectionHandler
from core.utils.dialogue import Dialogue, Message
from plugins_func.register import Action, ActionResponse


def _chat(monkeypatch, *futures):
    conn = ConnectionHandler.__new__(ConnectionHandler)
    conn.config = {"tool_call_timeout": 0}
    conn.logger = Mock()
    conn.session_id = "test"
    conn.intent_type = "function_call"
    conn.client_abort = conn.read_config_from_api = False
    conn.memory = conn.loop = None
    conn.dialogue = Dialogue()
    conn.tts = Mock()
    conn.func_handler = Mock()
    conn.func_handler.get_functions.return_value = []
    conn.llm = Mock()
    calls = [
        SimpleNamespace(
            id=f"call-{i}",
            function=SimpleNamespace(name="add_reminder", arguments=f'{{"hour":{i}}}'),
        )
        for i in range(len(futures))
    ]
    conn.llm.response_with_functions.return_value = [(None, calls)]
    # 直接控制完成顺序，不依赖 sleep 或真实设备。
    monkeypatch.setattr(
        "core.connection.asyncio.run_coroutine_threadsafe", Mock(side_effect=futures)
    )
    assert conn.chat("设置提醒")
    return conn


def test_timeout_keeps_call_and_updates_only_its_result(monkeypatch):
    future = Future()
    conn = _chat(monkeypatch, future)
    history = conn.dialogue.get_llm_dialogue()
    assert [m["role"] for m in history] == ["user", "assistant", "tool", "assistant"]
    call = history[1]["tool_calls"][0]
    assert call["id"] == history[2]["tool_call_id"] == "call-0"
    assert call["function"] == {"name": "add_reminder", "arguments": '{"hour":0}'}
    assert "未知" in history[2]["content"]
    spoken = conn.tts.tts_one_sentence.call_args.kwargs["content_detail"]
    assert spoken == history[3]["content"]
    assert "确认" in spoken and "再试" not in spoken

    conn.dialogue.put(Message(role="user", content="现在几点？"))
    future.set_result(ActionResponse(Action.REQLLM, result="已设置提醒"))
    updated = conn.dialogue.get_llm_dialogue()
    assert updated[2]["content"] == "已设置提醒"
    assert updated[:2] == history[:2] and updated[3:4] == history[3:]
    assert updated[4:] == [{"role": "user", "content": "现在几点？"}]
    conn.tts.tts_one_sentence.assert_called_once()
    conn.llm.response_with_functions.assert_called_once()


def test_late_results_do_not_cross_calls(monkeypatch):
    first, second, third = Future(), Future(), Future()
    conn = _chat(monkeypatch, first, second, third)
    third.set_exception(RuntimeError("disconnected"))
    second.set_result(ActionResponse(Action.RESPONSE, response="第二个提醒已设置"))
    first.cancel()
    results = [m for m in conn.dialogue.get_llm_dialogue() if m["role"] == "tool"]
    assert [m["tool_call_id"] for m in results] == ["call-0", "call-1", "call-2"]
    assert "未知" in results[0]["content"]
    assert results[1]["content"] == "第二个提醒已设置"
    assert "未知" in results[2]["content"]


def test_completed_tool_keeps_its_normal_response(monkeypatch):
    future = Future()
    future.set_result(ActionResponse(Action.RESPONSE, response="已设置提醒"))
    conn = _chat(monkeypatch, future)
    assert conn.dialogue.get_llm_dialogue() == [
        {"role": "user", "content": "设置提醒"},
        {"role": "assistant", "content": "已设置提醒"},
    ]
