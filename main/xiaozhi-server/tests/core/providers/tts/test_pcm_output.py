"""TTS 出帧：PCM 分帧器语义，编码器跟随 hello 协商结果"""

import asyncio
from types import SimpleNamespace

import pytest

from core.providers.tts.base import TTSProviderBase
from core.utils.opus_encoder_utils import OpusEncoderUtils
from core.utils.pcm_encoder_utils import PcmFrameEncoder


class _StubTTS(TTSProviderBase):
    """只保留编码器相关逻辑，不碰网络与线程"""

    def __init__(self):
        super().__init__({"output_dir": "."}, False)
        self.voice = "stub"

    async def text_to_speak(self, text, output_file):  # pragma: no cover
        return b""

    def tts_text_priority_thread(self):  # pragma: no cover
        pass

    def _audio_play_priority_thread(self):  # pragma: no cover
        pass


def _open(tts, **conn_attrs):
    conn = SimpleNamespace(**conn_attrs)
    asyncio.run(tts.open_audio_channels(conn))
    return conn


@pytest.mark.parametrize(
    "kwargs",
    [
        {"sample_rate": 0},  # frame_bytes <= 0 会让分帧的 while 永不前进
        {"sample_rate": 24000, "frame_size_ms": 0},
        {"sample_rate": 24000, "channels": 0},
    ],
)
def test_invalid_frame_params_raise(kwargs):
    with pytest.raises(ValueError):
        PcmFrameEncoder(**kwargs)


def test_framing_is_fixed_60ms():
    encoder = PcmFrameEncoder(sample_rate=24000)
    assert encoder.frame_bytes == 2880

    frames = []
    encoder.encode_pcm_to_opus_stream(b"\x01\x02" * 2880, callback=frames.append)
    assert [len(f) for f in frames] == [2880, 2880]

    # 不足一帧的残量留在 buffer，不提前下发；句尾补静音下发
    frames.clear()
    encoder.encode_pcm_to_opus_stream(b"\x03\x04" * 100, callback=frames.append)
    assert frames == []
    assert len(encoder.buffer) == 200

    encoder.encode_pcm_to_opus_stream(b"", end_of_stream=True, callback=frames.append)
    assert len(frames) == 1
    assert frames[0][:200] == b"\x03\x04" * 100
    assert frames[0][200:] == b"\x00" * (2880 - 200)

    # reset_state / close 只清残量，可重复调用
    encoder.encode_pcm_to_opus_stream(b"\x05\x06" * 100)
    encoder.reset_state()
    encoder.close()
    assert encoder.buffer == bytearray()


def test_encoder_switches_with_format():
    """open_audio_channels 早于 hello：格式切换后重建，采样率始终取 conn.sample_rate"""
    tts = _StubTTS()
    conn = _open(tts, audio_format="opus", sample_rate=24000)
    assert isinstance(tts.opus_encoder, OpusEncoderUtils)

    # 格式未变：不重建
    before = tts.opus_encoder
    tts.ensure_encoder()
    assert tts.opus_encoder is before

    # 切到 PCM：换成直通分帧器
    conn.audio_format = "pcm"
    tts.ensure_encoder()
    assert isinstance(tts.opus_encoder, PcmFrameEncoder)
    assert tts.opus_encoder.frame_bytes == 2880

    # 切回 opus：仍按配置采样率重建
    conn.audio_format = "opus"
    tts.ensure_encoder()
    assert isinstance(tts.opus_encoder, OpusEncoderUtils)
    assert tts.opus_encoder.sample_rate == 24000


def test_encoder_rate_follows_conn():
    """采样率只有一个来源：conn.sample_rate（配置值）"""
    tts = _StubTTS()
    _open(tts, audio_format="pcm", sample_rate=16000)
    assert tts.opus_encoder.sample_rate == 16000
    assert tts.opus_encoder.frame_bytes == 1920


def test_encoder_exists_right_after_open():
    """火山/阿里/讯飞双流在自己的线程里直接引用 self.opus_encoder"""
    tts = _StubTTS()
    _open(tts, audio_format="pcm", sample_rate=24000)
    assert tts.opus_encoder is not None
