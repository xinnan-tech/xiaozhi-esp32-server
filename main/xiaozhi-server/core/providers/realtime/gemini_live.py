import asyncio
import os
from typing import Any, Dict, List, Optional

from google import genai
from google.genai import types

from config.logger import setup_logging
from .base import RealtimeProviderBase

TAG = __name__
logger = setup_logging()


def _as_bool(val: Any, default: bool = False) -> bool:
    if isinstance(val, bool):
        return val
    if val is None:
        return default
    return str(val).strip().lower() in ("1", "true", "yes", "on")


def _convert_openai_tools_to_gemini(
    openai_tools: List[Dict[str, Any]],
) -> List[types.FunctionDeclaration]:
    declarations: List[types.FunctionDeclaration] = []
    for item in openai_tools:
        fn = item.get("function") or {}
        name = fn.get("name")
        if not name:
            continue
        params = fn.get("parameters")
        try:
            declarations.append(
                types.FunctionDeclaration(
                    name=name,
                    description=fn.get("description") or name,
                    parameters_json_schema=params if isinstance(params, dict) else None,
                )
            )
        except Exception as e:
            logger.bind(tag=TAG).debug(f"跳过不兼容的工具schema {name}: {e}")
    return declarations


class RealtimeProvider(RealtimeProviderBase):
    """Google Gemini Live end-to-end speech-to-speech provider."""

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.api_key = str(config.get("api_key", "")).strip()
        self.model_name = str(config.get("model_name") or "gemini-4-live").strip()
        self.voice = str(config.get("voice") or "Aoede").strip()
        self.api_version = str(config.get("api_version") or "v1alpha").strip()
        self.enable_google_search = _as_bool(
            config.get("enable_google_search"), default=False
        )
        self.http_proxy = str(config.get("http_proxy") or "").strip()
        self.https_proxy = str(config.get("https_proxy") or "").strip()

        self._session_cm = None
        self._live_session = None
        self._recv_task: Optional[asyncio.Task] = None

    def _build_live_config(self) -> types.LiveConnectConfig:
        tools_list: List[types.Tool] = []
        if self.enable_google_search:
            tools_list.append(types.Tool(google_search=types.GoogleSearch()))
        else:
            # Note: combining GoogleSearch + FunctionDeclarations can be rejected on some Live models,
            # so register device MCP & server plugin functions when GoogleSearch is disabled.
            openai_tools = self.collect_tools_schema()
            fn_decls = _convert_openai_tools_to_gemini(openai_tools)
            if fn_decls:
                tools_list.append(types.Tool(function_declarations=fn_decls))
                logger.bind(tag=TAG).info(
                    f"[GeminiLive] 已注册 {len(fn_decls)} 个工具到实时会话"
                )

        return types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            system_instruction=types.Content(
                parts=[types.Part(text=self.build_system_prompt())]
            ),
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name=self.voice
                    )
                )
            ),
            tools=tools_list if tools_list else None,
            output_audio_transcription=types.AudioTranscriptionConfig(),
            input_audio_transcription=types.AudioTranscriptionConfig(),
        )

    async def _connect_upstream(self):
        if not self.api_key or "你" in self.api_key:
            raise ValueError("Gemini Live API Key 未配置，请在配置中填入有效的 api_key")

        if self.http_proxy:
            os.environ.setdefault("HTTP_PROXY", self.http_proxy)
        if self.https_proxy:
            os.environ.setdefault("HTTPS_PROXY", self.https_proxy)

        client = genai.Client(
            api_key=self.api_key,
            http_options={"api_version": self.api_version},
        )
        live_cfg = self._build_live_config()
        last_err = None
        for attempt in range(1, 4):
            try:
                logger.bind(tag=TAG).info(
                    f"[GeminiLive] 正在连接(第{attempt}次) model={self.model_name} voice={self.voice} search={self.enable_google_search}"
                )
                self._session_cm = client.aio.live.connect(
                    model=self.model_name, config=live_cfg
                )
                self._live_session = await self._session_cm.__aenter__()
                logger.bind(tag=TAG).info(f"[GeminiLive] 实时会话已建立: {self.model_name}")
                self._recv_task = asyncio.create_task(self._receive_loop())
                return
            except (ConnectionResetError, TimeoutError, OSError) as e:
                last_err = e
                logger.bind(tag=TAG).warning(
                    f"[GeminiLive] 第{attempt}次连接闪断({type(e).__name__}: {e})，准备重试..."
                )
                self._session_cm = None
                self._live_session = None
                if attempt < 3 and not self.closed:
                    await asyncio.sleep(0.5)
        raise last_err if last_err else RuntimeError("GeminiLive 连接失败")

    async def _disconnect_upstream(self):
        if self._recv_task and not self._recv_task.done():
            self._recv_task.cancel()
            try:
                await self._recv_task
            except asyncio.CancelledError:
                pass
        if self._session_cm is not None:
            try:
                await self._session_cm.__aexit__(None, None, None)
            except Exception as e:
                logger.bind(tag=TAG).debug(f"[GeminiLive] 关闭会话异常: {e}")
            self._session_cm = None
            self._live_session = None

    async def _send_upstream_pcm16k(self, pcm_16k: bytes):
        if self._live_session is None or self.closed:
            return
        try:
            await self._live_session.send_realtime_input(
                audio=types.Blob(data=pcm_16k, mime_type="audio/pcm;rate=16000")
            )
        except Exception as e:
            logger.bind(tag=TAG).warning(f"[GeminiLive] 上行音频发送失败: {e}")

    async def _send_upstream_audio_end(self):
        if self._live_session is None or self.closed:
            return
        try:
            await self._live_session.send_realtime_input(audio_stream_end=True)
        except Exception:
            pass

    async def send_text_turn(self, text: str):
        if self._live_session is None or self.closed or not text:
            return
        try:
            await self._live_session.send_client_content(
                turns=types.Content(role="user", parts=[types.Part(text=text)]),
                turn_complete=True,
            )
        except Exception as e:
            logger.bind(tag=TAG).warning(f"[GeminiLive] 发送文本触发失败: {e}")

    async def _handle_tool_call(self, tool_call):
        if self._live_session is None or not getattr(tool_call, "function_calls", None):
            return
        responses: List[types.FunctionResponse] = []
        for fc in tool_call.function_calls:
            result_text = await self.execute_tool_call(fc.name, fc.args or {})
            responses.append(
                types.FunctionResponse(
                    id=fc.id,
                    name=fc.name,
                    response={"result": result_text},
                )
            )
        if responses and not self.closed:
            try:
                await self._live_session.send_tool_response(
                    function_responses=responses
                )
            except Exception as e:
                logger.bind(tag=TAG).error(f"[GeminiLive] 回传工具结果失败: {e}")

    async def _receive_loop(self):
        user_turn_buf = ""
        assistant_turn_buf = ""
        try:
            while not self.closed and self._live_session is not None:
                async for msg in self._live_session.receive():
                    if self.closed:
                        break

                    if getattr(msg, "tool_call", None):
                        asyncio.create_task(self._handle_tool_call(msg.tool_call))
                        continue

                    sc = getattr(msg, "server_content", None)
                    if not sc:
                        continue

                    if sc.input_transcription and sc.input_transcription.text:
                        user_turn_buf += sc.input_transcription.text

                    if sc.output_transcription and sc.output_transcription.text:
                        if user_turn_buf.strip():
                            await self.emit_user_transcript(user_turn_buf)
                            user_turn_buf = ""
                        t = sc.output_transcription.text
                        assistant_turn_buf += t
                        await self.emit_assistant_transcript_delta(t)

                    if sc.interrupted:
                        await self.emit_upstream_interrupted(assistant_turn_buf)
                        assistant_turn_buf = ""
                        continue

                    if sc.model_turn and sc.model_turn.parts:
                        if user_turn_buf.strip():
                            await self.emit_user_transcript(user_turn_buf)
                            user_turn_buf = ""
                        for part in sc.model_turn.parts:
                            if part.inline_data and part.inline_data.data:
                                await self.emit_audio_pcm(
                                    part.inline_data.data, src_rate=24000
                                )

                    if sc.turn_complete:
                        if user_turn_buf.strip():
                            await self.emit_user_transcript(user_turn_buf)
                            user_turn_buf = ""
                        await self.emit_turn_complete(assistant_turn_buf)
                        assistant_turn_buf = ""
        except asyncio.CancelledError:
            pass
        except Exception as e:
            if not self.closed:
                logger.bind(tag=TAG).error(
                    f"[GeminiLive] 下行接收循环断开: {type(e).__name__}: {e}"
                )
