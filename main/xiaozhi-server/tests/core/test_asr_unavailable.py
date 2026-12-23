"""ASR 未就绪（内存不足）时，连接初始化不能中断其余组件。"""
import asyncio
import json

from core import connection as connection_module
from core.connection import ConnectionHandler
from core.providers.asr.dto.dto import InterfaceType


class _Logger:
    def bind(self, **kwargs):
        return self

    def error(self, msg):
        self.error_msg = msg

    def info(self, msg):
        pass

    def debug(self, msg):
        pass

    def warning(self, msg):
        self.warning_msg = msg


class _Tts:
    async def open_audio_channels(self, conn):
        pass


def _conn():
    conn = ConnectionHandler.__new__(ConnectionHandler)
    conn.asr = None
    conn.tts = _Tts()
    conn.need_bind = False
    conn.config = {"selected_module": {}}
    conn.vad = None
    conn._vad = object()
    conn._asr_ready = False
    conn._asr_load_failed = False
    conn.loop = asyncio.new_event_loop()
    for name in (
        "_initialize_memory",
        "_initialize_intent",
        "_init_report_threads",
        "_init_prompt_enhancement",
        "_inject_tool_call_fewshot",
    ):
        setattr(conn, name, lambda n=name: calls.append(n))
    conn._initialize_asr = lambda: None
    conn._initialize_voiceprint = lambda: calls.append("_initialize_voiceprint")
    return conn


calls = []


def test_asr_unavailable_keeps_other_components(monkeypatch):
    """ASR 建不出来时跳过识别相关步骤，记忆/意图/上报照常初始化"""
    calls.clear()
    conn = _conn()
    monkeypatch.setattr(connection_module, "build_module_string", lambda *a: "")
    monkeypatch.setattr(connection_module, "create_connection_logger", lambda *a: _Logger())
    monkeypatch.setattr(
        connection_module.asyncio,
        "run_coroutine_threadsafe",
        lambda coro, loop: coro.close(),
    )

    conn._initialize_components()

    assert conn.asr is None
    assert conn._asr_ready is False
    assert conn._asr_load_failed is True
    assert "ASR 未就绪" in conn.logger.error_msg
    assert "_initialize_voiceprint" not in calls
    assert "_initialize_memory" in calls
    assert "_init_report_threads" in calls
    conn.loop.close()


def test_asr_init_exception_marks_failed(monkeypatch):
    """ASR 构造抛异常（如 type 写错）也按不可用降级，不能让连接静默哑掉"""
    calls.clear()
    conn = _conn()

    def _boom():
        raise ValueError("不支持的ASR类型: fun_locl")

    conn._initialize_asr = _boom
    monkeypatch.setattr(connection_module, "build_module_string", lambda *a: "")
    monkeypatch.setattr(connection_module, "create_connection_logger", lambda *a: _Logger())
    monkeypatch.setattr(
        connection_module.asyncio,
        "run_coroutine_threadsafe",
        lambda coro, loop: coro.close(),
    )

    conn._initialize_components()

    assert conn.asr is None
    assert conn._asr_ready is False
    assert conn._asr_load_failed is True
    assert "ASR 未就绪" in conn.logger.error_msg
    assert "_initialize_memory" in calls
    conn.loop.close()


def test_ready_is_set_after_consumer_channel_opened(monkeypatch):
    """ready 必须在消费线程排上之后置位，否则队列会先按不设上限的方式收帧"""
    order = []

    class _Asr:
        interface_type = InterfaceType.LOCAL

        async def prepare(self):
            pass

        async def open_audio_channels(self, conn):
            pass

    class _Future:
        def result(self, timeout=None):
            return None

    conn = _conn()
    conn._initialize_asr = lambda: _Asr()
    conn._initialize_voiceprint = lambda: order.append("voiceprint")
    conn._mark_asr_ready = lambda: order.append("ready")
    monkeypatch.setattr(connection_module, "build_module_string", lambda *a: "")
    monkeypatch.setattr(connection_module, "create_connection_logger", lambda *a: _Logger())

    def _schedule(coro, loop):
        if "open_audio_channels" in coro.__qualname__:
            order.append("channels")
        coro.close()
        return _Future()

    monkeypatch.setattr(connection_module.asyncio, "run_coroutine_threadsafe", _schedule)

    conn._initialize_components()

    assert order.index("channels") < order.index("ready")
    conn.loop.close()


class _Ws:
    def __init__(self):
        self.sent = []

    async def send(self, payload):
        self.sent.append(json.loads(payload))


def test_notice_asr_unavailable_reaches_device():
    """ASR 不可用时下发一条 assistant 文本，且不触发 tts start/stop（否则手动机型回 Idle 会清屏）"""
    conn = ConnectionHandler.__new__(ConnectionHandler)
    conn.websocket = _Ws()
    conn.session_id = "sid"
    conn.config = {}
    conn.logger = _Logger()
    conn.sentence_id = 0
    conn.client_is_speaking = False
    conn.audio_rate_controller = None

    asyncio.run(conn._notice_asr_unavailable())

    msgs = conn.websocket.sent
    assert len(msgs) == 1
    assert msgs[0]["type"] == "tts"
    assert msgs[0]["state"] == "sentence_start"
    assert "语音识别暂不可用" in msgs[0]["text"]


def _pending_conn(failed):
    """构造一条 ASR 为 None 的连接；failed 区分「已判定失败」与「仍在加载」"""
    conn = ConnectionHandler.__new__(ConnectionHandler)
    conn.websocket = _Ws()
    conn.session_id = "sid"
    conn.config = {}
    conn.logger = _Logger()
    conn.sentence_id = 0
    conn.client_is_speaking = False
    conn.audio_rate_controller = None
    conn.asr = None
    conn._pending_voice_stop = False
    conn._asr_load_failed = failed
    return conn


def test_pending_stop_notice_sent_after_device_idle():
    """按键松手时设备已回 Idle，此时补发的提示才不会被清屏带走"""
    from core.handle.textHandler.listenMessageHandler import ListenTextMessageHandler

    conn = _pending_conn(failed=True)
    asyncio.run(ListenTextMessageHandler().handle(conn, {"state": "stop"}))

    assert conn._pending_voice_stop is True
    msgs = conn.websocket.sent
    assert len(msgs) == 1
    assert msgs[0]["state"] == "sentence_start"
    assert "语音识别暂不可用" in msgs[0]["text"]


def test_loading_asr_keeps_stop_without_notice():
    """仍在加载时只记 pending：稍后识别成功，不能先说「不可用」"""
    from core.handle.textHandler.listenMessageHandler import ListenTextMessageHandler

    conn = _pending_conn(failed=False)
    asyncio.run(ListenTextMessageHandler().handle(conn, {"state": "stop"}))

    assert conn._pending_voice_stop is True
    assert conn.websocket.sent == []
