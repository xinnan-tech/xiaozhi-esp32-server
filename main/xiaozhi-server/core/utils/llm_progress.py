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
    settings = config.get("llm_progress_timeout")
    if not settings:
        yield from open_stream()
        return
    if stale():
        raise StreamTimeout("obsolete chat turn")
    first = float(settings.get("first", 8))
    idle = float(settings.get("idle", 15))
    if not all(math.isfinite(t) and t > 0 for t in (first, idle)):
        raise ValueError("llm_progress_timeout requires positive finite seconds")
    if not slots.acquire(blocking=False):
        raise StreamTimeout("previous model readers still running")
    stopped = threading.Event()
    inbox = queue.Queue(maxsize=1)

    def send(event):
        while not stopped.is_set():
            try:
                inbox.put(event, timeout=0.05)
                return True
            except queue.Full:
                continue
        return False

    def read():
        source = None
        try:
            source = open_stream()
            if stopped.is_set():
                return
            for item in source:
                if not send(("item", item)):
                    return
            send(("end", None))
        except Exception as exc:
            send(("error", exc))
        finally:
            try:
                if hasattr(source, "close"):
                    source.close()
            finally:
                slots.release()

    deadline = time.monotonic() + first
    try:
        threading.Thread(target=copy_context().run, args=(read,), daemon=True).start()
    except Exception:
        slots.release()
        raise
    started = False
    try:
        while True:
            if stale():
                raise StreamTimeout("obsolete chat turn")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise StreamTimeout("idle stream" if started else "no first response")
            try:
                kind, item = inbox.get(timeout=min(remaining, 0.1))
            except queue.Empty:
                continue
            if stale():
                raise StreamTimeout("obsolete chat turn")
            if time.monotonic() >= deadline:
                raise StreamTimeout("idle stream" if started else "no first response")
            if kind == "error":
                raise item
            if kind == "end":
                if not started:
                    raise StreamTimeout("stream ended without content")
                return
            if has_progress(item):
                started = True
                deadline = time.monotonic() + idle
            yield item
    finally:
        stopped.set()
