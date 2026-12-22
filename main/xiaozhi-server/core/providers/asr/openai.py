import time
import os
from config.logger import setup_logging
from typing import Optional, Tuple, List
from core.providers.asr.dto.dto import InterfaceType
from core.providers.asr.base import ASRProviderBase
from core.providers.asr.http_client import AsyncHttpClientMixin

TAG = __name__
logger = setup_logging()


class ASRProvider(AsyncHttpClientMixin, ASRProviderBase):
    def __init__(self, config: dict, delete_audio_file: bool):
        self.interface_type = InterfaceType.NON_STREAM
        self.api_key = config.get("api_key")
        self.api_url = config.get("base_url")
        self.model = config.get("model_name")        
        self.output_dir = config.get("output_dir")
        self.delete_audio_file = delete_audio_file

        os.makedirs(self.output_dir, exist_ok=True)

    def requires_file(self) -> bool:
        return True

    async def speech_to_text(self, opus_data: List[bytes], session_id: str, artifacts=None) -> Tuple[Optional[str], Optional[str]]:
        file_path = None
        try:
            if artifacts is None:
                return "", None
            file_path = artifacts.file_path
                
            logger.bind(tag=TAG).info(f"file path: {file_path}")
            headers = {
                "Authorization": f"Bearer {self.api_key}",
            }
            
            # 使用data参数传递模型名称
            data = {
                "model": self.model
            }


            # 读取快照后上传，避免直接传递文件句柄
            with open(file_path, "rb") as audio_file:
                files = {"file": (os.path.basename(file_path), audio_file.read())}

            start_time = time.monotonic()
            client = await self._get_http_client()
            response = await client.post(
                self.api_url, files=files, data=data, headers=headers
            )
            logger.bind(tag=TAG).debug(
                f"语音识别耗时: {time.monotonic() - start_time:.3f}s"
            )

            if response.status_code == 200:
                text = response.json().get("text", "")
                return text, file_path
            else:
                raise Exception(f"API请求失败: {response.status_code} - {response.text}")
                
        except Exception as e:
            logger.bind(tag=TAG).error(f"语音识别失败: {e}")
            return "", None

    async def close(self):
        await self._close_http_client()
