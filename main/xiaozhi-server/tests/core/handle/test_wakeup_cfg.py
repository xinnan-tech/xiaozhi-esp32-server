"""Tests for helloHandle._wakeup_cfg: config-driven wake greeting with fallback.

With no `wakeup_words_response` in config, it must return the upstream Chinese
defaults (WAKEUP_CONFIG). With config present, it returns the overrides. The
conn=None path (startup preheat) reads the global config cache.
"""
from types import SimpleNamespace

from core.handle.helloHandle import _wakeup_cfg, WAKEUP_CONFIG


def test_fallback_to_defaults_when_no_config():
    conn = SimpleNamespace(config={})
    assert _wakeup_cfg(conn, "default_text") == WAKEUP_CONFIG["default_text"]
    assert _wakeup_cfg(conn, "responses") == WAKEUP_CONFIG["responses"]
    assert _wakeup_cfg(conn, "refresh_time") == WAKEUP_CONFIG["refresh_time"]
    assert _wakeup_cfg(conn, "audio_file") == WAKEUP_CONFIG["audio_file"]


def test_defaults_are_the_upstream_chinese_values():
    # garante que o fallback preserva o comportamento original do upstream
    assert WAKEUP_CONFIG["default_text"] == "我在这里哦！"
    assert "config/assets/wakeup_words_short.wav" == WAKEUP_CONFIG["audio_file"]
    assert any("在" in r or "您" in r for r in WAKEUP_CONFIG["responses"])


def test_config_overrides_are_used():
    conn = SimpleNamespace(
        config={
            "wakeup_words_response": {
                "default_text": "Estou aqui!",
                "responses": ["Oi", "Pode falar"],
                "refresh_time": 30,
                "audio_file": "config/assets/wakeup_words_short_ptbr.wav",
            }
        }
    )
    assert _wakeup_cfg(conn, "default_text") == "Estou aqui!"
    assert _wakeup_cfg(conn, "responses") == ["Oi", "Pode falar"]
    assert _wakeup_cfg(conn, "refresh_time") == 30
    assert _wakeup_cfg(conn, "audio_file") == "config/assets/wakeup_words_short_ptbr.wav"


def test_empty_or_missing_values_fall_back_per_key():
    # bloco presente mas com chaves vazias/ausentes -> cada chave cai no default
    conn = SimpleNamespace(
        config={"wakeup_words_response": {"default_text": "", "responses": []}}
    )
    assert _wakeup_cfg(conn, "default_text") == WAKEUP_CONFIG["default_text"]
    assert _wakeup_cfg(conn, "responses") == WAKEUP_CONFIG["responses"]
    assert _wakeup_cfg(conn, "refresh_time") == WAKEUP_CONFIG["refresh_time"]


def test_conn_none_reads_global_config_cache(monkeypatch):
    """Sem conn (preheat no startup), lê wakeup_words_response do cache global."""
    import core.utils.cache.manager as cache_mod

    fake = {"wakeup_words_response": {"audio_file": "x/ptbr.wav"}}

    class _CM:
        def get(self, _type, _key):
            return fake

    monkeypatch.setattr(cache_mod, "cache_manager", _CM())
    assert _wakeup_cfg(None, "audio_file") == "x/ptbr.wav"


def test_conn_none_falls_back_when_cache_empty(monkeypatch):
    import core.utils.cache.manager as cache_mod

    class _CM:
        def get(self, _type, _key):
            return None

    monkeypatch.setattr(cache_mod, "cache_manager", _CM())
    assert _wakeup_cfg(None, "audio_file") == WAKEUP_CONFIG["audio_file"]
