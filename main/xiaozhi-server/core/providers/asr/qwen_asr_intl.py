"""ASR provider for Qwen-Audio ASR over the native multimodal HTTP endpoint.

Unlike the `qwen3_asr_flash` provider (which uses the `dashscope` SDK and uploads
audio to OSS via an upload-certificate), this talks to the native
multimodal-generation endpoint over HTTP and sends the audio as an inline base64
data URI. That upload-certificate flow does not work on dedicated Model Studio
workspaces (e.g. a token-plan at `*.maas.aliyuncs.com`); the inline form does.

Config (data/.config.yaml, under the ASR entry):

    type: qwen_asr_intl
    api_key: <your Model Studio API key>
    model_name: qwen-audio-3.0-asr-flash   # or qwen3-asr-flash
    base_url: https://<workspace>.ap-southeast-1.maas.aliyuncs.com/api/v1
    language: en          # becomes language_hints: ["en"]
    sample_rate: 16000
    enable_itn: true

It is a new provider file (xiaozhi's drop-in plugin pattern), so it does not
modify any upstream code.
"""

import os
import base64
from typing import Optional, Tuple, List

import httpx

from config.logger import setup_logging
from core.providers.asr.base import ASRProviderBase
from core.providers.asr.dto.dto import InterfaceType

tag = __name__
logger = setup_logging()

# Native multimodal endpoint (DashScope). A token-plan uses a dedicated
# workspace (e.g. token-plan.ap-southeast-1.maas.aliyuncs.com); China accounts
# use dashscope.aliyuncs.com and international ones dashscope-intl.aliyuncs.com.
_DEFAULT_BASE_URL = "https://dashscope.aliyuncs.com/api/v1"
_GENERATION_PATH = "/services/aigc/multimodal-generation/generation"


class ASRProvider(ASRProviderBase):
    def __init__(self, config: dict, delete_audio_file: bool):
        super().__init__()
        # Audio sent as a file; non-streaming text output.
        self.interface_type = InterfaceType.NON_STREAM

        self.api_key = config.get("api_key")
        if not self.api_key:
            raise ValueError("qwen_asr_intl requires api_key")

        self.model_name = config.get("model_name", "qwen3-asr-flash")
        self.output_dir = config.get("output_dir", "./audio_output")
        self.delete_audio_file = delete_audio_file

        # base_url of the native HTTP endpoint. Accepts:
        #   - explicit base_url / base_http_api_url (e.g. a token-plan workspace)
        #   - region: international  -> dashscope-intl
        base_url = config.get("base_url") or config.get("base_http_api_url")
        if not base_url and config.get("region") in ("international", "intl"):
            base_url = "https://dashscope-intl.aliyuncs.com/api/v1"
        self.base_url = (base_url or _DEFAULT_BASE_URL).rstrip("/")

        # Language hint (language_hints). Accepts a single string ("en") or a list.
        lang = config.get("language")
        if isinstance(lang, str):
            self.language_hints = [lang]
        elif isinstance(lang, list):
            self.language_hints = lang
        else:
            self.language_hints = None

        self.sample_rate = config.get("sample_rate", 16000)
        self.enable_itn = config.get("enable_itn", True)

        os.makedirs(self.output_dir, exist_ok=True)

    def prefers_temp_file(self) -> bool:
        return True

    def requires_file(self) -> bool:
        return True

    async def speech_to_text(
        self, opus_data: List[bytes], session_id: str, artifacts=None
    ) -> Tuple[Optional[str], Optional[str]]:
        """Convert audio to text via the native multimodal endpoint."""
        file_path = None
        try:
            if artifacts is None:
                return "", None
            temp_file_path = artifacts.temp_path
            file_path = artifacts.file_path
            if not temp_file_path:
                return "", file_path

            audio_format = os.path.splitext(temp_file_path)[1].lstrip(".").lower() or "wav"
            with open(temp_file_path, "rb") as f:
                b64 = base64.b64encode(f.read()).decode()

            parameters = {"format": audio_format, "sample_rate": self.sample_rate}
            if self.language_hints:
                parameters["language_hints"] = self.language_hints
            if self.enable_itn:
                parameters["enable_itn"] = True

            body = {
                "model": self.model_name,
                "input": {
                    "messages": [
                        {
                            "role": "user",
                            "content": [
                                {
                                    "type": "input_audio",
                                    "input_audio": {
                                        "data": f"data:audio/{audio_format};base64,{b64}"
                                    },
                                }
                            ],
                        }
                    ]
                },
                "parameters": parameters,
            }

            url = self.base_url + _GENERATION_PATH
            headers = {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            }

            async with httpx.AsyncClient(timeout=30) as client:
                resp = await client.post(url, headers=headers, json=body)

            if resp.status_code != 200:
                logger.bind(tag=tag).error(
                    f"语音识别失败: HTTP {resp.status_code} {resp.text[:300]}"
                )
                return "", file_path

            data = resp.json()
            output = data.get("output", {}) or {}
            # The response may arrive as output.text or output.sentence.text
            text = output.get("text")
            if not text:
                sentence = output.get("sentence") or {}
                if isinstance(sentence, list):
                    text = " ".join(s.get("text", "") for s in sentence)
                elif isinstance(sentence, dict):
                    text = sentence.get("text", "")

            return (text or "").strip(), file_path

        except Exception as e:
            logger.bind(tag=tag).error(f"语音识别失败: {e}")
            return "", file_path
