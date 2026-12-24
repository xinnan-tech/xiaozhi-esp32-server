from typing import Optional, Tuple, List
import os
from config.logger import setup_logging
from core.providers.asr.base import ASRProviderBase
from core.providers.asr.dto.dto import InterfaceType
from core.providers.asr.http_client import AsyncHttpClientMixin
from core.providers.asr.utils import AliyunTokenMixin

TAG = __name__
logger = setup_logging()


class ASRProvider(AsyncHttpClientMixin, AliyunTokenMixin, ASRProviderBase):
    _http_follow_redirects = False

    def __init__(self, config: dict, delete_audio_file: bool):
        super().__init__()
        self.interface_type = InterfaceType.NON_STREAM
        """阿里云ASR初始化"""
        # 新增空值判断逻辑
        self.access_key_id = config.get("access_key_id")
        self.access_key_secret = config.get("access_key_secret")

        self.app_key = config.get("appkey")
        self.host = "nls-gateway-cn-shanghai.aliyuncs.com"
        self.base_url = f"https://{self.host}/stream/v1/asr"
        self.sample_rate = 16000
        self.format = "wav"
        self.output_dir = config.get("output_dir", "./audio_output")
        self.delete_audio_file = delete_audio_file
        self.token = None
        self.expire_time = None
        if not (self.access_key_id and self.access_key_secret):
            self.token = config.get("token")

        os.makedirs(self.output_dir, exist_ok=True)

    def _construct_request_url(self) -> str:
        """构造请求URL，包含参数"""
        request = f"{self.base_url}?appkey={self.app_key}"
        request += f"&format={self.format}"
        request += f"&sample_rate={self.sample_rate}"
        request += "&enable_punctuation_prediction=true"
        request += "&enable_inverse_text_normalization=true"
        request += "&enable_voice_detection=false"
        return request

    async def _send_request(self, pcm_data: bytes) -> Optional[str]:
        """发送请求到阿里云ASR服务"""
        try:
            headers = {
                "X-NLS-Token": self.token,
                "Content-type": "application/octet-stream",
            }
            client = await self._get_http_client()
            response = await client.post(
                self._construct_request_url(),
                headers=headers,
                content=pcm_data,
            )

            try:
                body_json = response.json()
                status = body_json.get("status")

                if status == 20000000:
                    result = body_json.get("result", "")
                    logger.bind(tag=TAG).debug(f"ASR结果: {result}")
                    return result
                else:
                    logger.bind(tag=TAG).error(f"ASR失败，状态码: {status}")
                    return None

            except ValueError:
                logger.bind(tag=TAG).error("响应不是JSON格式")
                return None

        except Exception as e:
            logger.bind(tag=TAG).error(f"ASR请求失败: {e}", exc_info=True)
            return None

    async def speech_to_text(
        self, opus_data: List[bytes], session_id: str, artifacts=None
    ) -> Tuple[Optional[str], Optional[str]]:
        """将语音数据转换为文本"""
        try:
            if artifacts is None:
                return "", None
            if self.access_key_id and self.access_key_secret and (
                not self.token or self._is_token_expired()
            ):
                logger.bind(tag=TAG).warning("Token为空或已过期，正在自动刷新...")
                await self._refresh_token()
            # 发送请求并获取文本
            text = await self._send_request(artifacts.pcm_bytes)

            if text:
                return text, artifacts.file_path

            return "", artifacts.file_path

        except Exception as e:
            logger.bind(tag=TAG).error(f"语音识别失败: {e}", exc_info=True)
            return "", None

    async def close(self):
        await self._close_http_client()
