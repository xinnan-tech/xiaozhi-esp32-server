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


def close_voiceprint_wait(conn):
    """Cancel the optional lookup without holding up connection teardown."""
    conn._voiceprint_wait_closed = True
    task = getattr(conn, "_chat_voiceprint", None)
    if task is not None and not task.done():
        task.cancel()


async def recognize_with_voiceprint(conn, asr, start_voiceprint):
    """Accept a factory so an overloaded chat never creates an orphan coroutine."""
    budget = chat_wait_seconds(conn)
    if budget is None:
        # Do not apply the chat fallback to tools or unknown configurations.
        results = await asyncio.gather(asr, start_voiceprint(), return_exceptions=True)
        for result in results:
            if isinstance(result, asyncio.CancelledError):
                raise result
        return results

    previous = getattr(conn, "_chat_voiceprint", None)
    if getattr(conn, "_voiceprint_wait_closed", False):
        asr.close()
        raise asyncio.CancelledError
    if previous is not None and not previous.done():
        # A previous provider is still cleaning up. Never reuse its identity.
        result = await asr
        if getattr(conn, "_voiceprint_wait_closed", False):
            raise asyncio.CancelledError
        return result, None

    def release(task):
        if conn._chat_voiceprint is task:
            conn._chat_voiceprint = None
        if not task.cancelled():
            task.exception()

    speaker = asyncio.ensure_future(start_voiceprint())
    conn._chat_voiceprint = speaker
    speaker.add_done_callback(release)
    try:
        # Start both immediately; only charge time after transcription completes.
        (result,) = await asyncio.gather(asr, return_exceptions=True)
        if isinstance(result, asyncio.CancelledError):
            raise result
        done, _ = await asyncio.wait({speaker}, timeout=budget)
        if getattr(conn, "_voiceprint_wait_closed", False):
            raise asyncio.CancelledError
        if not done:
            conn.logger.debug("语音识别完成后声纹等待超时，本轮不附加身份")
            return result, None
        if speaker.cancelled():
            return result, None
        error = speaker.exception()
        return result, error if error is not None else speaker.result()
    finally:
        if not speaker.done():
            speaker.cancel()
