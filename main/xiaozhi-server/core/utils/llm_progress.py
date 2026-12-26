"""Optional progress deadlines for synchronous chat iterators."""
import math
import queue
import threading
import time
from contextvars import copy_context


class StreamTimeout(TimeoutError):
    pass


def has_progress(item):
    if isinstance(item, str):
        return bool(item.strip())
    if isinstance(item, dict):
        text, calls = item.get("content"), item.get("tool_calls")
    else:
        text, calls = item
    if text and text.strip():
        return True
    for call in calls or ():
        fn = call.get("function") if isinstance(call, dict) else getattr(call, "function", None)
        if fn and any(
            (fn.get(key) if isinstance(fn, dict) else getattr(fn, key, None))
            for key in ("name", "arguments")
        ):
            return True
    return False


def watch_stream(open_stream, config, slots, stale):
    """Keep the original stream and close contract when deadlines are disabled."""
    settings = config.get("llm_progress_timeout")
    if not settings:
        return open_stream(stale)
    return _read_with_deadlines(open_stream, settings, slots, stale)


def _read_with_deadlines(open_stream, settings, slots, stale):
    if stale():
        return
    first = float(settings.get("first", 8))
    idle = float(settings.get("idle", 15))
    if not all(math.isfinite(t) and t > 0 for t in (first, idle)):
        raise ValueError("llm_progress_timeout requires positive finite seconds")

    stopped = threading.Event()
    demand = threading.Event()
    inbox = queue.Queue(maxsize=1)

    def cancelled():
        return stopped.is_set() or stale()

    def read():
        # Only this thread opens, advances and closes the provider iterator.
        source = None
        try:
            if cancelled():
                return
            source = open_stream(cancelled)
            iterator = iter(source)
            while not cancelled():
                demand.wait()
                demand.clear()
                if cancelled():
                    return
                try:
                    item = next(iterator)
                except StopIteration:
                    inbox.put_nowait(("end", None, time.monotonic()))
                    return
                inbox.put_nowait(("item", item, time.monotonic()))
        except Exception as exc:
            inbox.put_nowait(("error", exc, time.monotonic()))
        finally:
            try:
                if hasattr(source, "close"):
                    source.close()
            finally:
                slots.release()

    deadline = time.monotonic() + first
    # A stalled synchronous read cannot be forcibly cancelled. Bound outstanding
    # readers and give cooperatively cancelled ones time to release their slot.
    while not slots.acquire(blocking=False):
        if stale():
            return
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise StreamTimeout("previous model readers still running")
        if slots.acquire(timeout=min(remaining, 0.05)):
            break

    try:
        threading.Thread(target=copy_context().run, args=(read,), daemon=True).start()
    except Exception:
        slots.release()
        raise

    started = False
    try:
        while not stale():
            # Pull one item at a time. Time spent processing the previous yield
            # (including TTS backpressure) isn't part of the model's budget.
            demand.set()
            while not stale():
                timeout = max(0, min(deadline - time.monotonic(), 0.05))
                try:
                    kind, item, arrived = inbox.get(timeout=timeout)
                    break
                except queue.Empty:
                    if time.monotonic() >= deadline:
                        raise StreamTimeout("idle stream" if started else "no first response")
            else:
                return
            if stale():
                return
            if arrived > deadline:
                raise StreamTimeout("idle stream" if started else "no first response")
            if kind == "error":
                raise item
            if kind == "end":
                if not started:
                    raise StreamTimeout("stream ended without content")
                return
            remaining = deadline - arrived
            if has_progress(item):
                started = True
                remaining = idle
            yield item
            deadline = time.monotonic() + remaining
    finally:
        stopped.set()
        demand.set()
