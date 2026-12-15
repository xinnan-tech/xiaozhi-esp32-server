"""ASR 上行音频的缓冲与预卷裁剪：未就绪时不丢开头、不无限堆积，预卷按字节而非帧数。"""
import asyncio
import queue
import threading
import time

from core.connection import ConnectionHandler, PENDING_AUDIO_MAX_BYTES
from core.providers.asr.dto.dto import InterfaceType
from core.utils.util import tail_bytes


def _conn():
    conn = ConnectionHandler.__new__(ConnectionHandler)
    conn.asr_audio_queue = queue.Queue()
    conn._asr_ready = False
    conn._pending_audio_bytes = 0
    conn._pending_audio_lock = threading.Lock()
    return conn


def test_frames_are_kept_before_ready():
    """初始化期间收到的帧要留在队列里，等消费线程启动后处理"""
    conn = _conn()
    frames = [b"\x01" * 1920 for _ in range(10)]
    for frame in frames:
        conn._enqueue_audio_frame(frame)
    assert conn.asr_audio_queue.qsize() == 10
    assert conn._pending_audio_bytes == 10 * 1920


def test_oldest_frames_dropped_over_limit():
    """超过上限时丢最旧的帧：总量不超上限，且最新的帧还在"""
    conn = _conn()
    total = PENDING_AUDIO_MAX_BYTES // 1920 + 40
    for i in range(total):
        conn._enqueue_audio_frame(bytes([i % 256]) * 1920)

    assert conn.asr_audio_queue.qsize() <= PENDING_AUDIO_MAX_BYTES // 1920
    assert conn._pending_audio_bytes <= PENDING_AUDIO_MAX_BYTES

    tail = []
    while not conn.asr_audio_queue.empty():
        tail.append(conn.asr_audio_queue.get_nowait())
    assert tail[-1] == bytes([(total - 1) % 256]) * 1920


def test_no_limit_after_ready():
    """就绪后不再设上限，正常路径不受影响"""
    conn = _conn()
    conn._mark_asr_ready()
    frame = b"\x03" * 1920
    total = PENDING_AUDIO_MAX_BYTES // 1920 + 100
    for _ in range(total):
        conn._enqueue_audio_frame(frame)
    assert conn.asr_audio_queue.qsize() == total
    assert conn._pending_audio_bytes == 0


def test_mark_ready_resets_counter():
    conn = _conn()
    conn._enqueue_audio_frame(b"\x04" * 1920)
    conn._mark_asr_ready()
    assert conn._asr_ready is True
    assert conn._pending_audio_bytes == 0
    # 已入队的帧不被清掉，交给消费线程
    assert conn.asr_audio_queue.qsize() == 1


def test_empty_queue_does_not_loop():
    """上限小于单帧时，队列空也要能退出"""
    conn = _conn()
    big = b"\x05" * (PENDING_AUDIO_MAX_BYTES + 1024)
    conn._enqueue_audio_frame(big)
    assert conn.asr_audio_queue.qsize() == 1


def test_discard_queued_audio_clears_buffer():
    """新一轮拾音开始时清掉唤醒前的残留帧"""
    conn = _conn()
    for _ in range(5):
        conn._enqueue_audio_frame(b"\x06" * 1920)
    conn.discard_queued_audio()
    assert conn.asr_audio_queue.empty()
    assert conn._pending_audio_bytes == 0


class _StubLogger:
    def bind(self, **kwargs):
        return self

    def warning(self, *args, **kwargs):
        pass

    def debug(self, *args, **kwargs):
        pass


class _LoopThread:
    """模拟消费线程：事件循环跑在独立线程里。"""

    def __init__(self):
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(timeout=2)
        self.loop.close()


def _conn_with_asr(interface_type=InterfaceType.LOCAL):
    conn = _conn()
    conn._pending_voice_stop = False
    conn.asr_audio = []
    conn.vad = object()  # 默认 VAD 可用
    conn.logger = _StubLogger()
    conn.reset_audio_states = lambda: conn.asr_audio.clear()
    conn.asr = _FakeASR(interface_type)
    return conn


class _FakeASR:
    def __init__(self, interface_type):
        self.interface_type = interface_type
        self.stopped = []
        self.stop_requests = 0
        self.done = threading.Event()

    async def handle_voice_stop(self, conn, audio):
        self.stopped.append(list(audio))
        self.done.set()

    async def _send_stop_request(self):
        self.stop_requests += 1
        self.done.set()


def test_pending_stop_flushed_after_buffer_drained():
    """未就绪时收到的 stop 在缓冲排空后补一次识别"""
    rt = _LoopThread()
    try:
        conn = _conn_with_asr()
        conn.loop = rt.loop
        frames = [b"\x08" * 1920 for _ in range(3)]
        conn.asr_audio.extend(frames)

        conn.mark_pending_voice_stop()
        conn.flush_pending_voice_stop()

        assert conn.asr.done.wait(2)
        assert conn.asr.stopped == [frames]
        assert conn._pending_voice_stop is False
        assert conn.asr_audio == []
    finally:
        rt.close()


