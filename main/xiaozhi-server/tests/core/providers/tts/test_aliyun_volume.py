"""阿里云原生 volume 取值为 0 到 100，ttsVolume 则是相对调整百分比。"""

import pytest

from core.providers.tts import aliyun, aliyun_stream


@pytest.mark.parametrize(
    "provider_cls", [aliyun.TTSProvider, aliyun_stream.TTSProvider], ids=["rest", "stream"]
)
@pytest.mark.parametrize(
    "config, expected",
    [
        ({"volume": 0}, 0),
        ({"volume": "0"}, 0),
        ({"volume": 100}, 100),
        ({}, 50),
        ({"volume": None}, 50),
        ({"volume": ""}, 50),
        ({"volume": 0, "ttsVolume": 0}, 50),
        ({"volume": 100, "ttsVolume": -100}, 0),
    ],
)
def test_aliyun_volume(provider_cls, config, expected):
    provider = provider_cls(config, delete_audio_file=True)
    assert provider.volume == expected
