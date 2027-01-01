import asyncio
import base64
import json
import os
from typing import Any, Dict, List, Optional

import websockets

from config.logger import setup_logging
from .base import RealtimeProviderBase, resample_pcm16

TAG = __name__
logger = setup_logging()


def _convert_tools_to_openai_realtime(
    openai_tools: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """OpenAI Realtime expects flat tool objects: {type, name, description, parameters}."""
    result: List[Dict[str, Any]] = []
    for item in openai_tools:
        fn = item.get("function") or {}
        name = fn.get("name")
        if not name:
            continue
        result.append(
            {
                "type": "function",
                "name": name,
                "description": fn.get("description") or name,
                "parameters": fn.get("parameters")
                or {"type": "object", "properties": {}},
            }
        )
    return result


class RealtimeProvider(RealtimeProviderBase):
    """OpenAI Realtime compatible provider (supports OpenAI / Zhipu GLM-Realtime / Qwen-Omni-Realtime)."""

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.ws_url = str(
            config.get("ws_url")
            or "wss://api.openai.com/v1/realtime?model=gpt-4o-realtime-preview"
        ).strip()
        self.api_key = str(config.get("api_key") or "").strip()
        self.model_name = str(config.get("model_name") or "").strip()
        self.voice = str(config.get("voice") or "alloy").strip()
        self.input_sample_rate = int(config.get("input_sample_rate") or 24000)
        self.output_sample_rate = int(config.get("output_sample_rate") or 24000)
        self.turn_detection_threshold = float(
            config.get("turn_detection_threshold") or 0.5
        )
        self.silence_duration_ms = int(config.get("silence_duration_ms") or 500)
        self.http_proxy = str(config.get("http_proxy") or "").strip()

        self._ws = None
        self._recv_task: Optional[asyncio.Task] = None

    async def _send_event(self, event: Dict[str, Any]):
        if self._ws is None or self.closed:
            return
        try:
            await self._ws.send(json.dumps(event, ensure_ascii=False))
        except Exception as e:
            logger.bind(tag=TAG).warning(f"[OpenAIRealtime] 发送事件失败: {e}")

    async def _connect_upstream(self):
        if not self.api_key or "你" in self.api_key:
            raise ValueError("OpenAI Realtime API Key 未配置，请在配置中填入有效的 api_key")

        url = self.ws_url
        if self.model_name and "model=" not in url and "bigmodel.cn" not in url:
            sep = "&" if "?" in url else "?"
            url = f"{url}{sep}model={self.model_name}"

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "OpenAI-Beta": "realtime=v1",
        }
        if self.http_proxy:
            os.environ.setdefault("HTTP_PROXY", self.http_proxy)
            os.environ.setdefault("HTTPS_PROXY", self.http_proxy)

        last_err = None
        for attempt in range(1, 4):
            try:
                logger.bind(tag=TAG).info(
                    f"[OpenAIRealtime] 正在连接(第{attempt}次) url={url} voice={self.voice}"
                )
                self._ws = await websockets.connect(
                    url,
                    additional_headers=headers,
                    ping_interval=20,
                    ping_timeout=20,
                    max_size=16 * 1024 * 1024,
                )
                break
            except (ConnectionResetError, TimeoutError, OSError) as e:
                last_err = e
                logger.bind(tag=TAG).warning(
                    f"[OpenAIRealtime] 第{attempt}次连接闪断({type(e).__name__}: {e})，准备重试..."
                )
                self._ws = None
                if attempt < 3 and not self.closed:
                    await asyncio.sleep(0.5)
        if self._ws is None:
            raise last_err if last_err else RuntimeError("OpenAIRealtime 连接失败")

        # Configure realtime session
        tools = _convert_tools_to_openai_realtime(self.collect_tools_schema())
        session_cfg: Dict[str, Any] = {
            "modalities": ["text", "audio"],
            "instructions": self.build_system_prompt(),
            "voice": self.voice,
            "input_audio_format": "pcm16",
            "output_audio_format": "pcm16",
            "turn_detection": {
                "type": "server_vad",
                "threshold": self.turn_detection_threshold,
                "prefix_padding_ms": 300,
                "silence_duration_ms": self.silence_duration_ms,
            },
        }
        if tools:
            session_cfg["tools"] = tools
            session_cfg["tool_choice"] = "auto"
            logger.bind(tag=TAG).info(
                f"[OpenAIRealtime] 已注册 {len(tools)} 个工具到实时会话"
            )

        await self._send_event({"type": "session.update", "session": session_cfg})
        logger.bind(tag=TAG).info("[OpenAIRealtime] 实时会话已建立")
        self._recv_task = asyncio.create_task(self._receive_loop())

    async def _disconnect_upstream(self):
        if self._recv_task and not self._recv_task.done():
            self._recv_task.cancel()
            try:
                await self._recv_task
            except asyncio.CancelledError:
                pass
        if self._ws is not None:
            try:
                await self._ws.close()
            except Exception:
                pass
            self._ws = None

    async def _send_upstream_pcm16k(self, pcm_16k: bytes):
        if self._ws is None or self.closed:
            return
        pcm_out = (
            resample_pcm16(pcm_16k, 16000, self.input_sample_rate)
            if self.input_sample_rate != 16000
            else pcm_16k
        )
        b64 = base64.b64encode(pcm_out).decode("ascii")
        await self._send_event({"type": "input_audio_buffer.append", "audio": b64})

    async def _send_upstream_audio_end(self):
        await self._send_event({"type": "input_audio_buffer.commit"})

    async def send_text_turn(self, text: str):
        if not text:
            return
        await self._send_event(
            {
                "type": "conversation.item.create",
                "item": {
                    "type": "message",
                    "role": "user",
                    "content": [{"type": "input_text", "text": text}],
                },
            }
        )
        await self._send_event({"type": "response.create"})

    async def _send_upstream_cancel(self):
        await self._send_event({"type": "response.cancel"})

    async def _handle_function_call(self, call_id: str, name: str, arguments: str):
        output = await self.execute_tool_call(name, arguments)
        if self.closed:
            return
        await self._send_event(
            {
                "type": "conversation.item.create",
                "item": {
                    "type": "function_call_output",
                    "call_id": call_id,
                    "output": output,
                },
            }
        )
        await self._send_event({"type": "response.create"})

    async def _receive_loop(self):
        assistant_turn_buf = ""
        try:
            async for raw in self._ws:
                if self.closed:
                    break
                if not isinstance(raw, str):
                    continue
                try:
                    evt = json.loads(raw)
                except json.JSONDecodeError:
                    continue

                etype = evt.get("type", "")
                if etype == "error":
                    logger.bind(tag=TAG).error(f"[OpenAIRealtime] 服务端报错: {evt}")
                    continue

                if etype == "input_audio_buffer.speech_started":
                    if self.speaking:
                        await self.emit_upstream_interrupted(assistant_turn_buf)
                        assistant_turn_buf = ""
                    continue

                if etype == "conversation.item.input_audio_transcription.completed":
                    transcript = evt.get("transcript") or ""
                    if transcript.strip():
                        await self.emit_user_transcript(transcript)
                    continue

                if etype in ("response.audio.delta", "response.output_audio.delta"):
                    b64_delta = evt.get("delta") or ""
                    if b64_delta:
                        pcm_bytes = base64.b64decode(b64_delta)
                        await self.emit_audio_pcm(
                            pcm_bytes, src_rate=self.output_sample_rate
                        )
                    continue

                if etype in (
                    "response.audio_transcript.delta",
                    "response.output_audio_transcript.delta",
                ):
                    delta = evt.get("delta") or ""
                    if delta:
                        assistant_turn_buf += delta
                        await self.emit_assistant_transcript_delta(delta)
                    continue

                if etype == "response.function_call_arguments.done":
                    call_id = evt.get("call_id") or ""
                    name = evt.get("name") or ""
                    args = evt.get("arguments") or "{}"
                    if name:
                        asyncio.create_task(
                            self._handle_function_call(call_id, name, args)
                        )
                    continue

                if etype in ("response.audio.done", "response.done"):
                    if etype == "response.done":
                        await self.emit_turn_complete(assistant_turn_buf)
                        assistant_turn_buf = ""
        except asyncio.CancelledError:
            pass
        except Exception as e:
            if not self.closed:
                logger.bind(tag=TAG).error(
                    f"[OpenAIRealtime] 下行接收循环断开: {type(e).__name__}: {e}"
                )
