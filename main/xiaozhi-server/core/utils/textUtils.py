import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.connection import ConnectionHandler

TAG = __name__
EMOJI_MAP = {
    "😂": "funny",
    "😭": "crying",
    "😠": "angry",
    "😔": "sad",
    "😍": "loving",
    "😲": "surprised",
    "😱": "shocked",
    "🤔": "thinking",
    "😌": "relaxed",
    "😴": "sleepy",
    "😜": "silly",
    "🙄": "confused",
    "😶": "neutral",
    "🙂": "happy",
    "😆": "laughing",
    "😳": "embarrassed",
    "😉": "winking",
    "😎": "cool",
    "🤤": "delicious",
    "😘": "kissy",
    "😏": "confident",
}
EMOJI_RANGES = [
    (0x1F600, 0x1F64F),
    (0x1F300, 0x1F5FF),
    (0x1F680, 0x1F6FF),
    (0x1F900, 0x1F9FF),
    (0x1FA70, 0x1FAFF),
    (0x2600, 0x26FF),
    (0x2700, 0x27BF),
]
THINK_OPEN_TAG = "<think>"
THINK_CLOSE_TAG = "</think>"
MAX_PARTIAL_TAG_LEN = max(len(THINK_OPEN_TAG), len(THINK_CLOSE_TAG)) - 1


def get_string_no_punctuation_or_emoji(s):
    """去除字符串首尾的空格、标点符号和表情符号"""
    chars = list(s)
    # 处理开头的字符
    start = 0
    while start < len(chars) and is_punctuation_or_emoji(chars[start]):
        start += 1
    # 处理结尾的字符
    end = len(chars) - 1
    while end >= start and is_punctuation_or_emoji(chars[end]):
        end -= 1
    return "".join(chars[start : end + 1])


def is_punctuation_or_emoji(char):
    """检查字符是否为空格、指定标点或表情符号"""
    # 定义需要去除的中英文标点（包括全角/半角）
    punctuation_set = {
        "，",
        ",",  # 中文逗号 + 英文逗号
        "。",
        ".",  # 中文句号 + 英文句号
        "！",
        "!",  # 中文感叹号 + 英文感叹号
        "“",
        "”",
        '"',  # 中文双引号 + 英文引号
        "：",
        ":",  # 中文冒号 + 英文冒号
        "-",
        "－",  # 英文连字符 + 中文全角横线
        "、",  # 中文顿号
        "[",
        "]",  # 方括号
        "【",
        "】",  # 中文方括号
    }
    if char.isspace() or char in punctuation_set:
        return True
    return is_emoji(char)


async def get_emotion(conn: "ConnectionHandler", text):
    """获取文本内的情绪消息"""
    emoji = "🙂"
    emotion = "happy"
    for char in text:
        if char in EMOJI_MAP:
            emoji = char
            emotion = EMOJI_MAP[char]
            break
    try:
        await conn.websocket.send(
            json.dumps(
                {
                    "type": "llm",
                    "text": emoji,
                    "emotion": emotion,
                    "session_id": conn.session_id,
                }
            )
        )
    except Exception as e:
        conn.logger.bind(tag=TAG).warning(f"发送情绪表情失败，错误:{e}")
    return


def is_emoji(char):
    """检查字符是否为emoji表情"""
    code_point = ord(char)
    return any(start <= code_point <= end for start, end in EMOJI_RANGES)


def check_emoji(text):
    """去除文本中的所有emoji表情"""
    return "".join(char for char in text if not is_emoji(char) and char != "\n")


def _partial_tag_suffix_len(text):
    """text 末尾可能属于标签前缀的最大长度。"""
    for length in range(min(len(text), MAX_PARTIAL_TAG_LEN), 0, -1):
        tail = text[-length:]
        if THINK_OPEN_TAG.startswith(tail) or THINK_CLOSE_TAG.startswith(tail):
            return length
    return 0


class ThinkTagFilter:
    """增量过滤 <think>...</think> 思考块：feed() 返回本次可输出片段，flush() 吐出暂存正文。"""

    def __init__(self):
        self.in_think = False
        self._buf = ""

    def feed(self, content):
        if not content:
            return []
        self._buf += content
        out = []
        while self._buf:
            if self.in_think:
                idx = self._buf.find(THINK_CLOSE_TAG)
                if idx == -1:
                    # 只留可能的标签前缀
                    keep = _partial_tag_suffix_len(self._buf)
                    self._buf = self._buf[-keep:] if keep else ""
                    break
                self._buf = self._buf[idx + len(THINK_CLOSE_TAG):]
                self.in_think = False
                continue

            open_idx = self._buf.find(THINK_OPEN_TAG)
            close_idx = self._buf.find(THINK_CLOSE_TAG)
            if open_idx != -1 and (close_idx == -1 or open_idx < close_idx):
                before = self._buf[:open_idx]
                if before:
                    out.append(before)
                self._buf = self._buf[open_idx + len(THINK_OPEN_TAG):]
                self.in_think = True
                continue

            if close_idx != -1:
                # 孤立闭标签：思考残尾，连同前文丢弃
                self._buf = self._buf[close_idx + len(THINK_CLOSE_TAG):]
                continue

            # 暂存可能的标签前缀
            keep = _partial_tag_suffix_len(self._buf)
            safe = self._buf[:-keep] if keep else self._buf
            if safe:
                out.append(safe)
            self._buf = self._buf[-keep:] if keep else ""
            break
        return out

    def flush(self):
        """流结束收尾：吐出暂存正文；未闭合的思考块直接丢弃。"""
        if self.in_think:
            self._buf = ""
            return []
        text, self._buf = self._buf, ""
        return [text] if text else []


def iter_answer_text(contents):
    """把原始正文增量流过滤成答案文本流。"""
    tag_filter = ThinkTagFilter()
    for content in contents:
        yield from tag_filter.feed(content)
    yield from tag_filter.flush()
