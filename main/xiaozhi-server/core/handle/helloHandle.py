import time
import json
import uuid
import random
import asyncio
from typing import TYPE_CHECKING
from config.logger import setup_logging

if TYPE_CHECKING:
    from core.connection import ConnectionHandler
from core.utils.dialogue import Message
from core.providers.tts.dto.dto import SentenceType
from core.utils.wakeup_word import WakeupWordsConfig
from core.handle.sendAudioHandle import sendAudioMessage, send_tts_message
from core.handle.reportHandle import pcm_to_wav
from core.providers.tools.device_mcp import (
    MCPClient,
    send_mcp_initialize_message,
    send_mcp_tools_list_request,
)
from core.utils.util import (
    audio_file_to_wav_bytes,
    audio_to_conn_data,
    audio_to_data,
    opus_datas_to_wav_bytes,
    remove_punctuation_and_length,
)

TAG = __name__
_wakeup_logger = setup_logging()

WAKEUP_CONFIG = {
    "refresh_time": 10,
    "responses": [
        "我一直都在呢，您请说。",
        "在的呢，请随时吩咐我。",
        "来啦来啦，请告诉我吧。",
        "您请说，我正听着。",
        "请您讲话，我准备好了。",
        "请您说出指令吧。",
        "我认真听着呢，请讲。",
        "请问您需要什么帮助？",
        "我在这里，等候您的指令。",
    ],
}

# 创建全局的唤醒词配置管理器
wakeup_words_config = WakeupWordsConfig()

# 用于防止并发调用wakeupWordsResponse的锁
_wakeup_response_lock = asyncio.Lock()


async def handleHelloMessage(conn: "ConnectionHandler", msg_json):
    """处理hello消息"""
    audio_params = msg_json.get("audio_params")
    if audio_params:
        # 仅 pcm（web 裸流）切换出帧方式；采样率恒用配置值
        if str(audio_params.get("format") or "").strip().lower() == "pcm":
            conn.audio_format = "pcm"
            # 回显协商结果
            conn.welcome_msg = {
                **conn.welcome_msg,
                "audio_params": {
                    **conn.welcome_msg.get("audio_params", {}),
                    "format": "pcm",
                },
            }
            # conn 未绑定时跳过，open 会按协商格式建
            if conn.tts is not None and conn.tts.conn is not None:
                conn.tts.ensure_encoder()
    features = msg_json.get("features")
    if features:
        conn.logger.bind(tag=TAG).debug(f"客户端特性: {features}")
        conn.features = features
        if features.get("mcp"):
            conn.logger.bind(tag=TAG).debug("客户端支持MCP")
            conn.mcp_client = MCPClient()
        if features.get("aec"):
            conn.logger.bind(tag=TAG).debug("客户端启用了服务端AEC")
            conn.client_aec = True

    await conn.websocket.send(json.dumps(conn.welcome_msg))

    # The device waits for the server hello before processing MCP messages.
    if features and features.get("mcp"):
        asyncio.create_task(send_mcp_initialize_message(conn))
        # 并发预发 tools/list，先于音频流到达
        asyncio.create_task(send_mcp_tools_list_request(conn))


