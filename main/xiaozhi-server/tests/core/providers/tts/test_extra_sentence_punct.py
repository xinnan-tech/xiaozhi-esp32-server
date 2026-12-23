"""Tests for the config-driven extra sentence punctuation in TTSProviderBase.

Default (no config) must match upstream: sentences are cut only at CJK
punctuation, never at ".". With tts_extra_sentence_punctuations="." the
base also cuts at the full stop (English/Portuguese), while decimals like
"3.5" stay whole.
"""
import pytest

from core.providers.tts.base import TTSProviderBase
from core.utils import textUtils


class _TTS(TTSProviderBase):
    async def text_to_speak(self, text, output_file):
        return None


def _make(extra=None):
    """Build through the REAL __init__ so the config path is exercised."""
    cfg = {"output_dir": "tmp/"}
    if extra is not None:
        cfg["tts_extra_sentence_punctuations"] = extra
    # __init__ touches only plain attributes for the pieces under test; the
    # correct_words / reverse bits default to empty with this minimal config.
    return _TTS(cfg, delete_audio_file=False)


def _segments(tts, text, step=3):
    tts.tts_text_buff, tts.processed_chars = [], 0
    tts.is_first_sentence = False
    out = []
    for i in range(0, len(text), step):
        tts.tts_text_buff.append(text[i:i + step])
        while True:
            segment = tts._get_segment_text()
            if not segment:
                break
            out.append(segment)
    remaining = "".join(tts.tts_text_buff)[tts.processed_chars:]
    if remaining:
        rest = textUtils.get_string_no_punctuation_or_emoji(remaining)
        if rest:
            out.append(rest)
    return out


def test_default_config_matches_upstream_punctuations():
    tts = _make()  # sem extra
    assert "." not in tts.punctuations
    assert "." not in tts.first_sentence_punctuations
    assert tts._numeric_extra == frozenset()


def test_extra_dot_is_added_to_both_punctuation_sets():
    tts = _make(extra=".")
    assert "." in tts.punctuations
    assert "." in tts.first_sentence_punctuations
    assert "." in tts._numeric_extra


def test_default_does_not_cut_english_at_full_stop():
    """With no config, "." does not cut (upstream behavior)."""
    tts = _make()
    segs = _segments(tts, "Hello there. How are you?")
    # no cut at "."; only at "?" (end), so the whole clause comes out together
    assert not any(s.strip() == "Hello there" for s in segs)


def test_extra_dot_cuts_english_at_full_stop():
    tts = _make(extra=".")
    segs = _segments(tts, "Hello there. How are you?")
    assert "Hello there" in [s.strip() for s in segs]


def test_decimal_stays_whole_with_extra_dot():
    """"3.5" must not be cut at the dot even with "." enabled."""
    tts = _make(extra=".")
    segs = _segments(tts, "O valor é 3.5 graus. Pronto.")
    joined = " ".join(segs)
    assert "3.5" in joined
    # nenhum segmento termina logo após o "3"
    assert not any(s.rstrip().endswith("3") for s in segs)


def test_is_numeric_separator_respects_extra_dot():
    with_dot = _make(extra=".")
    without = _make()
    # "3.5": índice do "." = 1, entre dígitos
    assert with_dot._is_numeric_separator("3.5", 1) is True
    # without the extra, "." is not treated as a numeric separator
    assert without._is_numeric_separator("3.5", 1) is False
