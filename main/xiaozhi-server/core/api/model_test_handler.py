import asyncio
import base64
import hashlib
import hmac
import io
import os
import time
import threading
import uuid
from collections import deque
from types import SimpleNamespace

from aiohttp import web


MAX_AUDIO_BYTES = 5 * 1024 * 1024
MAX_TEXT_LENGTH = 2000


class ModelTestHandler:
    def __init__(self, config):
        self.config = config
        self.semaphore = asyncio.Semaphore(4)

    def _authorized(self, request):
        secret = self.config.get("manager-api", {}).get("secret")
        if not isinstance(secret, str) or not secret.strip() or "你的" in secret:
            return False
        expected = hmac.new(secret.encode(), b"model-test:v1", hashlib.sha256).hexdigest()
        supplied = request.headers.get("Authorization", "")
        return hmac.compare_digest(supplied.encode(), f"Bearer {expected}".encode())

    async def post(self, request):
        if not self._authorized(request):
            raise web.HTTPForbidden()
        if self.semaphore.locked():
            raise web.HTTPServiceUnavailable(text="模型测试繁忙，请稍后重试")
        async with self.semaphore:
            try:
                payload = await request.json()
                model_type = payload.get("modelType")
                provider_type = payload.get("providerType")
                model_config = payload.get("config")
                if model_type not in {"vad", "asr", "llm", "tts", "intent"}:
                    raise web.HTTPBadRequest(text="不支持的模型类别")
                if not isinstance(provider_type, str) or not provider_type.isidentifier():
                    raise web.HTTPBadRequest(text="模型供应器配置无效")
                if not isinstance(model_config, dict):
                    raise web.HTTPBadRequest(text="模型配置无效")
                started = time.monotonic()
                if model_type == "llm":
                    result = await self._test_llm(provider_type, model_config, payload)
                elif model_type == "intent":
                    from core.api.intent_test import test_intent

                    result = await test_intent(provider_type, payload)
                elif model_type == "tts":
                    result = await self._test_tts(provider_type, model_config, payload)
                else:
                    audio = self._audio_payload(payload)
                    result = await (self._test_vad(model_config, audio) if model_type == "vad"
                                    else self._test_asr(provider_type, model_config, audio))
                result["elapsedMs"] = round((time.monotonic() - started) * 1000)
                return web.json_response(result)
            except web.HTTPException as error:
                return web.json_response({"message": error.text}, status=error.status)
            except asyncio.TimeoutError:
                return web.json_response({"message": "模型测试超时"}, status=504)
            except Exception:
                return web.json_response({"message": "模型调用失败，请检查供应器配置及服务日志"}, status=502)

    @staticmethod
    def _audio_payload(payload):
        encoded = payload.get("audio")
        if not isinstance(encoded, str):
            raise web.HTTPBadRequest(text="请先选择测试音频")
        try:
            audio = base64.b64decode(encoded, validate=True)
        except (ValueError, base64.binascii.Error):
            raise web.HTTPBadRequest(text="音频数据格式无效") from None
        if not audio or len(audio) > MAX_AUDIO_BYTES:
            raise web.HTTPRequestEntityTooLarge(max_size=MAX_AUDIO_BYTES, actual_size=len(audio))
        return audio

    async def _test_llm(self, provider_type, model_config, payload):
        question = payload.get("text", "")
        if not isinstance(question, str) or not question.strip() or len(question) > MAX_TEXT_LENGTH:
            raise web.HTTPBadRequest(text="请输入不超过2000字的测试问题")
        from core.utils.llm import create_instance

        provider = create_instance(provider_type, model_config)

        def call():
            return provider.response_no_stream("请简洁准确地回答用户问题。", question.strip())

        text = await asyncio.wait_for(asyncio.to_thread(call), timeout=60)
        return {"text": text}

    async def _test_tts(self, provider_type, model_config, payload):
        text = payload.get("text", "")
        if not isinstance(text, str) or not text.strip() or len(text) > MAX_TEXT_LENGTH:
            raise web.HTTPBadRequest(text="请输入不超过2000字的试听文本")
        from core.utils.tts import create_instance

        config = dict(model_config)
        config["output_dir"] = "tmp/"
        provider = create_instance(provider_type, config, True)
        if getattr(provider, "conn", None) is None:
            provider.conn = SimpleNamespace(sample_rate=16000, audio_format="pcm", stop_event=threading.Event(),
                                            client_abort=False, headers={}, sentence_id="model-test")
        if getattr(provider, "opus_encoder", None) is None:
            provider.opus_encoder = SimpleNamespace()
        audio = await asyncio.wait_for(asyncio.to_thread(asyncio.run, provider.text_to_speak(text.strip(), None)),
                                       timeout=60)
        if not isinstance(audio, bytes) or not audio or len(audio) > MAX_AUDIO_BYTES:
            raise web.HTTPBadGateway(text="合成结果为空或超过5MB")
        return {"audio": base64.b64encode(audio).decode("ascii"), "audioType": provider.audio_file_type}

    async def _test_asr(self, provider_type, model_config, audio):
        from pydub import AudioSegment
        from core.utils.asr import create_instance

        pcm_audio = AudioSegment.from_file(io.BytesIO(audio)).set_channels(1).set_frame_rate(16000).set_sample_width(2)
        pcm = pcm_audio.raw_data
        if not pcm:
            raise web.HTTPBadRequest(text="音频内容为空")
        config = dict(model_config)
        config["output_dir"] = "tmp/"
        os.makedirs("tmp/", exist_ok=True)
        provider = create_instance(provider_type, config, True)
        text, _ = await asyncio.wait_for(provider.speech_to_text_wrapper([pcm], str(uuid.uuid4())), timeout=60)
        if not text:
            raise web.HTTPBadGateway(text="未识别到语音，请更换清晰音频")
        return {"text": text}

    async def _test_vad(self, model_config, audio):
        from pydub import AudioSegment
        from core.utils.vad import create_instance

        pcm = AudioSegment.from_file(io.BytesIO(audio)).set_channels(1).set_frame_rate(16000).set_sample_width(2).raw_data
        if not pcm:
            raise web.HTTPBadRequest(text="音频内容为空")
        provider = create_instance("silero", model_config)
        conn = SimpleNamespace(client_listen_mode="auto", client_audio_buffer=bytearray(), last_is_voice=False,
                               client_voice_window=deque(maxlen=5), client_have_voice=False,
                               vad_last_voice_time=0, client_voice_stop=False)
        detections = 0
        for offset in range(0, len(pcm), 1024):
            detections += bool(provider.is_vad(conn, pcm[offset:offset + 1024]))
        return {"speechDetected": detections > 0, "speechFrames": detections,
                "totalFrames": (len(pcm) + 1023) // 1024}