async def checkWakeupWords(conn: "ConnectionHandler", text):
    enable_wakeup_words_response_cache = conn.config[
        "enable_wakeup_words_response_cache"
    ]

    # 等待tts初始化，最多等待3秒
    previous_id = conn.sentence_id
    start_time = time.time()
    while time.time() - start_time < 3:
        if conn.tts:
            break
        await asyncio.sleep(0.1)
    else:
        return False

    if not enable_wakeup_words_response_cache:
        return False

    _, filtered_text = remove_punctuation_and_length(text)
    if filtered_text not in conn.config.get("wakeup_words"):
        return False
    if previous_id != conn.sentence_id:
        return True
    # 先确定唤醒轮次，异步解码和后台收尾都不能认领后续轮次。
    wake_id = uuid.uuid4().hex
    conn.sentence_id = wake_id
    conn.client_abort = False

    conn.just_woken_up = True
    await send_tts_message(conn, "start")
    if conn.client_abort or conn.sentence_id != wake_id:
        return True

    # 获取当前音色
    voice = getattr(conn.tts, "voice", "default")
    if not voice:
        voice = "default"

    # 获取唤醒词回复配置
    response = wakeup_words_config.get_wakeup_response(voice)
    if not response or not response.get("file_path"):
        response = {
            "voice": "default",
            "file_path": "config/assets/wakeup_words_short.wav",
            "time": 0,
            "text": "我在这里哦！",
        }

    # 按连接格式取帧：pcm 出 conn.sample_rate 裸流，opus 出 opus 帧
    audio_packets = await audio_to_conn_data(conn, response.get("file_path"))
    if conn.client_abort or conn.sentence_id != wake_id:
        return True

    # 补充对话
    conn.dialogue.put(Message(role="assistant", content=response.get("text")))
    conn.logger.bind(tag=TAG).info(f"播放唤醒词回复: {response.get('text')}")

    await sendAudioMessage(conn, SentenceType.FIRST, audio_packets, response.get("text"), wake_id)
    asyncio.create_task(_finish_wakeup_reply(conn, wake_id))

    # 检查是否需要更新唤醒词回复
    if time.time() - response.get("time", 0) > WAKEUP_CONFIG["refresh_time"]:
        if not _wakeup_response_lock.locked():
            asyncio.create_task(wakeupWordsResponse(conn))
    return True


async def _finish_wakeup_reply(conn: "ConnectionHandler", wake_id: str):
    """音频发完后补 stop，不阻塞接收循环"""
    try:
        await sendAudioMessage(conn, SentenceType.LAST, [], None, wake_id)
    except asyncio.CancelledError:
        raise
    except Exception as e:
        conn.logger.bind(tag=TAG).error(f"唤醒词回复收尾失败: {e}")


async def wakeupWordsResponse(conn: "ConnectionHandler"):
    if not conn.tts:
        return

    try:
        # 尝试获取锁，如果获取不到就返回
        if not await _wakeup_response_lock.acquire():
            return

        # 从预定义回复列表中随机选择一个回复
        result = random.choice(WAKEUP_CONFIG["responses"])
        if not result or len(result) == 0:
            return

        # 生成TTS音频
        tts_result = await asyncio.to_thread(conn.tts.to_tts, result)
        if not tts_result:
            return

        # 获取当前音色
        voice = getattr(conn.tts, "voice", "default")

        # 文件路径直转目标采样率 wav，跳过 Opus 往返
        if isinstance(tts_result, str):
            wav_bytes = await asyncio.to_thread(
                audio_file_to_wav_bytes, tts_result, conn.sample_rate
            )
        elif getattr(conn, "audio_format", "opus") == "pcm":
            # PCM 客户端的 to_tts 返回裸 PCM 帧
            wav_bytes = pcm_to_wav(conn, tts_result, conn.sample_rate)
        else:
            wav_bytes = opus_datas_to_wav_bytes(
                tts_result, sample_rate=conn.sample_rate
            )
        file_path = wakeup_words_config.generate_file_path(voice)
        with open(file_path, "wb") as f:
            f.write(wav_bytes)
        # 更新配置
        wakeup_words_config.update_wakeup_response(voice, file_path, result)
        # 预编码新文件，下次唤醒直接命中缓存
        await audio_to_conn_data(conn, file_path)
    finally:
        # 确保在任何情况下都释放锁
        if _wakeup_response_lock.locked():
            _wakeup_response_lock.release()


async def preheat_wakeup_audio_cache():
    """启动时预热唤醒词音频的 16k Opus 缓存（PCM 采样率未知，首次现解码）"""
    # tts 未初始化，按常见音色预热
    preheat_voices = ["default", "female-shaonv", "male-qn-jingying"]
    fallback_path = "config/assets/wakeup_words_short.wav"
    for voice in preheat_voices:
        file_path = fallback_path
        try:
            response = wakeup_words_config.get_wakeup_response(voice)
            if response and response.get("file_path"):
                file_path = response["file_path"]
            await audio_to_data(file_path, use_cache=True)
        except Exception as e:
            _wakeup_logger.bind(tag=TAG).warning(
                f"预热 voice={voice} 失败: {e}"
            )
