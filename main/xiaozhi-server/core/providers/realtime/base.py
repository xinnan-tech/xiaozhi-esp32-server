import asyncio
import json
import struct
import time
import uuid
from abc import ABC, abstractmethod
from collections import deque
from typing import Any, Dict, List, Optional, TYPE_CHECKING

import numpy as np
import opuslib_next

from config.logger import setup_logging
from core.handle.reportHandle import enqueue_asr_report, enqueue_tts_report
from core.utils import textUtils
from core.utils.dialogue import Message
from plugins_func.register import Action

if TYPE_CHECKING:
    from core.connection import ConnectionHandler

TAG = __name__
logger = setup_logging()

# Pending uplink audio cap while realtime upstream session is handshaking (~10s of 16k PCM16)
MAX_PENDING_UPLINK_BYTES = 10 * 32000
AUDIO_FRAME_MS = 60
PRE_BUFFER_FRAMES = 2


def resample_pcm16(pcm_bytes: bytes, src_rate: int, dst_rate: int) -> bytes:
    """Fast linear PCM16 mono resampling using numpy."""
    if not pcm_bytes or src_rate == dst_rate:
        return pcm_bytes
    samples = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32)
    if samples.size == 0:
        return pcm_bytes
    dst_len = int(round(samples.size * dst_rate / src_rate))
    if dst_len <= 0:
        return b""
    x_old = np.linspace(0.0, 1.0, num=samples.size, endpoint=False)
    x_new = np.linspace(0.0, 1.0, num=dst_len, endpoint=False)
    resampled = np.interp(x_new, x_old, samples)
    return np.clip(resampled, -32768, 32767).astype(np.int16).tobytes()


