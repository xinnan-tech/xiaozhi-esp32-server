"""单流 TTS 覆写必须丢弃上一轮残留的文本消息，并在打断时停止处理。

背景：`index_stream.py` 与 `minimax_httpstream.py` 覆写了 `tts_text_priority_thread`，
但没有基类与另外四个覆写（`aliyun_stream` / `alibl_stream` / `xunfei_stream` /
`huoshan_double_stream`）都有的两道检查：

- `message.sentence_id != self.conn.sentence_id` —— 丢弃上一轮残留的文本；
- `self.conn.client_abort` —— 打断后立即停止。

结果：用户打断后，队列里残留的旧句文本仍会被合成并播报。
"""
import queue
import threading

import pytest

from core.providers.tts.dto.dto import ContentType, SentenceType, TTSMessageDTO
from core.providers.tts.index_stream import TTSProvider as IndexTTSProvider
from core.providers.tts.minimax_httpstream import TTSProvider as MinimaxTTSProvider

PROVIDERS = [IndexTTSProvider, MinimaxTTSProvider]


class _Conn:
    def __init__(self, sentence_id="current"):
        self.sentence_id = sentence_id
        self.client_abort = False
        self.stop_event = threading.Event()


class _Queue:
    """按顺序吐出预设消息；取空后让消费线程自行退出。"""

    def __init__(self, messages, stop_event):
        self._messages = list(messages)
        self._stop_event = stop_event

    def get(self, timeout=None):
        if self._messages:
            return self._messages.pop(0)
        self._stop_event.set()
        raise queue.Empty


def _make(provider_cls):
    tts = object.__new__(provider_cls)
    tts.conn = _Conn()
    tts.punctuations = ("。", "？", "?", "！", "!", "；", ";", "：")
    tts.first_sentence_punctuations = ("，", "~", "、", ",") + tts.punctuations
    tts.tts_text_buff = []
    tts.processed_chars = 0
    tts.is_first_sentence = False
    tts.before_stop_play_files = []
    tts.spoken = []
    tts.to_tts_single_stream = lambda text, is_last=False: tts.spoken.append(text)
    return tts


def _run(tts, messages):
    """把消息喂给消费线程并等它处理完。"""
    tts.conn.stop_event = threading.Event()
    tts.tts_text_queue = _Queue(messages, tts.conn.stop_event)
    worker = threading.Thread(target=tts.tts_text_priority_thread, daemon=True)
    worker.start()
    worker.join(timeout=3)
    assert not worker.is_alive(), "消费线程应当自行退出"


def _text_message(sentence_id, text):
    return TTSMessageDTO(
        sentence_id=sentence_id,
        sentence_type=SentenceType.MIDDLE,
        content_type=ContentType.TEXT,
        content_detail=text,
    )


@pytest.mark.parametrize("provider_cls", PROVIDERS)
def test_stale_turn_message_is_dropped(provider_cls):
    """上一轮残留的文本消息不能在新一轮里被合成。"""
    tts = _make(provider_cls)

    _run(tts, [_text_message("old-turn", "上一轮的残留文本。")])

    assert tts.spoken == []


@pytest.mark.parametrize("provider_cls", PROVIDERS)
def test_abort_stops_processing(provider_cls):
    """打断状态下，队列里排队的文本不再合成。"""
    tts = _make(provider_cls)
    tts.conn.client_abort = True

    _run(tts, [_text_message("current", "打断前排队的文本。")])

    assert tts.spoken == []


@pytest.mark.parametrize("provider_cls", PROVIDERS)
def test_current_turn_message_is_still_processed(provider_cls):
    """当前轮次的正常文本照常合成 —— 补检查不能把正常路径堵死。"""
    tts = _make(provider_cls)

    _run(tts, [_text_message("current", "当前轮的文本。")])

    assert tts.spoken == ["当前轮的文本"]
