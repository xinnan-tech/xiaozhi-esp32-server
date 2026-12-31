"""Connection-local echo guard, independent of when uplink audio starts."""
import time


def start_wakeup_guard(conn):
    conn.wakeup_guard_until = time.monotonic() + 2.0


def wakeup_guard_active(conn):
    return time.monotonic() < getattr(conn, "wakeup_guard_until", 0)
