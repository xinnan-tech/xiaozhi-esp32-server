"""PCM 直通分帧器，接口与 OpusEncoderUtils 对齐，供 PCM 连接当作 opus_encoder 使用"""


class PcmFrameEncoder:
    """把 PCM 切成定长帧直接回调，不做编码

    Raises:
        ValueError: 分帧参数无效（每帧字节数 <= 0）
    """

    def __init__(self, sample_rate: int, channels: int = 1, frame_size_ms: int = 60):
        self.sample_rate = sample_rate
        self.channels = channels
        self.frame_size_ms = frame_size_ms
        self.frame_bytes = int(sample_rate * frame_size_ms / 1000) * channels * 2
        if self.frame_bytes <= 0:
            raise ValueError(
                f"无效的 PCM 分帧参数: sample_rate={sample_rate}, "
                f"channels={channels}, frame_size_ms={frame_size_ms} "
                f"(每帧字节数={self.frame_bytes})"
            )
        self.buffer = bytearray()
        self._offset = 0  # 消费游标，不搬移缓冲

    def encode_pcm_to_opus_stream(self, pcm_data, end_of_stream=False, callback=None):
        """按帧回调裸 PCM（方法名与 Opus 编码器一致，便于直接替换）"""
        if pcm_data:
            self.buffer.extend(pcm_data)

        frame_bytes = self.frame_bytes
        buf = self.buffer
        pos = self._offset
        end = len(buf)
        while pos + frame_bytes <= end:
            if callback:
                callback(bytes(buf[pos : pos + frame_bytes]))
            pos += frame_bytes

        # 句尾残量补静音
        if end_of_stream and pos < end:
            frame = bytes(buf[pos:end]) + b"\x00" * (frame_bytes - (end - pos))
            self.buffer.clear()
            self._offset = 0
            if callback:
                callback(frame)
            return

        self._offset = pos
        # 游标过半时收缩缓冲
        if pos and pos * 2 >= len(buf):
            del buf[:pos]
            self._offset = 0

    def reset_state(self):
        self.buffer.clear()
        self._offset = 0

    def close(self):
        self.buffer.clear()
        self._offset = 0

    def encode_pcm_stream(self, pcm_data, end_of_stream=False, callback=None):
        """别名：供 PCM 语义方调用，转发 encode_pcm_to_opus_stream"""
        return self.encode_pcm_to_opus_stream(pcm_data, end_of_stream, callback)
