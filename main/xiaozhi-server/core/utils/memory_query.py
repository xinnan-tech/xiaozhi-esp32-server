import asyncio
import math
import time
from concurrent.futures import CancelledError, TimeoutError as FutureTimeout


def query_chat_memory(conn, query, cancelled=None):
    """Bound the chat worker's wait for optional memory enrichment."""
    if conn.memory is None or not query:
        return None
    try:
        timeout = float(conn.config.get("memory_query_timeout", 5))
        if not math.isfinite(timeout) or timeout <= 0:
            timeout = 5
    except (TypeError, ValueError, OverflowError):
        timeout = 5

    operation = conn.memory.query_memory(query)
    try:
        future = asyncio.run_coroutine_threadsafe(operation, conn.loop)
    except RuntimeError:
        operation.close()
        raise  # Loop shutdown is not a recoverable provider failure.

    deadline = time.monotonic() + timeout
    while True:
        if cancelled and cancelled():
            future.cancel()
            return None
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            future.cancel()
            conn.logger.warning("记忆查询超时，本轮跳过记忆增强")
            return None
        try:
            return future.result(timeout=min(remaining, 0.2))
        except CancelledError:
            raise
        except FutureTimeout:
            if not future.done():
                continue
            # The provider itself may have raised TimeoutError. A successful
            # result can also race with expiration of the polling interval.
            if future.exception() is None:
                return future.result()
            conn.logger.warning("记忆服务超时，本轮跳过记忆增强")
            return None
        except Exception as exc:
            conn.logger.warning(f"记忆查询失败 ({type(exc).__name__})，本轮跳过记忆增强")
            return None