class RealtimeProviderBase(ABC):
    """Unified base class for end-to-end speech-to-speech realtime models."""

    is_realtime: bool = True

    def __init__(self, config: Dict[str, Any]):
        self.config = config or {}
        self.conn: Optional["ConnectionHandler"] = None
        self.closed = False
        self.session_ready = False
        self.listening = False
        self.speaking = False
        self.aborted = False

        # Pending uplink buffer during upstream handshake
        self._pending_audio: deque[bytes] = deque()
        self._pending_audio_bytes = 0
        self._pending_detect_texts: List[str] = []

        # Outbound pacing & framing
        self._out_sample_rate = 24000
        self._out_frame_samples = self._out_sample_rate * AUDIO_FRAME_MS // 1000
        self._out_frame_bytes = self._out_frame_samples * 2
        self._out_pcm_buf = bytearray()
        self._opus_encoder: Optional[opuslib_next.Encoder] = None
        self._send_queue: asyncio.Queue = asyncio.Queue()
        self._pacer_task: Optional[asyncio.Task] = None
        self._mqtt_seq = 0
        self._turn_id = 0
        self._subtitle_buf = ""

    def is_enabled(self) -> bool:
        return True

    def _init_output_codec(self, conn: "ConnectionHandler"):
        self._out_sample_rate = int(getattr(conn, "sample_rate", 24000) or 24000)
        self._out_frame_samples = self._out_sample_rate * AUDIO_FRAME_MS // 1000
        self._out_frame_bytes = self._out_frame_samples * 2
        self._opus_encoder = opuslib_next.Encoder(
            self._out_sample_rate, 1, opuslib_next.APPLICATION_AUDIO
        )

    def build_system_prompt(self) -> str:
        """Reuse ConnectionHandler's enhanced prompt (with Memory & Context) when available."""
        if self.conn is not None:
            for msg in self.conn.dialogue.dialogue:
                if msg.role == "system" and msg.content:
                    return str(msg.content)
            if self.conn.config.get("prompt"):
                return str(self.conn.config["prompt"])
        return "你是一个友好、自然、回复简短的中文实时语音助手。"

    def collect_tools_schema(self) -> List[Dict[str, Any]]:
        """Collect OpenAI-format tool definitions from ConnectionHandler (MCP + server plugins)."""
        if not self.config.get("enable_tools", True):
            return []
        if self.conn is None or not getattr(self.conn, "func_handler", None):
            return []
        try:
            tools = self.conn.func_handler.get_functions() or []
            return [
                t
                for t in tools
                if isinstance(t, dict)
                and t.get("type") == "function"
                and isinstance(t.get("function"), dict)
                and t["function"].get("name") != "direct_answer"
            ]
        except Exception as e:
            logger.bind(tag=TAG).warning(f"收集工具定义失败: {e}")
            return []

    async def execute_tool_call(self, name: str, arguments: Any) -> str:
        """Execute a tool call via ConnectionHandler's UnifiedToolHandler."""
        if self.conn is None or not getattr(self.conn, "func_handler", None):
            return json.dumps({"error": "工具处理器未初始化"}, ensure_ascii=False)
        if isinstance(arguments, dict):
            arg_str = json.dumps(arguments, ensure_ascii=False)
        elif isinstance(arguments, str):
            arg_str = arguments
        else:
            arg_str = "{}"

        call_data = {
            "id": f"rt_{uuid.uuid4().hex[:12]}",
            "name": name,
            "arguments": arg_str,
        }
        try:
            logger.bind(tag=TAG).info(f"[Realtime] 执行工具: {name} args={arg_str}")
            res = await self.conn.func_handler.handle_llm_function_call(
                self.conn, call_data
            )
            if res is None:
                return json.dumps({"status": "ok"}, ensure_ascii=False)
            if res.action == Action.REQLLM:
                return str(res.result or res.response or "执行成功")
            if res.action == Action.RESPONSE:
                return str(res.response or res.result or "已完成")
            if res.action == Action.NOTFOUND:
                return json.dumps({"error": f"未找到工具: {name}"}, ensure_ascii=False)
            return str(res.result or res.response or "执行完成")
        except Exception as e:
            logger.bind(tag=TAG).error(f"[Realtime] 工具执行异常 {name}: {e}")
            return json.dumps({"error": str(e)}, ensure_ascii=False)

    # ================= Connection lifecycle =================
    async def open_session(self, conn: "ConnectionHandler"):
        self.conn = conn
        self.closed = False
        self.aborted = False
        self._init_output_codec(conn)
        self._pacer_task = asyncio.create_task(self._audio_pacer_loop())
        await self._connect_upstream()
        self.session_ready = True
        # Drain any buffered audio/detect triggers received during handshake
        while self._pending_detect_texts:
            txt = self._pending_detect_texts.pop(0)
            await self.send_text_turn(txt)
        while self._pending_audio:
            frame = self._pending_audio.popleft()
            self._pending_audio_bytes = max(0, self._pending_audio_bytes - len(frame))
            await self._send_upstream_pcm16k(frame)

    async def push_pcm16k(self, pcm_frame: bytes):
        if self.closed or not pcm_frame:
            return
        if self.conn:
            self.conn.last_activity_time = time.time() * 1000
        if not self.session_ready:
            while (
                self._pending_audio_bytes + len(pcm_frame) > MAX_PENDING_UPLINK_BYTES
                and self._pending_audio
            ):
                dropped = self._pending_audio.popleft()
                self._pending_audio_bytes = max(
                    0, self._pending_audio_bytes - len(dropped)
                )
            self._pending_audio.append(pcm_frame)
            self._pending_audio_bytes += len(pcm_frame)
            return
        await self._send_upstream_pcm16k(pcm_frame)

    async def on_listen_start(self, mode: str = "auto"):
        self.aborted = False
        self.listening = True
        if self.conn:
            self.conn.client_abort = False
            self.conn.last_activity_time = time.time() * 1000

    async def on_listen_stop(self):
        self.listening = False
        if self.session_ready and not self.closed:
            await self._send_upstream_audio_end()

    async def on_wake_word_detect(self, text: str):
        self.aborted = False
        if self.conn:
            self.conn.client_abort = False
            self.conn.last_activity_time = time.time() * 1000
        if not self.session_ready:
            self._pending_detect_texts.append(text)
            return
        await self.send_text_turn(text)

    async def on_abort(self):
        """Client pressed BOOT or server triggered barge-in."""
        self.aborted = True
        self._turn_id += 1
        self._out_pcm_buf.clear()
        self._subtitle_buf = ""
        self._flush_send_queue()
        was_speaking = self.speaking
        self.speaking = False
        if self.conn:
            self.conn.client_is_speaking = False
        await self._send_upstream_cancel()
        if was_speaking and self.conn:
            await self._send_ws_json(
                {
                    "type": "tts",
                    "state": "stop",
                    "session_id": self.conn.session_id,
                }
            )

    async def close(self):
        if self.closed:
            return
        self.closed = True
        self.session_ready = False
        self._flush_send_queue()
        if self._pacer_task and not self._pacer_task.done():
            self._pacer_task.cancel()
            try:
                await self._pacer_task
            except asyncio.CancelledError:
                pass
        await self._disconnect_upstream()

    # ================= Outbound helpers (Upstream -> ESP32) =================
    async def _send_ws_json(self, payload: Dict[str, Any]):
        if self.conn is None or self.conn.websocket is None or self.closed:
            return
        try:
            await self.conn.websocket.send(json.dumps(payload, ensure_ascii=False))
        except Exception:
            pass

    async def _send_ws_audio_packet(self, packet: bytes):
        if self.conn is None or self.conn.websocket is None or self.closed:
            return
        self.conn.last_activity_time = time.time() * 1000
        if self.conn.conn_from_mqtt_gateway:
            ts = int(time.time() * 1000) % (2**32)
            header = struct.pack(
                ">BBHHII", 1, 0, 0, len(packet), ts, self._mqtt_seq
            )
            self._mqtt_seq = (self._mqtt_seq + 1) % (2**32)
            await self.conn.websocket.send(header + packet)
        else:
            await self.conn.websocket.send(packet)

    def _flush_send_queue(self):
        while not self._send_queue.empty():
            try:
                self._send_queue.get_nowait()
            except asyncio.QueueEmpty:
                break

    async def _audio_pacer_loop(self):
        frame_count = 0
        start_t = 0.0
        active_turn_id = -1
        try:
            while not self.closed:
                item = await self._send_queue.get()
                if item is None:
                    break
                kind, turn_id, data = item
                if turn_id != self._turn_id and kind != "json_force":
                    continue
                if kind == "reset":
                    active_turn_id = turn_id
                    frame_count = 0
                    start_t = time.monotonic()
                    continue
                if kind in ("json", "json_force"):
                    await self._send_ws_json(data)
                    continue
                if kind == "drain_stop":
                    # Wait for pre-buffered frames (~240ms) to finish playing on ESP32
                    # so tail syllables are never clipped.
                    await asyncio.sleep((PRE_BUFFER_FRAMES + 2) * AUDIO_FRAME_MS / 1000.0)
                    if turn_id == self._turn_id and not self.aborted and not self.closed:
                        self.speaking = False
                        if self.conn:
                            self.conn.client_is_speaking = False
                        await self._send_ws_json(data)
                        if self.conn and self.conn.close_after_chat:
                            await self.conn.close()
                    continue
                if kind == "audio":
                    if self.aborted or turn_id != active_turn_id:
                        continue
                    if frame_count == 0:
                        start_t = time.monotonic()
                    if frame_count >= PRE_BUFFER_FRAMES:
                        target = start_t + (frame_count - PRE_BUFFER_FRAMES + 1) * (
                            AUDIO_FRAME_MS / 1000.0
                        )
                        delay = target - time.monotonic()
                        if delay > 0:
                            await asyncio.sleep(delay)
                    if self.aborted or turn_id != self._turn_id:
                        continue
                    await self._send_ws_audio_packet(data)
                    frame_count += 1
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.bind(tag=TAG).error(f"[Realtime] 音频流控循环异常: {e}")

    async def emit_user_transcript(self, text: str):
        text = (text or "").strip()
        if not text or self.conn is None:
            return
        logger.bind(tag=TAG).info(f"[Realtime] User ASR: {text}")
        self.conn.dialogue.put(Message(role="user", content=text))
        if self.conn.report_asr_enable:
            enqueue_asr_report(self.conn, text, [])
        await self._send_ws_json(
            {
                "type": "stt",
                "text": text,
                "session_id": self.conn.session_id,
            }
        )

    async def emit_emotion(self, emotion: str = "neutral"):
        if self.conn is None:
            return
        await self._send_ws_json(
            {
                "type": "llm",
                "emotion": emotion,
                "session_id": self.conn.session_id,
            }
        )

    async def emit_assistant_transcript_delta(self, delta: str):
        if not delta or self.conn is None or self.aborted:
            return
        self._subtitle_buf += delta
        # Flush on natural sentence punctuation or when buffer gets long
        if (
            any(p in self._subtitle_buf for p in ("。", "！", "？", "，", "；", "\n", "!", "?", "."))
            and len(self._subtitle_buf) >= 6
        ) or len(self._subtitle_buf) >= 24:
            clean = textUtils.check_emoji(self._subtitle_buf.strip())
            self._subtitle_buf = ""
            if clean:
                await self._send_queue.put(
                    (
                        "json",
                        self._turn_id,
                        {
                            "type": "tts",
                            "state": "sentence_start",
                            "text": clean,
                            "session_id": self.conn.session_id,
                        },
                    )
                )

    async def emit_audio_pcm(self, pcm_bytes: bytes, src_rate: int = 24000):
        if not pcm_bytes or self.conn is None or self.closed:
            return
        # New model turn automatically clears stale abort state once upstream starts new speech
        if not self.speaking:
            self.aborted = False
            self.speaking = True
            self.conn.client_abort = False
            self.conn.client_is_speaking = True
            self._turn_id += 1
            self.conn.sentence_id = uuid.uuid4().hex
            await self._send_queue.put(("reset", self._turn_id, None))
            await self._send_queue.put(
                (
                    "json",
                    self._turn_id,
                    {
                        "type": "tts",
                        "state": "start",
                        "session_id": self.conn.session_id,
                    },
                )
            )

        if self.aborted:
            return

        if src_rate != self._out_sample_rate:
            pcm_bytes = resample_pcm16(pcm_bytes, src_rate, self._out_sample_rate)

        self._out_pcm_buf.extend(pcm_bytes)
        while len(self._out_pcm_buf) >= self._out_frame_bytes:
            chunk = bytes(self._out_pcm_buf[: self._out_frame_bytes])
            del self._out_pcm_buf[: self._out_frame_bytes]
            if self.conn.audio_format == "pcm":
                pkt = chunk
            else:
                pkt = await asyncio.to_thread(
                    self._opus_encoder.encode, chunk, self._out_frame_samples
                )
            await self._send_queue.put(("audio", self._turn_id, pkt))

    async def emit_upstream_interrupted(self, partial_text: str = ""):
        logger.bind(tag=TAG).info("[Realtime] 模型端触发打断 (interrupted)")
        if partial_text.strip() and self.conn is not None:
            self.conn.dialogue.put(Message(role="assistant", content=partial_text.strip()))
        self._turn_id += 1
        self._out_pcm_buf.clear()
        self._subtitle_buf = ""
        self._flush_send_queue()
        if self.speaking and self.conn is not None:
            self.speaking = False
            self.conn.client_is_speaking = False
            await self._send_ws_json(
                {
                    "type": "tts",
                    "state": "stop",
                    "session_id": self.conn.session_id,
                }
            )
        self.aborted = False

    async def emit_turn_complete(self, full_assistant_text: str = ""):
        if full_assistant_text.strip() and self.conn is not None:
            logger.bind(tag=TAG).info(f"[Realtime] Assistant: {full_assistant_text.strip()}")
            self.conn.dialogue.put(
                Message(role="assistant", content=full_assistant_text.strip())
            )
            if self.conn.report_tts_enable:
                enqueue_tts_report(self.conn, full_assistant_text.strip(), [])

        if self.aborted:
            self._out_pcm_buf.clear()
            self._subtitle_buf = ""
            self.aborted = False
            return

        if self._subtitle_buf.strip() and self.conn is not None:
            clean = textUtils.check_emoji(self._subtitle_buf.strip())
            self._subtitle_buf = ""
            if clean:
                await self._send_queue.put(
                    (
                        "json",
                        self._turn_id,
                        {
                            "type": "tts",
                            "state": "sentence_start",
                            "text": clean,
                            "session_id": self.conn.session_id,
                        },
                    )
                )

        if len(self._out_pcm_buf) > 0 and self.conn is not None:
            self._out_pcm_buf.extend(
                b"\x00" * (self._out_frame_bytes - len(self._out_pcm_buf))
            )
            chunk = bytes(self._out_pcm_buf)
            self._out_pcm_buf.clear()
            if self.conn.audio_format == "pcm":
                pkt = chunk
            else:
                pkt = await asyncio.to_thread(
                    self._opus_encoder.encode, chunk, self._out_frame_samples
                )
            await self._send_queue.put(("audio", self._turn_id, pkt))

        if self.speaking and self.conn is not None:
            await self._send_queue.put(
                (
                    "drain_stop",
                    self._turn_id,
                    {
                        "type": "tts",
                        "state": "stop",
                        "session_id": self.conn.session_id,
                    },
                )
            )

    # ================= Subclass hooks =================
    @abstractmethod
    async def _connect_upstream(self):
        pass

    @abstractmethod
    async def _disconnect_upstream(self):
        pass

    @abstractmethod
    async def _send_upstream_pcm16k(self, pcm_16k: bytes):
        pass

    @abstractmethod
    async def _send_upstream_audio_end(self):
        pass

    @abstractmethod
    async def send_text_turn(self, text: str):
        pass

    async def _send_upstream_cancel(self):
        pass
