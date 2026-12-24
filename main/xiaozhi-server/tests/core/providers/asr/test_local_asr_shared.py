"""本地 ASR 的共享实例行为：stdout 抓取、fun_local 并发、sherpa 解码不占事件循环。

都用桩模型，不加载真实权重。
"""
import asyncio
import sys
import threading
import time
import types
from types import SimpleNamespace

import pytest

from core.providers.asr import utils as asr_utils
from core.providers.asr.utils import CaptureOutput


def _ensure_modelscope_stub():
    """测试环境没装 modelscope 时给个空实现，只为让 provider 模块能导入。"""
    try:
        import modelscope.hub.file_download  # noqa: F401
    except Exception:
        modelscope = types.ModuleType("modelscope")
        hub = types.ModuleType("modelscope.hub")
        file_download = types.ModuleType("modelscope.hub.file_download")
        file_download.model_file_download = lambda **kwargs: None
        modelscope.hub = hub
        hub.file_download = file_download
        sys.modules["modelscope"] = modelscope
        sys.modules["modelscope.hub"] = hub
        sys.modules["modelscope.hub.file_download"] = file_download


_ensure_modelscope_stub()

from core.providers.asr import executor as asr_executor  # noqa: E402
from core.providers.asr import fun_local  # noqa: E402
from core.providers.asr import sherpa_onnx_local as sherpa  # noqa: E402


# ---------------------------------------------------------------- CaptureOutput


def test_capture_is_per_thread():
    """两个线程各自抓取：互不阻塞，输出不串"""
    real_stdout = sys.stdout
    barrier = threading.Barrier(2)
    outputs = {}

    def worker(name):
        with CaptureOutput() as cap:
            print(f"{name}-head")
            # 串行会让栅栏超时
            barrier.wait(timeout=5)
            print(f"{name}-tail")
        outputs[name] = cap.output

    threads = [
        threading.Thread(target=worker, args=(n,), daemon=True) for n in ("a", "b")
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5)
        assert not t.is_alive(), "线程卡在 CaptureOutput 上"

    assert sys.stdout is real_stdout, "sys.stdout 未恢复成进入前的对象"
    assert not getattr(sys.stdout, "closed", False), "sys.stdout 指向了已关闭的流"
    assert "a-head" in outputs["a"] and "b-tail" not in outputs["a"]
    assert "b-head" in outputs["b"] and "a-tail" not in outputs["b"]
    print("after-capture")  # 未还原会抛 ValueError


def test_capture_restores_stdout_on_exception():
    """with 体内抛异常也要还原 stdout，否则后续构建全卡死。"""
    real_stdout = sys.stdout
    with pytest.raises(RuntimeError):
        with CaptureOutput():
            print("boom")
            raise RuntimeError("桩：构建失败")

    assert sys.stdout is real_stdout
    print("after-exception")


def test_nested_capture_collects_into_innermost():
    """同线程嵌套：内层只拿自己的输出，外层仍能看到全部"""
    real_stdout = sys.stdout
    with CaptureOutput() as outer:
        print("outer-1")
        with CaptureOutput() as inner:
            print("inner")
        print("outer-2")

    assert "inner" in inner.output and "outer-1" not in inner.output
    assert "inner" in outer.output and "outer-1" in outer.output
    assert sys.stdout is real_stdout


def test_capture_logs_under_caller_tag(monkeypatch):
    """构建输出要记在调用方模块名下，按 tag 过滤日志才看得到。"""
    tags = []

    class _Recorder:
        def bind(self, **kwargs):
            tags.append(kwargs.get("tag"))
            return self

        def info(self, _msg):
            return None

    monkeypatch.setattr(asr_utils, "logger", _Recorder())

    with CaptureOutput("core.providers.asr.fun_local"):
        print("build noise")

    assert tags == ["core.providers.asr.fun_local"]


# ------------------------------------------------------------------- fun_local


class _StubModel:
    def __init__(self, delay=0.2, fail_times=0, barrier_size=None):
        self.delay = delay
        self.fail_times = fail_times
        self.calls = 0
        self.active = 0
        self.max_active = 0
        self._lock = threading.Lock()
        # 用栅栏而非总耗时：串行会超时
        self._barrier = threading.Barrier(barrier_size) if barrier_size else None

    def generate(self, **kwargs):
        with self._lock:
            self.calls += 1
            failing = self.fail_times > 0
            if failing:
                self.fail_times -= 1
        if failing:
            raise OSError("桩：模拟读取失败")
        with self._lock:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        try:
            if self._barrier is not None:
                self._barrier.wait(timeout=5)
            else:
                time.sleep(self.delay)
        finally:
            with self._lock:
                self.active -= 1
        return [{"text": "你好"}]


