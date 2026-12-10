"""hello 音频协商：只凭 format 是否为 pcm 切出帧方式，采样率/welcome 恒用 config 值"""

import asyncio
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from core.handle.helloHandle import handleHelloMessage


class _FakeLogger:
    def bind(self, **_kwargs):
        return self

    def info(self, *_args, **_kwargs):
        pass

    def warning(self, *_args, **_kwargs):
        pass

    def debug(self, *_args, **_kwargs):
        pass

    def error(self, *_args, **_kwargs):
        pass


class _FakeWebSocket:
    def __init__(self):
        self.sent = []

    async def send(self, payload):
        self.sent.append(payload)


def _make_conn(**overrides):
    conn = type("FakeConn", (), {})()
    conn.logger = _FakeLogger()
    conn.websocket = _FakeWebSocket()
    conn.audio_format = "opus"
    conn.sample_rate = 24000
    conn.tts = None
    conn.welcome_msg = {
        "type": "hello",
        "audio_params": {"format": "opus", "sample_rate": 24000},
    }
    for key, value in overrides.items():
        setattr(conn, key, value)
    return conn


def _hello(conn, audio_params):
    asyncio.run(handleHelloMessage(conn, {"type": "hello", "audio_params": audio_params}))
    return conn


@pytest.mark.parametrize(
    "declared, expected_format, encoder_synced",
    [
        ("pcm", "pcm", True),
        ("PCM", "pcm", True),  # 大小写归一化
        ("opus", "opus", False),
        ("mp3", "opus", False),  # 未知格式不动作，保持默认
        (None, "opus", False),
    ],
)
def test_only_pcm_switches_format_and_syncs_encoder(declared, expected_format, encoder_synced):
    """默认已是 opus（connection.__init__），仅 pcm 需要切换并同步 TTS 编码器"""
    tts = Mock()
    conn = _make_conn(tts=tts)
    _hello(conn, {"format": declared})

    assert conn.audio_format == expected_format
    assert tts.ensure_encoder.called is encoder_synced


def test_config_is_single_source_of_truth():
    """hello 只读 config：pcm 协商回显 format=pcm，采样率恒为 config 值，客户端声明不入状态"""
    conn = _make_conn(sample_rate=24000)
    original_audio_params = conn.welcome_msg["audio_params"]
    _hello(conn, {"format": "pcm", "sample_rate": 48000})

    sent = json.loads(conn.websocket.sent[-1])
    assert sent["audio_params"] == {"format": "pcm", "sample_rate": 24000}
    assert conn.sample_rate == 24000
    # 回显走顶层替换，不污染 welcome_msg 原引用的嵌套对象
    assert original_audio_params == {"format": "opus", "sample_rate": 24000}


def test_opus_welcome_echoes_config_value():
    """opus 场景 welcome 仍回显 config 原值"""
    conn = _make_conn(sample_rate=24000)
    _hello(conn, {"format": "opus", "sample_rate": 48000})

    sent = json.loads(conn.websocket.sent[-1])
    assert sent["audio_params"] == {"format": "opus", "sample_rate": 24000}


def test_consecutive_connections_no_cross_talk():
    """先 pcm 后 opus 两个连接，第二个 welcome 仍回显 config 原值（不串扰）"""
    shared_audio_params = {"format": "opus", "sample_rate": 24000}

    conn1 = _make_conn()
    conn1.welcome_msg = {**conn1.welcome_msg, "audio_params": shared_audio_params}
    _hello(conn1, {"format": "pcm"})
    assert json.loads(conn1.websocket.sent[-1])["audio_params"]["format"] == "pcm"
    # 顶层替换不得污染共享的嵌套对象
    assert shared_audio_params == {"format": "opus", "sample_rate": 24000}

    conn2 = _make_conn()
    conn2.welcome_msg = {**conn2.welcome_msg, "audio_params": shared_audio_params}
    _hello(conn2, {"format": "opus"})
    sent = json.loads(conn2.websocket.sent[-1])
    assert sent["audio_params"] == {"format": "opus", "sample_rate": 24000}


@pytest.mark.parametrize(
    "tts_state, expect_sync",
    [
        (None, False),  # hello 先于组件初始化
        (SimpleNamespace(conn=None, ensure_encoder=Mock()), False),  # tts 已赋值、open 未跑的中间态
        (Mock(), True),  # open_audio_channels 已绑定 conn
    ],
    ids=["no-tts", "unbound-tts", "bound-tts"],
)
def test_encoder_sync_requires_bound_tts(tts_state, expect_sync):
    """中间态跳过，由 open_audio_channels 按协商格式建编码器"""
    conn = _make_conn(tts=tts_state)
    _hello(conn, {"format": "pcm"})

    assert conn.audio_format == "pcm"
    if tts_state is not None:
        assert tts_state.ensure_encoder.called is expect_sync


def test_missing_audio_params_keeps_default():
    conn = _make_conn()
    _hello(conn, None)

    assert conn.audio_format == "opus"
