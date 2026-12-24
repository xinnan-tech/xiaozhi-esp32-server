"""Characterization tests for core/utils/textUtils.py."""
from core.utils.textUtils import (
    is_emoji,
    is_punctuation_or_emoji,
    get_string_no_punctuation_or_emoji,
    check_emoji,
    ThinkTagFilter,
    iter_answer_text,
)


def test_is_emoji_returns_true_for_smile():
    assert is_emoji("🙂") is True


def test_is_emoji_returns_false_for_ascii_letter():
    assert is_emoji("a") is False


def test_is_emoji_returns_false_for_chinese_char():
    assert is_emoji("你") is False


def test_is_punctuation_or_emoji_for_chinese_comma():
    assert is_punctuation_or_emoji("，") is True


def test_is_punctuation_or_emoji_for_space():
    assert is_punctuation_or_emoji(" ") is True


def test_is_punctuation_or_emoji_for_letter_is_false():
    assert is_punctuation_or_emoji("a") is False


def test_get_string_no_punctuation_or_emoji_strips_both_sides():
    assert get_string_no_punctuation_or_emoji("， 你好 。") == "你好"


def test_get_string_no_punctuation_or_emoji_no_punctuation():
    assert get_string_no_punctuation_or_emoji("你好") == "你好"


def test_get_string_no_punctuation_or_emoji_empty_string():
    assert get_string_no_punctuation_or_emoji("") == ""


def test_check_emoji_removes_emoji_keeps_text():
    assert check_emoji("hi 😀 there") == "hi  there"


def test_check_emoji_removes_newlines():
    assert check_emoji("a\nb") == "ab"


def _answer_text(contents):
    return list(iter_answer_text(contents))


def test_plain_text_passes_through():
    assert _answer_text(["你好", "，", "在吗"]) == ["你好", "，", "在吗"]


def test_think_block_in_one_chunk():
    assert _answer_text(["<think>推理过程</think>你好"]) == ["你好"]


def test_think_block_split_across_chunks():
    assert _answer_text(["<think>", "推理", "过程", "</think>", "你好"]) == ["你好"]


def test_text_before_think_is_kept():
    assert _answer_text(["前缀<think>推理</think>正文"]) == ["前缀", "正文"]


def test_multiple_think_blocks_in_one_chunk():
    assert _answer_text(["<think>a</think>中<think>b</think>后"]) == ["中", "后"]


def test_closing_tag_without_opening_tag_drops_preceding_text():
    assert _answer_text(["正文</think>尾巴"]) == ["尾巴"]
    assert _answer_text(["正文", "</think>尾巴"]) == ["正文", "尾巴"]


def test_leading_closing_tag_without_opening_tag_is_dropped():
    assert _answer_text(["</think>你好"]) == ["你好"]
    assert _answer_text(["</think>", "你好"]) == ["你好"]


def test_chunks_after_think_are_kept():
    assert _answer_text(["<think>abc</think>", "第一句", "第二句"]) == ["第一句", "第二句"]


def test_empty_chunks_are_ignored():
    assert _answer_text(["", "你好", ""]) == ["你好"]


def test_open_tag_split_across_chunks():
    assert _answer_text(["<thi", "nk>abc</think>好的"]) == ["好的"]


def test_close_tag_split_across_chunks():
    assert _answer_text(["<think>推理</th", "ink>你好"]) == ["你好"]
    assert _answer_text(["<think>推理</think", ">你好"]) == ["你好"]


def test_every_char_in_separate_chunk():
    assert "".join(_answer_text(list("<think>推理</think>你好"))) == "你好"


def test_trailing_partial_tag_is_flushed_as_plain_text():
    assert _answer_text(["他说<"]) == ["他说", "<"]
    assert _answer_text(["3 <", " 5"]) == ["3 ", "< 5"]


def test_unclosed_think_block_outputs_nothing():
    assert _answer_text(["<think>只有推理"]) == []


def test_feed_and_flush_incremental():
    f = ThinkTagFilter()
    assert f.feed("<think>推理</thi") == []
    assert f.feed("nk>好的<") == ["好的"]
    assert f.flush() == ["<"]
