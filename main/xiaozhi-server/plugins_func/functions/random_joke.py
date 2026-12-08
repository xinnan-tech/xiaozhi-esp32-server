import math
import random
from typing import TYPE_CHECKING

from plugins_func.register import Action, ActionResponse, ToolType, register_function

if TYPE_CHECKING:
    from core.connection import ConnectionHandler


RANDOM_JOKE_FUNCTION_DESC = {
    "type": "function",
    "function": {
        "name": "random_joke",
        "description": (
            "用户明确要求讲笑话、冷笑话或逗乐时调用，如"
            "「讲个笑话」「講個笑話畀我聽」「Tell me a joke」「ジョークを聞かせて」「농담 하나 해 주세요」。"
        ),
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
}


def _jokes(value):
    if isinstance(value, str):
        value = value.splitlines()
    if isinstance(value, list):
        return [joke.strip() for joke in value if isinstance(joke, str) and joke.strip()]
    return []


def _llm_probability(value):
    try:
        percent = float(value)
    except (TypeError, ValueError, OverflowError):
        percent = 20
    if not math.isfinite(percent):
        percent = 20
    return min(100, max(0, percent)) / 100


@register_function("random_joke", RANDOM_JOKE_FUNCTION_DESC, ToolType.SYSTEM_CTL)
async def random_joke(conn: "ConnectionHandler", query: str = None):
    plugins = conn.config.get("plugins")
    config = plugins.get("random_joke") if isinstance(plugins, dict) else None
    config = config if isinstance(config, dict) else {}
    jokes = _jokes(config.get("jokes"))
    if not jokes or random.random() < _llm_probability(config.get("llm_probability")):
        return ActionResponse(
            Action.REQLLM,
            result="请讲一个简短、原创、适合普通观众的笑话。使用对话中指定的语言，未指定时使用用户本轮的语言。只输出笑话正文。",
        )
    joke = random.choice(jokes)
    return ActionResponse(Action.RESPONSE, result=joke, response=joke)
