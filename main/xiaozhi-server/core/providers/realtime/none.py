from typing import Any, Dict

from .base import RealtimeProviderBase


class RealtimeProvider(RealtimeProviderBase):
    """Disabled realtime provider (default cascade mode: VAD + ASR + LLM + TTS)."""

    is_realtime = False

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)

    def is_enabled(self) -> bool:
        return False

    async def _connect_upstream(self):
        pass

    async def _disconnect_upstream(self):
        pass

    async def _send_upstream_pcm16k(self, pcm_16k: bytes):
        pass

    async def _send_upstream_audio_end(self):
        pass

    async def send_text_turn(self, text: str):
        pass
