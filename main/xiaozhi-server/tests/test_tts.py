"""TTS（语音合成）链路测试。

Mock 模式（默认）：从 data/.config.yaml 拿配置构造真实 TTS provider；
所有外部 HTTP/SDK 调用走 conftest 注入的 shim，不发真请求。
Live 模式（``RUN_LIVE_API_TESTS=1``）：调真实 TTS provider。

接口约定（core/providers/tts/base.py）：
    text_to_speak(text, output_file) -> 异步，把合成结果写到 output_file

用例分层：
- 3 个构造测试：只验证 provider 能从配置实例化，不依赖云服务。
- test_tts_text_to_speak_writes_file：走 conftest 的 edge_tts 离线桩，
  验证「文本 → 音频文件」的写盘链路，mock 模式下也必须能跑通。
"""
from __future__ import annotations

import asyncio
import os
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.conftest import (
    get_provider_config,
    get_provider_type,
    get_selected_provider_name,
)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def _build_provider():
    name = get_selected_provider_name("TTS")
    if not name:
        pytest.skip("selected_module.TTS 未设置")
    cfg = get_provider_config("TTS", name)
    if not cfg:
        pytest.skip(f"TTS provider '{name}' 配置缺失")
    ptype = get_provider_type("TTS", name)
    if not ptype:
        pytest.skip(f"TTS '{name}' 的 type 字段缺失")
    from core.utils.tts import create_instance

    return create_instance(ptype, cfg, True)


def test_tts_provider_constructs_from_config() -> None:
    """从 config 应该能实例化出 TTSProviderBase 子类。"""
    provider = _build_provider()
    from core.providers.tts.base import TTSProviderBase

    assert isinstance(provider, TTSProviderBase), (
        f"TTS provider 类型错：{type(provider).__name__}"
    )


def test_tts_provider_exposes_to_tts() -> None:
    """provider 必须实现 to_tts / to_tts_stream 之一。"""
    provider = _build_provider()
    has_sync = hasattr(provider, "to_tts") and callable(provider.to_tts)
    has_stream = hasattr(provider, "to_tts_stream") and callable(
        provider.to_tts_stream
    )
    assert has_sync or has_stream, (
        f"{type(provider).__name__} 缺少 to_tts / to_tts_stream 方法"
    )


def test_tts_provider_has_output_dir() -> None:
    """provider 应有 output_file 属性（合成结果写到哪）。"""
    provider = _build_provider()
    assert hasattr(provider, "output_file"), (
        f"{type(provider).__name__} 缺少 output_file 属性"
    )
    assert isinstance(provider.output_file, str)
    assert provider.output_file, "output_file 不应为空"


def _synthesize(text: str = "测试一下") -> str:
    """跑一次 text_to_speak，返回写出的文件路径（调用方负责删除）。

    参考 performance_tester_tts.py 的实现：
    - mock conn（sample_rate/audio_format/stop_event/client_abort/headers）
      和 opus_encoder（SimpleNamespace 占位即可）
    - generate_filename() 拿输出路径
    - text_to_speak() 异步调云服务，写文件
    - 10s 超时
    """
    provider = _build_provider()

    # 会话型流式 TTS（activate_session）依赖真实长连接，text_to_speak 只发
    # 会话请求、由异步监听任务收流，不走“同步写文件”契约，本测试不适用。
    if getattr(provider, "activate_session", None) is not None:
        pytest.skip(
            f"会话型流式 TTS '{type(provider).__name__}' 需要真实连接，"
            "文件链路测试不适用"
        )

    # 参考 performance_tester_tts.py：部分 provider 内部访问 self.conn.sample_rate 等
    if not hasattr(provider, "conn") or provider.conn is None:
        provider.conn = SimpleNamespace(
            sample_rate=16000,
            audio_format="pcm",
            stop_event=threading.Event(),
            client_abort=False,
            headers={},
            sentence_id="test-sentence",  # huoshan_double_stream 等会话型 TTS 需要
        )
    if not hasattr(provider, "opus_encoder") or provider.opus_encoder is None:
        provider.opus_encoder = SimpleNamespace()

    out_file = provider.generate_filename()

    async def run():
        await asyncio.wait_for(
            provider.text_to_speak(text, out_file),
            timeout=10.0,
        )

    asyncio.run(run())
    return out_file


def _cleanup(path: str) -> None:
    """删掉测试产出的音频文件，避免 tmp/ 目录堆积。"""
    if os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass


def test_tts_text_to_speak_writes_file() -> None:
    """离线链路：文本 → 音频文件必须真的写出内容。

    mock 模式下 edge_tts 被 conftest 换成了专用桩，产出确定性的假音频，
    所以这条用例不依赖网络也不依赖密钥，任何时候都能跑。
    """
    out_file = _synthesize()
    try:
        assert os.path.exists(out_file), f"输出文件不存在：{out_file}"
        assert os.path.getsize(out_file) > 0, f"输出文件为空：{out_file}"
    finally:
        _cleanup(out_file)
