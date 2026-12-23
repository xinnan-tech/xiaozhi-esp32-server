"""Tests for the Hermes provider's conversation-id reuse logic.

Covers conversation_mode (device / daily / fixed / unset), the device-id
sanitization, the wants_device_id gate, and that the resolved id lands in the
request body — all without any network call.
"""
import re

from core.providers.llm.hermes.hermes import LLMProvider


def _make(**overrides):
    cfg = {"model_name": "hermes-agent", "base_url": "https://x/v1", "api_key": "k"}
    cfg.update(overrides)
    return LLMProvider(cfg)


def test_unset_mode_returns_none_and_does_not_want_device_id():
    p = _make()
    assert p.conversation_mode == ""
    assert p.wants_device_id is False
    assert p._conversation_id("b4:3a:45:16:2e:b4") is None


def test_daily_mode_uses_date_prefix():
    p = _make(conversation_mode="daily", conversation_prefix="sophia")
    cid = p._conversation_id("ignored")
    assert re.fullmatch(r"sophia-\d{4}-\d{2}-\d{2}", cid)
    assert p.wants_device_id is False  # daily não precisa de device_id


def test_device_mode_sanitizes_device_id():
    p = _make(conversation_mode="device", conversation_prefix="sophia")
    assert p.wants_device_id is True
    assert p._conversation_id("b4:3a:45:16:2e:b4") == "sophia-b4-3a-45-16-2e-b4"


def test_device_mode_without_id_falls_back_to_extra_body_conversation():
    p = _make(
        conversation_mode="device",
        conversation_prefix="sophia",
        extra_body={"conversation": "sophia-fixo"},
    )
    assert p._conversation_id(None) == "sophia-fixo"


def test_device_mode_without_id_and_no_fallback_returns_none():
    p = _make(conversation_mode="device", conversation_prefix="sophia")
    assert p._conversation_id(None) is None


def test_stream_body_includes_resolved_conversation(monkeypatch):
    """The conversation id resolved for device mode must land in the posted body."""
    import queue

    import core.providers.llm.hermes.hermes as mod

    p = _make(conversation_mode="device", conversation_prefix="sophia",
              extra_body={"foo": "bar"})
    captured = {}

    class _Stream:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def raise_for_status(self):
            pass

        def iter_lines(self):
            return iter(["data: [DONE]"])

    def _fake_stream(method, url, json=None, headers=None, timeout=None):
        captured["body"] = json
        return _Stream()

    monkeypatch.setattr(mod.httpx, "stream", _fake_stream)

    out = queue.Queue()
    p._stream_events([{"role": "user", "content": "oi"}], out, device_id="aa:bb")

    body = captured["body"]
    assert body["conversation"] == "sophia-aa-bb"
    assert body["foo"] == "bar"  # extra_body preservado
    assert body["model"] == "hermes-agent"