def test_pending_stop_waits_for_non_empty_queue():
    """缓冲里还有帧时不能提前识别，否则会漏掉尾部语音"""
    conn = _conn_with_asr()
    conn.loop = None
    conn._enqueue_audio_frame(b"\x09" * 1920)

    conn.mark_pending_voice_stop()
    conn.flush_pending_voice_stop()

    assert conn._pending_voice_stop is True
    assert conn.asr.stopped == []


def test_pending_stop_is_single_shot():
    """补识别只做一次，后续帧不再重复触发"""
    rt = _LoopThread()
    try:
        conn = _conn_with_asr()
        conn.loop = rt.loop
        conn.asr_audio.extend([b"\x0a" * 1920])

        conn.mark_pending_voice_stop()
        conn.flush_pending_voice_stop()
        conn.flush_pending_voice_stop()

        assert conn.asr.done.wait(2)
        assert len(conn.asr.stopped) == 1
    finally:
        rt.close()


def test_stream_pending_stop_sends_stop_request():
    """流式接口补发结束请求，不走 handle_voice_stop"""
    rt = _LoopThread()
    try:
        conn = _conn_with_asr(InterfaceType.STREAM)
        conn.loop = rt.loop

        conn.mark_pending_voice_stop()
        conn.flush_pending_voice_stop()

        assert conn.asr.done.wait(2)
        assert conn.asr.stop_requests == 1
        assert conn.asr.stopped == []
    finally:
        rt.close()


def test_discard_clears_pending_stop():
    """新一轮拾音开始时，上一轮的待补 stop 一并丢弃"""
    conn = _conn_with_asr()
    conn.mark_pending_voice_stop()
    conn.discard_queued_audio()
    assert conn._pending_voice_stop is False


def test_consumer_discards_frames_when_vad_missing(monkeypatch):
    """VAD 没加载时整帧丢弃：否则 handleAudioMessage 每帧抛一次 AttributeError"""
    from core.providers.asr import base as asr_base

    processed = []

    async def _fake_handle(conn, message):
        processed.append(message)

    monkeypatch.setattr(asr_base, "handleAudioMessage", _fake_handle)

    rt = _LoopThread()
    conn = _conn_with_asr()
    conn.loop = rt.loop
    conn.stop_event = threading.Event()
    conn.vad = None
    for index in range(3):
        conn.asr_audio_queue.put(bytes([index]) * 1920)

    thread = threading.Thread(
        target=asr_base.ASRProviderBase.asr_text_priority_thread,
        args=(None, conn),
        daemon=True,
    )
    try:
        thread.start()
        deadline = time.monotonic() + 5
        while not conn.asr_audio_queue.empty() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert conn.asr_audio_queue.empty(), "没有 VAD 时帧没有被消费掉"
        assert processed == []
        assert thread.is_alive()
    finally:
        conn.stop_event.set()
        thread.join(timeout=2)
        rt.close()


def test_consumer_thread_survives_flush_error(monkeypatch):
    """补识别抛异常只影响这一轮，消费线程必须继续消费后续帧"""
    from core.providers.asr import base as asr_base

    processed = []
    all_done = threading.Event()

    async def _fake_handle(conn, message):
        processed.append(message)
        if len(processed) >= 3:
            all_done.set()

    monkeypatch.setattr(asr_base, "handleAudioMessage", _fake_handle)

    rt = _LoopThread()
    conn = _conn_with_asr()
    conn.loop = rt.loop
    conn.stop_event = threading.Event()

    attempts = []

    def _boom():
        attempts.append(1)
        raise RuntimeError("桩：补识别失败")

    conn.flush_pending_voice_stop = _boom
    for index in range(3):
        conn.asr_audio_queue.put(bytes([index]) * 1920)

    # 方法只用 conn，不需要真实 provider 实例
    thread = threading.Thread(
        target=asr_base.ASRProviderBase.asr_text_priority_thread,
        args=(None, conn),
        daemon=True,
    )
    try:
        thread.start()
        assert all_done.wait(5), f"帧没被消费完：{len(processed)}/3"
        assert attempts, "flush 没有被调用，用例没覆盖到接线"
        assert thread.is_alive(), "flush 抛异常后消费线程退出了"
    finally:
        conn.stop_event.set()
        thread.join(timeout=2)
        rt.close()


def test_preroll_trims_by_bytes_and_keeps_frame_granularity():
    """上行包长任意：按帧数裁会让预卷时长漂移；裁完仍按 60ms 切帧给流式 ASR"""
    frames = [b"\x01\x02" * 2000 for _ in range(10)]  # 10 包 × 4000B
    kept = tail_bytes(frames)  # 默认 600ms
    assert sum(len(f) for f in kept) == 19200
    assert [len(f) for f in kept] == [1920] * 10

    assert sum(len(f) for f in tail_bytes(frames, preroll_ms=120)) == 3840
    assert tail_bytes([]) == []
    small = [b"\x07\x08" * 10]
    assert tail_bytes(small) == small
