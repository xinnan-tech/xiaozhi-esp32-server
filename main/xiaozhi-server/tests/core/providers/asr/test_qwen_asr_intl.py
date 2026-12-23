"""Tests for the qwen_asr_intl ASR provider (extension).

Covers the request body it builds and the way it parses the native
multimodal response — without any network call (the httpx client is stubbed).
"""
import asyncio
import base64
from types import SimpleNamespace

import pytest

from core.providers.asr.qwen_asr_intl import ASRProvider


def _make_provider(tmp_path, **overrides):
    cfg = {
        "api_key": "k",
        "model_name": "qwen-audio-3.0-asr-flash",
        "base_url": "https://workspace.example.com/api/v1",
        "language": "pt",
        "sample_rate": 16000,
        "output_dir": str(tmp_path),
    }
    cfg.update(overrides)
    return ASRProvider(cfg, delete_audio_file=False)


def test_requires_api_key(tmp_path):
    with pytest.raises(ValueError):
        ASRProvider({"output_dir": str(tmp_path)}, delete_audio_file=False)


def test_language_hints_accepts_string_and_list(tmp_path):
    assert _make_provider(tmp_path, language="pt").language_hints == ["pt"]
    assert _make_provider(tmp_path, language=["pt", "en"]).language_hints == ["pt", "en"]
    assert _make_provider(tmp_path, language=None).language_hints is None


def test_region_international_sets_intl_base_url(tmp_path):
    p = ASRProvider(
        {"api_key": "k", "region": "international", "output_dir": str(tmp_path)},
        delete_audio_file=False,
    )
    assert p.base_url == "https://dashscope-intl.aliyuncs.com/api/v1"


def test_speech_to_text_builds_native_body_and_parses_sentence(tmp_path, monkeypatch):
    p = _make_provider(tmp_path)
    audio = tmp_path / "clip.wav"
    audio.write_bytes(b"RIFFxxxxWAVE")
    captured = {}

    class _Resp:
        status_code = 200

        def json(self):
            return {"output": {"sentence": {"text": "olá mundo"}}}

    class _Client:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, url, headers=None, json=None):
            captured["url"] = url
            captured["headers"] = headers
            captured["json"] = json
            return _Resp()

    import core.providers.asr.qwen_asr_intl as mod

    monkeypatch.setattr(mod.httpx, "AsyncClient", _Client)

    artifacts = SimpleNamespace(temp_path=str(audio), file_path=str(audio))
    text, fp = asyncio.run(p.speech_to_text([], "sess", artifacts=artifacts))

    assert text == "olá mundo"
    assert fp == str(audio)
    # endpoint and auth
    assert captured["url"].endswith("/services/aigc/multimodal-generation/generation")
    assert captured["headers"]["Authorization"] == "Bearer k"
    # body shape: native input.messages with input_audio base64 data URI
    body = captured["json"]
    assert body["model"] == "qwen-audio-3.0-asr-flash"
    content = body["input"]["messages"][0]["content"][0]
    assert content["type"] == "input_audio"
    expected_b64 = base64.b64encode(audio.read_bytes()).decode()
    assert content["input_audio"]["data"] == f"data:audio/wav;base64,{expected_b64}"
    # parameters: format required, language_hints + sample_rate
    assert body["parameters"]["format"] == "wav"
    assert body["parameters"]["sample_rate"] == 16000
    assert body["parameters"]["language_hints"] == ["pt"]


def test_speech_to_text_non_200_returns_empty(tmp_path, monkeypatch):
    p = _make_provider(tmp_path)
    audio = tmp_path / "clip.mp3"
    audio.write_bytes(b"\x00\x01")

    class _Resp:
        status_code = 502
        text = "bad gateway"

    class _Client:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def post(self, *a, **kw):
            return _Resp()

    import core.providers.asr.qwen_asr_intl as mod

    monkeypatch.setattr(mod.httpx, "AsyncClient", _Client)
    artifacts = SimpleNamespace(temp_path=str(audio), file_path=str(audio))
    text, fp = asyncio.run(p.speech_to_text([], "sess", artifacts=artifacts))
    assert text == ""
    assert fp == str(audio)


def test_speech_to_text_no_artifacts_returns_empty(tmp_path):
    p = _make_provider(tmp_path)
    text, fp = asyncio.run(p.speech_to_text([], "sess", artifacts=None))
    assert text == ""
    assert fp is None
