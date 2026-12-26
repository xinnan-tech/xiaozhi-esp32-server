"""确定时序的取消/换轮/abort 归属回归；驱动真实 chat 与 handleAbortMessage，不 mock 判据本身。

设备侧前提见 abortHandle.handleAbortMessage 内残留判定注释。
"""
from __future__ import annotations

import asyncio
import queue
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from core.connection import ConnectionHandler
from core.handle.abortHandle import handleAbortMessage
from core.utils.dialogue import Dialogue, Message


class _FakeLogger:
    """只实现 chat() 用到的日志接口。"""

    def bind(self, **_kwargs):
        return self

    def _noop(self, *_args, **_kwargs):
        return None

    info = debug = warning = error = _noop


class _FakeTTS:
    """收集 chat() 投递到 TTS 文本队列的内容。"""

    def __init__(self):
        self.tts_text_queue = queue.Queue()
        self.stored_text = {}

    def store_tts_text(self, sentence_id, text):
        self.stored_text[sentence_id] = text


class _FakeLLM:
    """按顺序吐出分片；abort_at 指定在第几个分片前模拟一次"迟到的打断"。"""

    def __init__(self, conn, chunks, abort_at=None):
        self.conn = conn
        self.chunks = chunks
        self.abort_at = abort_at

    def response(self, session_id, dialogue, **kwargs):
        for index, chunk in enumerate(self.chunks):
            if self.abort_at is not None and index == self.abort_at:
                # 模拟 abortHandle.handleAbortMessage() 在本轮流式期间到达
                self.conn.client_abort = True
            yield chunk


def _make_conn(chunks, abort_at=None, stale_abort=False):
    """构造一个只具备 chat() 所需属性的连接对象（不跑 __init__）。"""
    conn = ConnectionHandler.__new__(ConnectionHandler)
    conn.logger = _FakeLogger()
    conn.tts = _FakeTTS()
    conn.dialogue = Dialogue()
    conn.dialogue.put(Message(role="system", content="你是小智。"))
    conn.config = {}
    conn.session_id = "test-session"
    conn.sentence_id = "turn-1"  # startToChat 提交前设定的本轮轮次
    conn.intent_type = "intent_llm"  # 走普通（非 function_call）分支
    conn.memory = None
    conn.features = {"emoji": False}  # 跳过情绪识别（需要事件循环）
    conn.current_speaker = None
    conn.system_introduced_speakers = set()
    conn.llm = _FakeLLM(conn, chunks, abort_at)
    conn.client_abort = stale_abort
    return conn


def _sent_texts(conn):
    """取出投递给 TTS 的 TEXT 内容（忽略 FIRST/LAST 这类 ACTION 占位消息）。"""
    texts = []
    while not conn.tts.tts_text_queue.empty():
        item = conn.tts.tts_text_queue.get_nowait()
        if getattr(item, "content_detail", None):
            texts.append(item.content_detail)
    return texts


def test_chat_does_not_clear_abort():
    """chat 无法判断 abort 归属，必须尊重取消；仅新轮入口清理。"""
    conn = _make_conn(["第一句。", "第二句。"], stale_abort=True)

    assert ConnectionHandler.chat(conn, "念一首诗", current_sentence_id="turn-1") is True
    assert conn.client_abort is True
    assert _sent_texts(conn) == []


def test_abort_during_current_stream_still_interrupts():
    """本轮流式期间新产生的 abort 仍要即时打断。"""
    conn = _make_conn(["第一句。", "第二句。", "第三句。"], abort_at=1)

    assert ConnectionHandler.chat(conn, "念一首诗", current_sentence_id="turn-1") is True
    assert _sent_texts(conn) == ["第一句。"]


def test_clean_abort_keeps_partial_for_followup():
    """打断未换轮：partial 进历史（"接着说"依赖），且不发 LAST。"""
    conn = _make_conn(["第一句。", "第二句。", "第三句。"], abort_at=1)

    assert ConnectionHandler.chat(conn, "念一首诗", current_sentence_id="turn-1") is True

    assistant_msgs = [
        m["content"] for m in conn.dialogue.get_llm_dialogue()
        if m["role"] == "assistant"
    ]
    assert assistant_msgs == ["第一句。"]
    assert conn.tts.stored_text.get("turn-1") == "第一句。"

    while not conn.tts.tts_text_queue.empty():
        item = conn.tts.tts_text_queue.get_nowait()
        assert item.sentence_type.name != "LAST"


