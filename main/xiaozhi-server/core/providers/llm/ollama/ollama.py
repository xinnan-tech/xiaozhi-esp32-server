from config.logger import setup_logging
from openai import OpenAI
from urllib.parse import urlsplit
import json
from core.providers.llm.base import LLMProviderBase
from core.utils.textUtils import ThinkTagFilter

TAG = __name__
logger = setup_logging()


class LLMProvider(LLMProviderBase):
    def __init__(self, config):
        self.model_name = config.get("model_name")
        self.base_url = (
            str(config.get("base_url") or "").strip() or "http://localhost:11434"
        ).rstrip("/")
        # 兼容处理用户输入完整端点的情况
        if self.base_url.endswith("/chat/completions"):
            self.base_url = self.base_url[:-len("/chat/completions")].rstrip("/")
        # Initialize OpenAI client with Ollama base URL
        # 纯主机地址补/v1（Ollama默认约定）；带路径的地址尊重用户输入，不再改写
        if not urlsplit(self.base_url).path.strip("/"):
            self.base_url = f"{self.base_url}/v1"

        self.client = OpenAI(
            base_url=self.base_url,
            api_key=config.get("api_key") or "ollama",
        )

        # 检查是否是qwen3模型
        self.is_qwen3 = self.model_name and self.model_name.lower().startswith("qwen3")

    def response(self, session_id, dialogue, **kwargs):
        # 如果是qwen3模型，在用户最后一条消息中添加/no_think指令
        if self.is_qwen3:
            # 复制对话列表，避免修改原始对话
            dialogue_copy = dialogue.copy()

            # 找到最后一条用户消息
            for i in range(len(dialogue_copy) - 1, -1, -1):
                if dialogue_copy[i]["role"] == "user":
                    # 在用户消息前添加/no_think指令
                    dialogue_copy[i]["content"] = (
                        "/no_think " + dialogue_copy[i]["content"]
                    )
                    logger.bind(tag=TAG).debug(f"为qwen3模型添加/no_think指令")
                    break

            # 使用修改后的对话
            dialogue = dialogue_copy

        responses = self.client.chat.completions.create(
            model=self.model_name, messages=dialogue, stream=True
        )
        tag_filter = ThinkTagFilter()

        try:
            for chunk in responses:
                try:
                    delta = (
                        chunk.choices[0].delta
                        if getattr(chunk, "choices", None)
                        else None
                    )
                    content = delta.content if hasattr(delta, "content") else ""
                except Exception as e:
                    logger.bind(tag=TAG).error(f"Error processing chunk: {e}")
                    continue
                if content:
                    for text in tag_filter.feed(content):
                        yield text
            for text in tag_filter.flush():
                yield text
        finally:
            responses.close()

    def response_with_functions(self, session_id, dialogue, functions=None):
        # 如果是qwen3模型，在用户最后一条消息中添加/no_think指令
        if self.is_qwen3:
            # 复制对话列表，避免修改原始对话
            dialogue_copy = dialogue.copy()

            # 找到最后一条用户消息
            for i in range(len(dialogue_copy) - 1, -1, -1):
                if dialogue_copy[i]["role"] == "user":
                    # 在用户消息前添加/no_think指令
                    dialogue_copy[i]["content"] = (
                        "/no_think " + dialogue_copy[i]["content"]
                    )
                    logger.bind(tag=TAG).debug(f"为qwen3模型添加/no_think指令")
                    break

            # 使用修改后的对话
            dialogue = dialogue_copy

        stream = self.client.chat.completions.create(
            model=self.model_name,
            messages=dialogue,
            stream=True,
            tools=functions,
        )

        tag_filter = ThinkTagFilter()

        try:
            for chunk in stream:
                try:
                    delta = (
                        chunk.choices[0].delta
                        if getattr(chunk, "choices", None)
                        else None
                    )
                    content = delta.content if hasattr(delta, "content") else None
                    tool_calls = (
                        delta.tool_calls if hasattr(delta, "tool_calls") else None
                    )
                except Exception as e:
                    logger.bind(tag=TAG).error(f"Error processing function chunk: {e}")
                    continue

                if tool_calls:
                    yield None, tool_calls
                    continue
                if content:
                    for text in tag_filter.feed(content):
                        yield text, None
            for text in tag_filter.flush():
                yield text, None
        finally:
            stream.close()
