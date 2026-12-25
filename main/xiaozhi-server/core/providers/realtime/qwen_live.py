import asyncio
import base64
import json
import os
import time
import uuid
from typing import Any, Dict, List, Optional

import numpy as np
import websockets

from config.logger import setup_logging
from .base import RealtimeProviderBase

TAG = __name__
logger = setup_logging()

# Duplex continuous stream silence gating:
# Qwen-Audio-3.1-Live streams continuous 24kHz PCM even when idle; only open TTS when energy > threshold
SPEECH_RMS_THRESHOLD = 25.0
TAIL_SILENCE_SECONDS = 0.65


def _with_event_id(payload: Dict[str, Any]) -> Dict[str, Any]:
    payload["event_id"] = f"evt_{uuid.uuid4().hex[:12]}"
    return payload


def _convert_tools_to_qwen_live(
    openai_tools: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    tools: List[Dict[str, Any]] = []
    for item in openai_tools:
        fn = item.get("function") or {}
        name = fn.get("name")
        if not name:
            continue
        tools.append(
            {
                "type": "function",
                "name": name,
                "description": fn.get("description") or name,
                "parameters": fn.get("parameters")
                or {"type": "object", "properties": {}},
            }
        )
    return tools


class RealtimeProvider(RealtimeProviderBase):
    """Alibaba Cloud Model Studio Qwen-Audio-3.1-Live full-duplex realtime voice provider."""

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.ws_url = str(
            config.get("ws_url")
            or "wss://dashscope.aliyuncs.com/api-ws/v1/realtime?model=qwen-audio-3.1-live"
        ).strip()
        self.api_key = str(config.get("api_key") or "").strip()
        self.session_model = str(
            config.get("session_model")
            or config.get("model_name")
            or "qwen-audio-4.0-realtime-preview"
        ).strip()
        if self.session_model == "qwen-audio-3.1-live":
            self.session_model = "qwen-audio-4.0-realtime-preview"
        self.voice = str(config.get("voice") or "yunshu").strip()
        self.output_sample_rate = int(config.get("output_sample_rate") or 24000)
        self.http_proxy = str(config.get("http_proxy") or "").strip()

        self._ws = None
        self._recv_task: Optional[asyncio.Task] = None

    async def _send_event(self, event: Dict[str, Any]):
        if self._ws is None or self.closed:
            return
        try:
            await self._ws.send(
                json.dumps(_with_event_id(event), ensure_ascii=False)
            )
        except Exception as e:
            logger.bind(tag=TAG).warning(f"[QwenLive] 发送事件失败: {e}")

    async def _connect_upstream(self):
        if not self.api_key or "你" in self.api_key:
            raise ValueError("Qwen Live API Key 未配置，请在配置中填入有效的 api_key")

        if self.http_proxy:
            os.environ.setdefault("HTTP_PROXY", self.http_proxy)
            os.environ.setdefault("HTTPS_PROXY", self.http_proxy)

        headers = {"Authorization": f"Bearer {self.api_key}"}
        last_err = None
        for attempt in range(1, 4):
            try:
                logger.bind(tag=TAG).info(
                    f"[QwenLive] 正在连接(第{attempt}次) url={self.ws_url} session_model={self.session_model} voice={self.voice}"
                )
                self._ws = await websockets.connect(
                    self.ws_url,
                    additional_headers=headers,
                    ping_interval=20,
                    ping_timeout=20,
                    max_size=16 * 1024 * 1024,
                )
                break
            except (ConnectionResetError, TimeoutError, OSError) as e:
                last_err = e
                logger.bind(tag=TAG).warning(
                    f"[QwenLive] 第{attempt}次连接闪断({type(e).__name__}: {e})，准备重试..."
                )
                self._ws = None
                if attempt < 3 and not self.closed:
                    await asyncio.sleep(0.5)

        if self._ws is None:
            raise last_err if last_err else RuntimeError("QwenLive 连接失败")

        # Wait for session.created
        try:
            first_raw = await asyncio.wait_for(self._ws.recv(), timeout=8.0)
            logger.bind(tag=TAG).debug(f"[QwenLive] 初始事件: {str(first_raw)[:200]}")
        except Exception as e:
            logger.bind(tag=TAG).warning(f"[QwenLive] 等待 session.created 超时: {e}")

        session_cfg: Dict[str, Any] = {
            "model": self.session_model,
            "modalities": ["text", "audio"],
            "voice": self.voice,
            "instructions": self.build_system_prompt(),
            "turn_detection": {"type": "duplex"},
        }
        tools = _convert_tools_to_qwen_live(self.collect_tools_schema())
        if tools:
            session_cfg["tools"] = tools
            logger.bind(tag=TAG).info(
                f"[QwenLive] 已注册 {len(tools)} 个工具到全双工实时会话"
            )

        await self._send_event({"type": "session.update", "session": session_cfg})

        # Wait briefly for session.updated confirmation
        for _ in range(5):
            try:
                raw = await asyncio.wait_for(self._ws.recv(), timeout=5.0)
                ev = json.loads(raw) if isinstance(raw, str) else {}
                et = ev.get("type", "")
                if et == "session.updated":
                    logger.bind(tag=TAG).info(
                        f"[QwenLive] 全双工会话已就绪: {self.session_model} voice={self.voice}"
                    )
                    break
                if et == "error":
                    raise RuntimeError(f"QwenLive session.update 报错: {ev}")
            except asyncio.TimeoutError:
                break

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
                await self._send_event({"type": "session.close"})
                await self._ws.close()
            except Exception:
                pass
            self._ws = None

    async def _send_upstream_pcm16k(self, pcm_16k: bytes):
        if self._ws is None or self.closed:
            return
        b64 = base64.b64encode(pcm_16k).decode("ascii")
        await self._send_event(
            {"type": "session.input_audio.append", "audio": b64}
        )

    async def _send_upstream_audio_end(self):
        # Full-duplex mode continuously detects speech end without explicit commit
        pass

    async def send_text_turn(self, text: str):
        if not text or self._ws is None or self.closed:
            return
        await self._send_event(
            {
                "type": "session.item.create",
                "item": {
                    "type": "message",
                    "role": "user",
                    "content": [{"type": "input_text", "text": text}],
                },
            }
        )

    async def _handle_tool_event(self, ev: Dict[str, Any]):
        name = ev.get("name") or (ev.get("function") or {}).get("name")
        call_id = ev.get("call_id") or ev.get("id") or f"call_{uuid.uuid4().hex[:8]}"
        arguments = ev.get("arguments") or (ev.get("function") or {}).get("arguments") or "{}"
        if not name:
            return
        output = await self.execute_tool_call(name, arguments)
        if self.closed:
            return
        await self._send_event(
            {
                "type": "session.item.create",
                "item": {
                    "type": "function_call_output",
                    "call_id": call_id,
                    "output": output,
                },
            }
        )

    async def _receive_loop(self):
        assistant_turn_buf = ""
        last_speech_t = 0.0
        in_speech = False
        try:
            async for raw in self._ws:
                if self.closed:
                    break
                if not isinstance(raw, str):
                    continue
                try:
                    ev = json.loads(raw)
                except json.JSONDecodeError:
                    continue

                et = ev.get("type", "")
                if et == "error":
                    logger.bind(tag=TAG).error(f"[QwenLive] 服务端报错: {ev}")
                    continue

                if et == "session.input_transcript.delta":
                    ut = (ev.get("delta") or ev.get("text") or "").strip()
                    if ut:
                        await self.emit_user_transcript(ut)
                    continue

                if et == "session.output_transcript.delta":
                    dt = ev.get("delta") or ev.get("text") or ""
                    if dt:
                        assistant_turn_buf += dt
                        await self.emit_assistant_transcript_delta(dt)
                    continue

                if et == "session.output_audio.delta":
                    b64 = ev.get("delta") or ev.get("audio") or ""
                    if not b64:
                        continue
                    pcm_bytes = base64.b64decode(b64)
                    if not pcm_bytes:
                        continue
                    samples = np.frombuffer(pcm_bytes, dtype=np.int16).astype(
                        np.float32
                    )
                    rms = float(np.sqrt(np.mean(samples * samples))) if samples.size else 0.0
                    now = time.monotonic()

                    if rms > SPEECH_RMS_THRESHOLD:
                        in_speech = True
                        last_speech_t = now
                        await self.emit_audio_pcm(
                            pcm_bytes, src_rate=self.output_sample_rate
                        )
                    elif in_speech:
                        if now - last_speech_t < TAIL_SILENCE_SECONDS:
                            # Keep short natural intra-sentence pauses smooth
                            await self.emit_audio_pcm(
                                pcm_bytes, src_rate=self.output_sample_rate
                            )
                        else:
                            # End of spoken turn -> cleanly send tts stop
                            in_speech = False
                            await self.emit_turn_complete(assistant_turn_buf)
                            assistant_turn_buf = ""
                    continue

                if et == "session.event":
                    # Handle function calling events if emitted by Qwen Live
                    payload = ev.get("event") if isinstance(ev.get("event"), dict) else ev
                    if payload.get("name") or payload.get("function"):
                        asyncio.create_task(self._handle_tool_event(payload))
                    continue

                if et == "session.closed":
                    logger.bind(tag=TAG).info("[QwenLive] 服务端关闭了会话")
                    break
        except asyncio.CancelledError:
            pass
        except Exception as e:
            if not self.closed:
                logger.bind(tag=TAG).error(
                    f"[QwenLive] 下行接收循环断开: {type(e).__name__}: {e}"
                )