def _make_fun_provider(delay=0.2, fail_times=0, barrier_size=None):
    provider = fun_local.ASRProvider.__new__(fun_local.ASRProvider)
    provider.model = _StubModel(delay, fail_times, barrier_size)
    provider.language = "auto"
    return provider


def _artifacts(cls):
    return cls.AudioArtifacts(
        pcm_frames=[b"\x00" * 320],
        pcm_bytes=b"\x00" * 320,
        file_path=None,
        temp_path=None,
    )


async def test_shared_instance_inference_runs_concurrently():
    """共享实例不加串行化：CPU 池内有几路就应同时进推理，而不是排队"""
    concurrency = min(5, asr_executor.CPU_MAX_WORKERS)
    if concurrency < 2:
        pytest.skip("CPU 池只有 1 个线程，无法验证并发")

    provider = _make_fun_provider(barrier_size=concurrency)
    artifacts = _artifacts(fun_local.ASRProvider)

    results = await asyncio.gather(
        *[
            provider.speech_to_text(None, f"session-{i}", artifacts)
            for i in range(concurrency)
        ]
    )

    assert provider.model.calls == concurrency
    assert provider.model.max_active == concurrency, "推理被串行化了（并发未达 CPU 池上限）"
    assert not provider.model._barrier.broken
    assert all(text["content"] == "你好" for text, _ in results)


async def test_retry_awaits_asyncio_sleep(monkeypatch):
    """重试等待必须走 asyncio.sleep（conftest 已把它换成空实现，只能观察调用）"""
    delays = []

    async def _spy_sleep(seconds):
        delays.append(seconds)

    monkeypatch.setattr(fun_local.asyncio, "sleep", _spy_sleep)

    provider = _make_fun_provider(delay=0, fail_times=1)
    text, _ = await provider.speech_to_text(None, "session-0", _artifacts(fun_local.ASRProvider))

    assert provider.model.calls == 2, "一次失败后应重试一次"
    assert text["content"] == "你好"
    assert delays == [fun_local.RETRY_DELAY], "重试间隔没有走 asyncio.sleep"


# ------------------------------------------------------------ sherpa_onnx_local


def _make_sherpa_provider(decode_delay=0.3, text="你好"):
    provider = sherpa.ASRProvider.__new__(sherpa.ASRProvider)

    def _slow_decode(file_path: str) -> str:
        time.sleep(decode_delay)
        return text

    provider._decode = _slow_decode
    return provider


def test_decode_does_not_block_event_loop():
    # 解码 0.6s、定时器 0.1s：阻塞式实现下定时器要到 0.6s 才触发，留足慢拍余量
    provider = _make_sherpa_provider(decode_delay=0.6)
    artifacts = SimpleNamespace(file_path="tmp/fake.wav")

    async def run():
        loop = asyncio.get_running_loop()
        fired = []
        t0 = time.monotonic()
        # conftest 把 asyncio.sleep 换成了空实现，用定时器观察事件循环
        timer = loop.call_later(0.1, lambda: fired.append(time.monotonic() - t0))
        try:
            result = await provider.speech_to_text(None, "session-0", artifacts)
        finally:
            timer.cancel()
        return result, fired

    (text, file_path), fired = asyncio.run(run())

    assert text == "你好"
    assert file_path == "tmp/fake.wav"
    assert fired, "0.1s 定时器在解码结束前没触发，事件循环被解码占住了"
    assert fired[0] < 0.4, f"解码阻塞事件循环，定时器 {fired[0]:.2f}s 才触发"


def test_decode_error_returns_empty_text():
    provider = sherpa.ASRProvider.__new__(sherpa.ASRProvider)

    def _boom(file_path: str) -> str:
        raise OSError("桩：读文件失败")

    provider._decode = _boom
    artifacts = SimpleNamespace(file_path="tmp/fake.wav")

    text, file_path = asyncio.run(provider.speech_to_text(None, "session-0", artifacts))
    assert text == ""
    assert file_path == "tmp/fake.wav"
