"""Cancellation boundary for optional non-streaming ASR overlap."""
import asyncio


def invalidate_utterances(conn):
    if getattr(conn, "config", {}).get("asr_overlap_vad") is not True:
        return
    active = getattr(conn, "_utterance_task", None)
    if active is asyncio.current_task():
        # The recognized utterance can itself interrupt the previous reply.
        return
    conn._asr_epoch = getattr(conn, "_asr_epoch", 0) + 1
    if active is not None and not active.done():
        active.cancel()


def utterance_expired(conn):
    """Only apply this check to the background recognition task itself."""
    if getattr(conn, "_utterance_task", None) is not asyncio.current_task():
        return False
    return (getattr(conn, "_asr_closing", False) or conn.stop_event.is_set()
            or conn._utterance_epoch != getattr(conn, "_asr_epoch", 0))
