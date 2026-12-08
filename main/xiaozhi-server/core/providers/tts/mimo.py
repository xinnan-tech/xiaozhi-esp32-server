import asyncio
import base64
import hashlib
import io
import json
import wave
from pathlib import Path

import httpx
from pydub.utils import audioop

from config.logger import setup_logging
from core.providers.tts.base import TTSProviderBase
from core.providers.tts.dto.dto import InterfaceType, SentenceType
from core.utils.opus_encoder_utils import OpusEncoderUtils
from core.utils.tts import MarkdownCleaner
from core.utils.util import check_model_key, pcm_to_data_stream

logger = setup_logging()
TAG = __name__
PRESET_MODEL = "mimo-v2.5-tts"
VOICE_DESIGN_MODEL = "mimo-v2.5-tts-voicedesign"
PCM_SAMPLE_RATE = 24000
FRAME_MS = 60


class TTSProvider(TTSProviderBase):
    TTS_PARAM_CONFIG = (("ttsVolume", "volume_gain", 0.0, 2.0, 1.0, None),)

    def __init__(self, config, delete_audio_file):
        super().__init__(config, delete_audio_file)
        if self.delete_audio_file:
            self.interface_type = InterfaceType.SINGLE_STREAM
        self.api_key = config.get("api_key")
        self.api_url = config.get("api_url") or "https://api.xiaomimimo.com/v1/chat/completions"
        self.model = (config.get("model") or PRESET_MODEL).strip()
        voice = (config.get("private_voice", config.get("voice")) or "").strip()
        description = (config.get("voice_description") or "").strip()
        if self.model == PRESET_MODEL and description and not voice:
            self.model = VOICE_DESIGN_MODEL
        self.voice = voice or "mimo_default"
        self.style = description or (config.get("style") or "").strip()
        try:
            volume = float(config.get("volume", 50))
        except (TypeError, ValueError, OverflowError):
            volume = 50
        self.volume_gain = volume / 50 if 0 <= volume <= 100 else 1.0
        if config.get("ttsVolume") is not None:
            self._apply_percentage_params(config)
        identity = json.dumps((self.api_url, self.model, self.voice, self.style, self.volume_gain))
        self.wakeup_voice = f"mimo-{hashlib.sha256(identity.encode()).hexdigest()}"
        if message := check_model_key("TTS", self.api_key):
            logger.bind(tag=TAG).error(message)

    def _payload(self, text, *, stream):
        if not self.api_key:
            raise ValueError("MiMo TTS 需要配置 API Key")
        if self.model == VOICE_DESIGN_MODEL and not self.style:
            raise ValueError("MiMo 音色设计需要填写声音描述")
        messages = []
        if self.style:
            messages.append({"role": "user", "content": self.style})
        messages.append({"role": "assistant", "content": text})
        audio = {"format": "pcm16" if stream else "wav"}
        if self.model != VOICE_DESIGN_MODEL:
            audio["voice"] = self.voice
        return {"model": self.model, "messages": messages, "audio": audio, "stream": stream}

    async def text_to_speak(self, text, output_file):
        payload = self._payload(text, stream=False)
        async with httpx.AsyncClient(timeout=self.tts_timeout) as client:
            response = await client.post(self.api_url, json=payload, headers={"api-key": self.api_key})
            response.raise_for_status()
        encoded = response.json()["choices"][0]["message"]["audio"]["data"]
        audio = base64.b64decode(encoded, validate=True)
        if self.volume_gain != 1.0:
            adjusted = io.BytesIO()
            with wave.open(io.BytesIO(audio), "rb") as source, wave.open(adjusted, "wb") as target:
                target.setparams(source.getparams())
                samples = source.readframes(source.getnframes())
                target.writeframes(audioop.mul(samples, source.getsampwidth(), self.volume_gain))
            audio = adjusted.getvalue()
        if output_file:
            Path(output_file).write_bytes(audio)
            return None
        return audio

    async def _stream_pcm(self, text, on_pcm):
        payload = self._payload(text, stream=True)
        headers = {"api-key": self.api_key, "Accept": "text/event-stream"}
        received = complete = False
        remainder = b""
        async with httpx.AsyncClient(timeout=self.tts_timeout) as client:
            async with client.stream("POST", self.api_url, json=payload, headers=headers) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        complete = True
                        break
                    if not data:
                        continue
                    event = json.loads(data)
                    if event.get("error"):
                        raise RuntimeError("MiMo TTS 返回流式错误")
                    choices = event.get("choices") or []
                    if not choices:
                        continue
                    choice = choices[0]
                    audio = (choice.get("delta") or {}).get("audio") or {}
                    if encoded := audio.get("data"):
                        pcm = remainder + base64.b64decode(encoded, validate=True)
                        end = len(pcm) - len(pcm) % 2
                        remainder = pcm[end:]
                        if end:
                            on_pcm(pcm[:end])
                            received = True
                    if reason := choice.get("finish_reason"):
                        if reason != "stop":
                            raise RuntimeError("MiMo TTS 提前终止合成")
                        complete = True
                        break
        if not received or not complete or remainder:
            raise RuntimeError("MiMo TTS 返回的 PCM 音频不完整")

    def to_tts_stream(self, text, opus_handler=None):
        if not self.delete_audio_file:
            return super().to_tts_stream(text, opus_handler)

        spoken_text = MarkdownCleaner.clean_markdown(text).strip()
        if self._correct_words_pattern:
            spoken_text = self._correct_words_pattern.sub(
                lambda match: self.correct_words[match.group(0)], spoken_text
            )
        conn = self.conn
        sentence_id = getattr(self, "current_sentence_id", conn.sentence_id)

        def is_current():
            return sentence_id == conn.sentence_id and not conn.client_abort and not conn.stop_event.is_set()

        if not spoken_text or not is_current():
            return

        sample_rate = conn.sample_rate
        is_opus = getattr(conn, "audio_format", "opus") != "pcm"
        encoder = OpusEncoderUtils(sample_rate, channels=1, frame_size_ms=FRAME_MS) if is_opus else None
        frame_bytes = sample_rate * FRAME_MS // 1000 * 2
        pcm_buffer = bytearray()
        rate_state = None
        started = False

        def send_subtitle():
            self.tts_audio_queue.put((SentenceType.FIRST, None, text, sentence_id))

        def send_frame(frame):
            nonlocal started
            if not is_current():
                return
            if not started:
                send_subtitle()
                started = True
            (opus_handler or self.handle_opus)(frame)

        def encode(pcm, *, final=False):
            nonlocal rate_state
            if not is_current():
                return
            if pcm and sample_rate != PCM_SAMPLE_RATE:
                pcm, rate_state = audioop.ratecv(pcm, 2, 1, PCM_SAMPLE_RATE, sample_rate, rate_state)
            if pcm and self.volume_gain != 1.0:
                pcm = audioop.mul(pcm, 2, self.volume_gain)
            if encoder:
                encoder.encode_pcm_to_opus_stream(pcm, final, send_frame)
            else:
                pcm_buffer.extend(pcm)
                end = len(pcm_buffer) if final else len(pcm_buffer) // frame_bytes * frame_bytes
                if end:
                    pcm_to_data_stream(pcm_buffer[:end], False, send_frame, sample_rate)
                    del pcm_buffer[:end]

        async def play():
            task = asyncio.create_task(self._stream_pcm(spoken_text, encode))
            try:
                while is_current():
                    done, _ = await asyncio.wait((task,), timeout=0.1)
                    if done:
                        task.result()
                        encode(b"", final=True)
                        return
            finally:
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

        try:
            asyncio.run(play())
        except Exception as exc:
            logger.bind(tag=TAG).warning(f"MiMo TTS 流式合成失败: {type(exc).__name__}: {exc}")
            if not started and is_current():
                send_subtitle()
        finally:
            if encoder:
                encoder.close()
