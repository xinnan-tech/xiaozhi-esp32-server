"""Optional post-ASR wait budget for explicitly tool-free chat."""
import asyncio
import math


def chat_wait_seconds(conn):
    config = getattr(conn, "config", {})
    try:
        selected = config["selected_module"]["Intent"]
        if config["Intent"][selected]["type"] != "nointent":
            return None
        if getattr(conn, "intent_type", None) != "nointent":
            return None
        if getattr(conn, "func_handler", None) is not None:
            return None
        value = config["voiceprint_chat_wait_ms"]
        if isinstance(value, bool):
            return None
        milliseconds = float(value)
    except (KeyError, TypeError, ValueError, OverflowError):
        return None
    if math.isfinite(milliseconds) and milliseconds > 0:
        return milliseconds / 1000
    return None


def _discard_result(task):
    if not task.cancelled():
        task.exception()


async def recognize_with_voiceprint(conn, asr, voiceprint):
    budget = chat_wait_seconds(conn)
    if budget is None:
        return await asyncio.gather(asr, voiceprint, return_exceptions=True)

    speaker = asyncio.ensure_future(voiceprint)
    try:
        # Start both immediately; only charge time after transcription completes.
        (result,) = await asyncio.gather(asr, return_exceptions=True)
        done, _ = await asyncio.wait({speaker}, timeout=budget)
        if not done:
            conn.logger.debug("语音识别完成后声纹等待超时，本轮不附加身份")
            return result, None
        (identity,) = await asyncio.gather(speaker, return_exceptions=True)
        return result, identity
    finally:
        if not speaker.done():
            speaker.cancel()
        # Do not extend the budget waiting for a provider's cancellation cleanup.
        speaker.add_done_callback(_discard_result)
