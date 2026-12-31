"""English sentence boundaries must be safe across streaming chunks."""
from unittest.mock import Mock

import pytest

from core.providers.tts.base import TTSProviderBase


class _TTS(TTSProviderBase):
    async def text_to_speak(self, text, output_file):
        raise AssertionError("no network synthesis in segmentation tests")


def test_period_waits_for_lookahead_but_not_stream_end():
    tts = _TTS({}, True)
    tts.tts_text_buff.append("The light is on.")
    assert tts._get_segment_text() is None
    tts.tts_text_buff.append(" ")
    assert tts._get_segment_text() == "The light is on"
    tts.tts_text_buff.append("The door is open. It is sunny.")
    assert tts._get_segment_text() == "The door is open"
    assert tts._get_segment_text() is None
    tts.to_tts_stream = Mock()
    assert tts._process_remaining_text_stream()
    tts.to_tts_stream.assert_called_once_with("It is sunny", opus_handler=None)
    assert not tts._process_remaining_text_stream()


def test_wait_for_closing_quote_across_chunks():
    tts = _TTS({}, True)
    tts.tts_text_buff.append('She said "Hello.')
    assert tts._get_segment_text() is None
    tts.tts_text_buff.append('"')
    assert tts._get_segment_text() is None
    tts.tts_text_buff.append(" Next sentence")
    assert tts._get_segment_text() == 'She said "Hello'
    assert tts.processed_chars == len('She said "Hello."')


@pytest.mark.parametrize("step", [1, 3, 8, 100])
@pytest.mark.parametrize("phrase", [
    "Dr. Jones met Mr. Green",
    "Use e.g. a U.S. address",
    "The temperature is 23.75 degrees",
    "Visit https://example.com/a.b for v1.2.3",
    "Wait... I see it",
    "1. Open the file",
    'He said "stay. do not go" and left',
    'Read "hello!"—then see Dr. Jones',
])
def test_only_split_after_the_complete_phrase(step, phrase):
    tts = _TTS({}, True)
    text = phrase + ". Next sentence"
    segments = []
    for i in range(0, len(text), step):
        tts.tts_text_buff.append(text[i:i + step])
        while segment := tts._get_segment_text():
            segments.append(segment)
    assert segments == [phrase]
    assert text[tts.processed_chars:].strip() == "Next sentence"
