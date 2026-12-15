import asyncio
import math
from concurrent.futures import TimeoutError as FutureTimeout


def query_chat_memory(conn, query):
    """Bound the chat worker's wait for optional memory enrichment."""
    if conn.memory is None or not query:
        return None
    try:
        timeout = float(conn.config.get("memory_query_timeout", 5))
        if not math.isfinite(timeout) or timeout <= 0:
            timeout = 5
    except (TypeError, ValueError, OverflowError):
        timeout = 5

    future = asyncio.run_coroutine_threadsafe(conn.memory.query_memory(query), conn.loop)
    try:
        return future.result(timeout=timeout)
    except FutureTimeout:
        future.cancel()
        conn.logger.warning("记忆查询超时，本轮跳过记忆增强")
        return None