def test_clean_abort_with_tool_calls_skips_tools_but_keeps_partial():
    """打断落在流结束与工具调度之间：不执行工具。"""
    conn = _make_conn([])
    conn.intent_type = "function_call"

    def response_with_functions(session_id, dialogue, functions=None, **kwargs):
        yield "", [{"id": "t1", "name": "play_music", "arguments": "{}"}]
        conn.client_abort = True

    conn.llm.response_with_functions = response_with_functions

    # 误入工具分支会因缺 func_handler 抛错
    assert ConnectionHandler.chat(conn, "播放音乐", current_sentence_id="turn-1") is True
    assert not conn.tts.stored_text


def test_no_abort_delivers_whole_answer():
    """没有任何打断时，全部分片都要投递给 TTS。"""
    conn = _make_conn(["一", "二", "三"])

    assert ConnectionHandler.chat(conn, "数数", current_sentence_id="turn-1") is True
    assert _sent_texts(conn) == ["一", "二", "三"]


@pytest.mark.parametrize("replace_turn", [False, True])
def test_cancellation_before_first_chunk_closes_stream_without_history_or_last(replace_turn):
    conn = _make_conn([])
    closed = []

    def response(*args, **kwargs):
        try:
            if replace_turn:
                conn.sentence_id = "new-turn"
            else:
                conn.client_abort = True
            yield "不能播报"
        finally:
            closed.append(True)

    conn.llm.response = response
    assert conn.chat("旧问题", current_sentence_id="turn-1") is True
    assert closed == [True]
    items = list(conn.tts.tts_text_queue.queue)
    assert len(items) == 1  # 只有生成前的 FIRST，没有 TEXT/LAST
    assert not conn.tts.stored_text
    assert all(m["role"] != "assistant" for m in conn.dialogue.get_llm_dialogue())


def test_cancel_during_memory_wait_is_preserved(monkeypatch):
    conn = _make_conn(["不能复活"])
    conn.memory = SimpleNamespace(query_memory=lambda query: None)
    conn.loop = None

    def result():
        conn.client_abort = True
        return "memory"

    monkeypatch.setattr("core.connection.asyncio.run_coroutine_threadsafe",
                        lambda *args: SimpleNamespace(result=result))
    assert conn.chat("问题", current_sentence_id="turn-1") is True
    assert conn.client_abort is True
    assert _sent_texts(conn) == []


def test_timing_marks_failed_submission(monkeypatch):
    from unittest.mock import Mock
    from core.handle import receiveAudioHandle
    from core.utils.voice_timing import VoiceTiming

    conn = _make_conn([])
    conn.need_bind = False
    conn.max_output_size = 0
    conn.client_is_speaking = False
    conn.executor = SimpleNamespace(submit=Mock(side_effect=RuntimeError("closed")))
    monkeypatch.setattr(receiveAudioHandle, "handle_user_intent", AsyncMock(return_value=False))
    monkeypatch.setattr(receiveAudioHandle, "send_stt_message", AsyncMock())
    trace = VoiceTiming(conn.logger)
    with pytest.raises(RuntimeError, match="closed"):
        asyncio.run(receiveAudioHandle.startToChat(conn, "问题", timing=trace))
    assert trace.finished and "submit_failed" in trace.seen
    assert "chat_start" not in trace.seen


def test_timing_marks_model_initialization_failure():
    from unittest.mock import Mock
    from core.utils.voice_timing import VoiceTiming

    conn = _make_conn([])
    trace = VoiceTiming(conn.logger)
    conn._voice_timing = ("turn-1", trace)
    conn.llm.response = Mock(side_effect=ConnectionError("offline"))
    conn.chat("问题", current_sentence_id="turn-1")
    conn.llm.response.assert_called_once()
    assert trace.finished and "llm_init_failed" in trace.seen
    assert "first_text" not in trace.seen


def test_delayed_old_worker_cannot_claim_new_turn():
    conn = _make_conn(["新回答"])
    conn.sentence_id = "new-turn"
    assert conn.chat("旧问题", current_sentence_id="old-turn") is True
    assert conn.sentence_id == "new-turn"
    assert conn.tts.tts_text_queue.empty()
    assert conn.chat("新问题", current_sentence_id="new-turn") is True
    assert _sent_texts(conn) == ["新回答"]


