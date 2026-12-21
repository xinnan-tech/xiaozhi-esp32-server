"""flush 尾段后 processed_chars 必须停在已缓冲文本末尾，否则下一段开头会被跳过。"""
import pytest

from core.providers.tts.base import TTSProviderBase


class _TTS(TTSProviderBase):
    """最小 stub：仅满足抽象方法要求；object.__new__ 绕过 __init__。"""

    async def text_to_speak(self, text, output_file):
        return None


def _make_tts():
    tts = object.__new__(_TTS)
    tts.punctuations = ("。", "？", "?", "！", "!", "；", ";", "：")
    tts.first_sentence_punctuations = ("，", "~", "、", ",") + tts.punctuations
    tts.tts_text_buff = []
    tts.processed_chars = 0
    tts.is_first_sentence = False
    tts.spoken = []
    # 屏蔽真实合成，只记录送出的文本
    tts.to_tts_stream = lambda text, opus_handler=None: tts.spoken.append(text)
    return tts


def test_cursor_lands_at_end_of_buffered_text_after_flush():
    """flush 掉尾段后，游标必须正好等于已缓冲文本总长。"""
    tts = _make_tts()
    tts.tts_text_buff.append("第一句结束了。")
    assert tts._get_segment_text() == "第一句结束了"

    tts.tts_text_buff.append("这是没有标点的末段")
    tts._process_remaining_text_stream()

    assert tts.spoken == ["这是没有标点的末段"]
    assert tts.processed_chars == len("".join(tts.tts_text_buff))


def test_next_segment_is_not_skipped_after_flush():
    """核心回归：尾段 flush 之后，下一段文本的开头不能丢。"""
    tts = _make_tts()
    tts.tts_text_buff.append("第一句结束了。")
    tts._get_segment_text()

    tts.tts_text_buff.append("这是没有标点的末段")
    tts._process_remaining_text_stream()

    # 下一段文本到达，必须能完整切出来
    tts.tts_text_buff.append("下一句应该完整播报。")
    assert tts._get_segment_text() == "下一句应该完整播报"


def test_cursor_never_exceeds_buffered_length():
    """连续多轮 flush 时，游标始终等于已缓冲文本长度。"""
    tts = _make_tts()
    for chunk in ("喂。", "在吗", "听得到吗", "好的"):
        tts.tts_text_buff.append(chunk)
        tts._process_remaining_text_stream()
        assert tts.processed_chars == len("".join(tts.tts_text_buff))


def test_flush_of_empty_buffer_leaves_cursor_untouched():
    """没有剩余文本时不应动游标。"""
    tts = _make_tts()
    assert tts._process_remaining_text_stream() is False
    assert tts.processed_chars == 0
    assert tts.spoken == []


@pytest.mark.parametrize(
    "module_name",
    [
        "core.providers.tts.index_stream",
        "core.providers.tts.minimax_httpstream",
    ],
)
def test_single_stream_providers_use_the_same_cursor_semantics(module_name):
    """单流 TTS 覆写了 _process_remaining_text_stream，游标语义必须与基类一致。"""
    module = pytest.importorskip(module_name)
    provider_cls = getattr(module, "TTSProvider")

    tts = object.__new__(provider_cls)
    tts.punctuations = ("。", "？", "?", "！", "!", "；", ";", "：")
    tts.first_sentence_punctuations = ("，", "~", "、", ",") + tts.punctuations
    tts.tts_text_buff = []
    tts.processed_chars = 0
    tts.is_first_sentence = False
    tts.spoken = []
    tts.to_tts_single_stream = lambda text, is_last=False: tts.spoken.append(text)
    tts._process_before_stop_play_files = lambda: None

    tts.tts_text_buff.append("第一句结束了。")
    # 先切掉第一句让游标 > 0，否则两种写法结果相同、测不出越界
    assert tts._get_segment_text() == "第一句结束了"

    tts.tts_text_buff.append("这是没有标点的末段")
    tts._process_remaining_text_stream()

    assert tts.spoken == ["这是没有标点的末段"]
    assert tts.processed_chars == len("".join(tts.tts_text_buff))

    # 下一段文本到达，开头不能丢
    tts.tts_text_buff.append("下一句应该完整播报。")
    assert tts.processed_chars == len("第一句结束了。这是没有标点的末段")
    assert tts._get_segment_text() == "下一句应该完整播报"
