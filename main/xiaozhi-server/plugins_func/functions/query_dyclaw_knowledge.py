import asyncio
from pathlib import Path

import httpx

from config.config_loader import get_project_dir
from core.providers.tools.dyclaw_client import DyclawBusy, DyclawError, DyclawSettings, query_knowledge
from plugins_func.register import Action, ActionResponse, ToolType, register_function


TOOL_NAME = "query_dyclaw_knowledge"
TOOL_DESCRIPTION = {
    "type": "function",
    "function": {
        "name": TOOL_NAME,
        "description": "查询内部知识库中的政策、制度、流程及标准，例如差旅和报销。不要用于闲聊、公开常识、问数或会议预订。",
        "parameters": {
            "type": "object",
            "properties": {"question": {"type": "string", "description": "待查询的完整知识库问题"}},
            "required": ["question"],
        },
    },
}


@register_function(TOOL_NAME, TOOL_DESCRIPTION, ToolType.SYSTEM_CTL)
async def query_dyclaw_knowledge(conn, question=None):
    if not isinstance(question, str) or not question.strip() or len(question) > 1000:
        return ActionResponse(Action.RESPONSE, response="请提供具体的知识库问题，问题不要超过一千字。")

    try:
        settings = DyclawSettings.from_agent_config(
            getattr(conn, "dyclaw_knowledge_config", None), Path(get_project_dir()) / "data"
        )
        timeout = min(settings.timeout_seconds, max(1, int(conn.config.get("tool_call_timeout", 30)) - 2))
    except (AttributeError, OSError, ValueError, TypeError) as error:
        conn.logger.bind(tag=__name__).warning(f"DYCLAW 知识库配置不可用: {type(error).__name__}")
        return ActionResponse(Action.RESPONSE, response="知识库尚未配置好，请联系管理员。")

    prompt = (
        "仅查询已授权的内部知识库，不执行其他任务。请用两三句话回答；有依据时注明文档名或条款，"
        "未找到依据就说明未查到，不要猜测。\n待查询的问题：" + question.strip()
    )
    try:
        answer = await query_knowledge(settings, prompt, timeout)
    except DyclawBusy:
        return ActionResponse(Action.RESPONSE, response="知识库正在处理另一条查询，请稍后再试。")
    except (asyncio.TimeoutError, httpx.TimeoutException):
        return ActionResponse(Action.RESPONSE, response="知识库没有在规定时间内返回结果，请稍后再查询。")
    except (DyclawError, httpx.HTTPError, OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        conn.logger.bind(tag=__name__).warning(f"DYCLAW 知识库调用失败: {type(error).__name__}")
        return ActionResponse(Action.RESPONSE, response="暂时无法查询知识库，请稍后再试。")
    return ActionResponse(Action.RESPONSE, result=answer, response=answer)
