"""ASR provider 共用工具：构建期 stdout 抓取、FunASR 结果解析、阿里云 Token 刷新。"""

import io
import re
import sys
import threading
import time
from datetime import datetime

from config.logger import setup_logging
from core.providers.asr.http_client import TOKEN_TIMEOUT
from core.utils.aliyun_token import AccessToken

TAG = __name__
logger = setup_logging()

# sys.stdout 是进程级全局，并发替换会互相覆盖；按线程分发
_STDOUT_STATE_LOCK = threading.Lock()
_THREAD_CAPTURE = threading.local()
_STDOUT_PROXY = None
_STDOUT_REAL = None
_CAPTURE_DEPTH = 0


class _ThreadRoutedStdout:
    def __init__(self, real):
        self._real = real

    def write(self, text):
        stack = getattr(_THREAD_CAPTURE, "stack", None)
        if not stack:
            return self._real.write(text)
        for buffer in stack:  # 嵌套时外层也要看得到内层的输出
            buffer.write(text)
        return len(text)

    def flush(self):
        return self._real.flush()

    def __getattr__(self, name):
        return getattr(self._real, name)


class CaptureOutput:
    """抓取构建期 stdout（C 库直接 print）；tag 为日志标签。"""

    def __init__(self, tag: str = TAG):
        self._tag = tag
        self.output = ""

    def __enter__(self):
        global _STDOUT_PROXY, _STDOUT_REAL, _CAPTURE_DEPTH
        with _STDOUT_STATE_LOCK:
            if _STDOUT_PROXY is None:
                _STDOUT_REAL = sys.stdout
                _STDOUT_PROXY = _ThreadRoutedStdout(_STDOUT_REAL)
                sys.stdout = _STDOUT_PROXY
            _CAPTURE_DEPTH += 1
        stack = getattr(_THREAD_CAPTURE, "stack", None)
        if stack is None:
            stack = _THREAD_CAPTURE.stack = []
        self._buffer = io.StringIO()
        stack.append(self._buffer)
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        global _STDOUT_PROXY, _STDOUT_REAL, _CAPTURE_DEPTH
        stack = getattr(_THREAD_CAPTURE, "stack", [])
        if stack and stack[-1] is self._buffer:
            stack.pop()
        with _STDOUT_STATE_LOCK:
            _CAPTURE_DEPTH -= 1
            if _CAPTURE_DEPTH <= 0 and _STDOUT_PROXY is not None:
                # 只还原自己装的代理，期间被别处替换过就不动
                if sys.stdout is _STDOUT_PROXY:
                    sys.stdout = _STDOUT_REAL
                _STDOUT_PROXY = None
                _STDOUT_REAL = None
        self.output = self._buffer.getvalue()
        self._buffer.close()
        if self.output:
            logger.bind(tag=self._tag).info(self.output.strip())


EMOTION_EMOJI_MAP = {
    "HAPPY": "🙂",
    "SAD": "😔",
    "ANGRY": "😡",
    "NEUTRAL": "😶",
    "FEARFUL": "😰",
    "DISGUSTED": "🤢",
    "SURPRISED": "😲",
    "EMO_UNKNOWN": "😶",  # 未知情绪默认用中性表情
}
# EVENT_EMOJI_MAP = {
#     "<|BGM|>": "🎼",
#     "<|Speech|>": "",
#     "<|Applause|>": "👏",
#     "<|Laughter|>": "😀",
#     "<|Cry|>": "😭",
#     "<|Sneeze|>": "🤧",
#     "<|Breath|>": "",
#     "<|Cough|>": "🤧",
# }

def lang_tag_filter(text: str) -> dict:
    """
    解析 FunASR 识别结果，按顺序提取标签和纯文本内容

    Args:
        text: ASR 识别的原始文本，可能包含多种标签

    Returns:
        dict: {"language": "zh", "emotion": "SAD", "emoji": "😔", "content": "你好"} 如果有标签，
              {"content": "纯文本"} 如果没有标签

    Examples:
        FunASR 输出格式：<|语种|><|情绪|><|事件|><|其他选项|>原文
        >>> lang_tag_filter("<|zh|><|SAD|><|Speech|><|withitn|>你好啊，测试测试。")
        {"language": "zh", "emotion": "SAD", "emoji": "😔", "content": "你好啊，测试测试。"}
        >>> lang_tag_filter("<|en|><|HAPPY|><|Speech|><|withitn|>Hello hello.")
        {"language": "en", "emotion": "HAPPY", "emoji": "🙂", "content": "Hello hello."}
        >>> lang_tag_filter("plain text")
        {"content": "plain text"}
    """
    # 提取所有标签（按顺序）
    tag_pattern = r"<\|([^|]+)\|>"
    all_tags = re.findall(tag_pattern, text)

    # 移除所有 <|...|> 格式的标签，获取纯文本
    clean_text = re.sub(tag_pattern, "", text).strip()
    # SenseVoice 对日语等偶尔按词输出空格（如「今日 の こと を」），去掉中日文字符之间的空格；
    # 韩文、英文的词间空格不受影响
    clean_text = re.sub(
        r"(?<=[\u3000-\u303f\u3040-\u30ff\u4e00-\u9fff\uff01-\uff60])\s+"
        r"(?=[\u3000-\u303f\u3040-\u30ff\u4e00-\u9fff\uff01-\uff60])",
        "",
        clean_text,
    )

    # 保持返回结构一致，避免调用方把纯文本误当成字典访问。
    if not all_tags:
        return {"content": clean_text}

    # 按照 FunASR 的固定顺序提取标签，返回 dict
    language = all_tags[0] if len(all_tags) > 0 else "zh"
    emotion = all_tags[1] if len(all_tags) > 1 else "NEUTRAL"
    # event = all_tags[2] if len(all_tags) > 2 else "Speech"  # 事件标签暂不使用

    result = {
        "content": clean_text,
        "language": language,
        "emotion": emotion,
        # "event": event,
    }

    # 添加 emoji 映射
    if emotion in EMOTION_EMOJI_MAP:
        result["emotion"] = EMOTION_EMOJI_MAP[emotion]
    # 事件标签暂不使用
    # if event in EVENT_EMOJI_MAP:
    #     result["event"] = EVENT_EMOJI_MAP[event]

    return result


class AliyunTokenMixin:
    async def _refresh_token(self):
        """刷新Token并记录过期时间"""
        url = AccessToken.build_token_url(self.access_key_id, self.access_key_secret)
        client = await self._get_http_client()
        response = await client.get(url, timeout=TOKEN_TIMEOUT)
        if not response.is_success:
            raise ValueError(
                f"获取Token失败: HTTP {response.status_code} {response.text[:200]}"
            )
        token_info = response.json()["Token"]
        expire_str = str(token_info["ExpireTime"]).strip()
        if expire_str.isdigit():
            expire_time = datetime.fromtimestamp(int(expire_str))
        else:
            expire_time = datetime.strptime(expire_str, "%Y-%m-%dT%H:%M:%SZ")
        # 全部解析成功后再一次性写入，避免失败时留下有 token 无过期时间的中间态
        self.token = token_info["Id"]
        self.expire_time = expire_time.timestamp() - 60

    async def prepare(self):
        """连接初始化时预取 Token，凭证错误可在初始化阶段暴露"""
        if self.access_key_id and self.access_key_secret and (
            not self.token or self._is_token_expired()
        ):
            await self._refresh_token()

    def _is_token_expired(self):
        """检查Token是否过期；无过期时间的长期 Token 不刷新"""
        return bool(self.expire_time and time.time() > self.expire_time)