def test_old_worker_cannot_clear_new_turn_abort():
    conn = _make_conn(["不能复活"], stale_abort=True)
    conn.sentence_id = "new-turn"
    assert conn.chat("旧问题", current_sentence_id="old-turn") is True
    assert conn.client_abort is True
    assert conn.sentence_id == "new-turn"
    assert conn.tts.tts_text_queue.empty()


def test_audio_entry_assigns_turn_before_submitting_worker(monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock, Mock
    from core.handle import receiveAudioHandle

    conn = _make_conn(["新回答"], stale_abort=True)
    conn.need_bind = False
    conn.max_output_size = 0
    conn.client_is_speaking = False
    conn.executor = SimpleNamespace(submit=Mock())
    monkeypatch.setattr(receiveAudioHandle, "handle_user_intent", AsyncMock(return_value=False))
    monkeypatch.setattr(receiveAudioHandle, "send_stt_message", AsyncMock())
    asyncio.run(receiveAudioHandle.startToChat(conn, "新问题"))
    args, kwargs = conn.executor.submit.call_args
    assert kwargs["current_sentence_id"] == conn.sentence_id
    assert conn.client_abort is False
    args[0](args[1], **kwargs)
    assert _sent_texts(conn) == ["新回答"]


def test_recursive_chat_keeps_original_turn():
    conn = _make_conn(["不能回答"])
    conn.sentence_id = "new-turn"
    assert conn.chat(None, depth=1, current_sentence_id="old-turn") is True
    assert conn.sentence_id == "new-turn"
    assert conn.tts.tts_text_queue.empty()


def test_tool_continuation_passes_original_turn():
    from plugins_func.register import Action, ActionResponse

    conn = _make_conn([])
    conn.sentence_id = "original-turn"
    calls = []
    conn.chat = lambda *args, **kwargs: calls.append((args, kwargs))
    conn._handle_function_result(
        [(ActionResponse(action=Action.REQLLM, result="tool result"),
          {"id": "tool-id", "name": "tool", "arguments": "{}"})],
        depth=0, current_sentence_id="original-turn",
    )
    # rebase 后递归调用同时下传声纹快照与原始轮次
    assert calls == [(
        (None,),
        {"depth": 1, "speaker": None, "current_sentence_id": "original-turn"},
    )]


def test_stale_stream_error_is_silent():
    conn = _make_conn([])

    def response(*args, **kwargs):
        conn.sentence_id = "new-turn"
        raise RuntimeError("old stream failed")
        yield

    conn.llm.response = response
    assert conn.chat("旧问题", current_sentence_id="turn-1") is True
    assert len(list(conn.tts.tts_text_queue.queue)) == 1
    assert _sent_texts(conn) == []


def test_cancelled_tool_call_is_not_dispatched():
    conn = _make_conn([])
    conn.intent_type = "function_call"
    conn.func_handler = SimpleNamespace(get_functions=lambda: [])

    def response(*args, **kwargs):
        yield '<tool_call>{"name":"dangerous","arguments":{}}', None
        conn.client_abort = True
        yield "", None

    conn.llm.response_with_functions = response
    assert conn.chat("调用工具", current_sentence_id="turn-1") is True
    assert not conn.tts.stored_text


def test_cancel_callback_can_end_stream_without_yielding():
    conn = _make_conn([])
    conn.llm.supports_cancel_check = True
    closed = []

    def response(*args, cancel_check):
        conn.sentence_id = "new-turn"
        assert cancel_check()
        closed.append(True)
        return
        yield

    conn.llm.response = response
    assert conn.chat("旧问题", current_sentence_id="turn-1") is True
    assert closed == [True]
    assert len(list(conn.tts.tts_text_queue.queue)) == 1


# ---------------------------------------------------------------------------
# abort 轮次归属回归：迟到的上一轮 abort 不得误杀新一轮
# ---------------------------------------------------------------------------


def _abort_conn(sentence_id, playing_turn, **kw):
    """构造 handleAbortMessage 所需的最小连接对象。"""
    conn = SimpleNamespace(
        sentence_id=sentence_id,
        client_abort=False,
        client_is_speaking=True,
        close_after_chat=True,
        session_id="sess",
        audio_flow_control={"sentence_id": playing_turn} if playing_turn else {},
        websocket=SimpleNamespace(send=AsyncMock()),
        clear_queues=lambda: setattr(conn, "_queues_cleared", True),
        clearSpeakStatus=lambda: setattr(conn, "client_is_speaking", False),
        logger=SimpleNamespace(
            bind=lambda **kw_: SimpleNamespace(
                info=lambda *a: None,
                debug=lambda *a: None,
                error=lambda *a: None,
            )
        ),
    )
    for k, v in kw.items():
        setattr(conn, k, v)
    return conn


def test_abort_during_own_turn_still_interrupts():
    """播报轮次 == 当前轮次：本轮真实打断必须即时生效。"""
    conn = _abort_conn(sentence_id="turn-A", playing_turn="turn-A")
    asyncio.run(handleAbortMessage(conn))

    assert conn.client_abort is True
    assert getattr(conn, "_queues_cleared", False) is True
    assert conn.client_is_speaking is False
    assert conn.close_after_chat is False
    conn.websocket.send.assert_awaited_once()


def test_late_abort_of_previous_turn_is_dropped():
    """上一轮 abort 迟到：播报轮次已不是当前轮次，必须丢弃。"""
    conn = _abort_conn(sentence_id="turn-B", playing_turn="turn-A")
    asyncio.run(handleAbortMessage(conn))

    assert conn.client_abort is False, "迟到的上一轮 abort 不得误杀新一轮"
    assert not getattr(conn, "_queues_cleared", False), "不应清空新一轮的队列"
    conn.websocket.send.assert_not_awaited()


def test_abort_before_any_audio_is_kept():
    """还没发过音频（无 audio_flow_control）时无法判断归属，按原行为处理。

    宁可多打断一次，也不能吞掉真实打断。
    """
    conn = _abort_conn(sentence_id="turn-A", playing_turn=None)
    asyncio.run(handleAbortMessage(conn))

    assert conn.client_abort is True


def test_missing_flow_control_key_is_kept():
    """audio_flow_control 存在但缺 sentence_id 键 → 保守放行，不抛异常。"""
    conn = _abort_conn(sentence_id="turn-A", playing_turn=None)
    conn.audio_flow_control = {"packet_count": 5}
    asyncio.run(handleAbortMessage(conn))

    assert conn.client_abort is True


def test_missing_flow_control_attr_is_kept():
    """连接对象完全没有 audio_flow_control 属性 → 保守放行，不抛异常。"""
    conn = _abort_conn(sentence_id="turn-A", playing_turn=None)
    del conn.audio_flow_control
    asyncio.run(handleAbortMessage(conn))

    assert conn.client_abort is True


def test_server_side_aec_abort_is_never_dropped():
    """服务端自发打断基于当前状态触发，不存在迟到问题，不得被残留判定吞掉。

    吞掉会导致告别语场景 close_after_chat 保持 True，播到 LAST 时误关连接。
    """
    conn = _abort_conn(sentence_id="turn-B", playing_turn="turn-A", close_after_chat=True)
    asyncio.run(handleAbortMessage(conn, from_device=False))

    assert conn.client_abort is True, "服务端自发打断不得被残留判定吞掉"
    assert conn.close_after_chat is False, "必须复位，否则播到 LAST 会误关连接"


def test_wakeup_goodbye_is_not_closed_by_swallowed_abort():
    """告别语首包未发出时用户说话，连接不能被误关。

    no_voice_close_connect 置 close_after_chat=True 后播告别语，首包发出前
    audio_flow_control 仍是上一轮，此时服务端自发 abort 必须生效。
    """
    conn = _abort_conn(sentence_id="turn-goodbye", playing_turn="turn-old",
                       close_after_chat=True)
    asyncio.run(handleAbortMessage(conn, from_device=False))

    assert conn.close_after_chat is False, "告别语被打断后不应再关连接"


def _chat_abort_conn(chunks, sentence_id, playing_turn):
    """构造能跑真实 chat() 的连接对象。"""
    conn = ConnectionHandler.__new__(ConnectionHandler)
    conn.logger = _FakeLogger()
    conn.tts = SimpleNamespace(
        tts_text_queue=queue.Queue(), stored_text={},
        store_tts_text=lambda sid, text: None,
    )
    conn.dialogue = Dialogue()
    conn.dialogue.put(Message(role="system", content="你是小智。"))
    conn.config = {}
    conn.session_id = "sess"
    conn.sentence_id = sentence_id
    conn.client_abort = False
    conn.intent_type = "intent_llm"
    conn.memory = None
    conn.features = {"emoji": False}
    conn.current_speaker = None
    conn.system_introduced_speakers = set()
    conn.audio_flow_control = {"sentence_id": playing_turn}
    conn.websocket = SimpleNamespace(send=AsyncMock())
    conn.clear_queues = lambda: None
    conn.clearSpeakStatus = lambda: None

    class _LLM:
        def __init__(self, c, items):
            self.conn, self.items, self.closed = c, items, []

        def response(self, session_id, dialogue, **kw):
            try:
                for chunk in self.items:
                    yield chunk
            finally:
                self.closed.append(True)

    conn.llm = _LLM(conn, chunks)
    return conn


def test_stale_abort_dropped_but_old_task_still_exits():
    """残留 abort 被丢弃后，旧轮次的 chat 任务仍必须因轮次失配退出。

    cancelled() 的轮次失配判据与 client_abort 无关，丢弃 abort 不会让旧任务复活。
    """
    conn = _chat_abort_conn(["A1。", "A2。"], sentence_id="turn-B", playing_turn="turn-A")

    # A 轮任务带着自己的旧轮次启动，conn.sentence_id 已是 B
    result = ConnectionHandler.chat(conn, "A的问题", depth=0,
                                    current_sentence_id="turn-A")

    assert result is True
    # 丢弃 abort 后 client_abort 保持 False
    asyncio.run(handleAbortMessage(conn, from_device=True))
    assert conn.client_abort is False

    # 关键：A 轮不得写 assistant 历史、不得投递 TEXT
    sent = []
    while not conn.tts.tts_text_queue.empty():
        item = conn.tts.tts_text_queue.get_nowait()
        if getattr(item, "content_detail", None):
            sent.append(item.content_detail)
    assert sent == [], f"过期轮次不得投递文本，实际 {sent}"
    assert all(m["role"] != "assistant"
               for m in conn.dialogue.get_llm_dialogue()), "过期轮次不得写历史"
    # chat 在入口 cancelled() 就 return，LLM 流从未创建 —— 这是更强的保证
    assert conn.llm.closed == [], "入口即判废，不应建立 LLM 流"


def test_stale_task_exits_even_if_abort_was_dropped_mid_stream():
    """换轮发生在流式中途：丢弃残留 abort 不会让已跑的旧任务继续输出。"""
    conn = _chat_abort_conn(["A1。", "A2。", "A3。"], sentence_id="turn-A",
                            playing_turn="turn-A")

    class _SwitchLLM:
        def __init__(self, c, items):
            self.conn, self.items, self.closed = c, items, []

        def response(self, session_id, dialogue, **kw):
            try:
                for i, chunk in enumerate(self.items):
                    yield chunk
                    if i == 0:
                        # 第一片后换轮，模拟 B 提交
                        self.conn.sentence_id = "turn-B"
            finally:
                self.closed.append(True)

    conn.llm = _SwitchLLM(conn, ["A1。", "A2。", "A3。"])
    ConnectionHandler.chat(conn, "A的问题", depth=0, current_sentence_id="turn-A")

    sent = []
    while not conn.tts.tts_text_queue.empty():
        item = conn.tts.tts_text_queue.get_nowait()
        if getattr(item, "content_detail", None):
            sent.append(item.content_detail)
    assert sent == ["A1。"], f"换轮后必须停止，实际 {sent}"
    assert all(m["role"] != "assistant"
               for m in conn.dialogue.get_llm_dialogue()), "不得写历史"
    assert conn.llm.closed == [True], "生成器必须关闭"

    # 此时 abort 迟到（playing_turn=A, sentence_id=B）→ 丢弃
    asyncio.run(handleAbortMessage(conn, from_device=True))
    assert conn.client_abort is False


def test_known_residual_window_after_first_audio_packet():
    """残留窗口：A 的 abort 迟到到 B 首包音频已发出之后 → flow_control 已重置为 B，
    无法区分，判为真打断。锁定当前行为，防止误以为窗口已完全关闭。"""
    conn = _abort_conn(sentence_id="turn-B", playing_turn="turn-B")
    asyncio.run(handleAbortMessage(conn, from_device=True))

    # 当前实现：无法识别为残留，会打断 B
    assert conn.client_abort is True


def test_recursive_chat_without_turn_id_is_rejected():
    """depth>0 且未传 current_sentence_id：拒绝执行，不认领共享轮次。"""
    conn = _make_conn(["第一句。"])
    assert conn.chat("旧问题", depth=1) is None
