import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.connection import ConnectionHandler
TAG = __name__


async def handleAbortMessage(conn: "ConnectionHandler", from_device: bool = True):
    """处理打断消息。from_device=True：设备消息，可能迟到，先做残留判定；
    False：服务端自发打断（AEC、轮前 barge-in），基于当前状态直接生效。
    """
    conn.logger.bind(tag=TAG).info("Abort message received")

    # 端到端实时语音模式直接交给 RealtimeProvider 处理打断
    if getattr(conn, "realtime_mode", False) and getattr(conn, "realtime", None) is not None:
        conn.close_after_chat = False
        conn.client_abort = True
        await conn.realtime.on_abort()
        conn.logger.bind(tag=TAG).info("Abort message received-end (realtime)")
        return

    # 残留判定：abort 归属的播报轮次（audio_flow_control["sentence_id"]）不是当前轮次则丢弃；
    # 不可用 client_is_speaking（新一轮开始后恒为 True），代价是思考期的真打断也会被丢弃。
    if from_device:
        playing_turn = getattr(conn, "audio_flow_control", {}).get("sentence_id")
        if playing_turn is not None and playing_turn != conn.sentence_id:
            return

    # 设置成打断状态，会自动打断llm、tts任务
    conn.close_after_chat = False
    conn.client_abort = True
    conn.clear_queues()
    # 打断客户端说话状态
    await conn.websocket.send(
        json.dumps({"type": "tts", "state": "stop", "session_id": conn.session_id})
    )
    conn.clearSpeakStatus()
    conn.logger.bind(tag=TAG).info("Abort message received-end")
