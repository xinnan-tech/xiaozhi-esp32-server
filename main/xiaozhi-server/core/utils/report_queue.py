import queue
import threading


class ReportQueue(queue.Queue):
    """Per-connection history backlog; never block speech on a slow reporter."""

    def __init__(self, capacity=64):
        try:
            size = int(capacity)
        except (TypeError, ValueError, OverflowError):
            size = 64
        super().__init__(maxsize=size if size > 0 else 64)
        self.dropped = 0
        self._counter_lock = threading.Lock()

    def offer(self, item, logger):
        try:
            self.put_nowait(item)
            return True
        except queue.Full:
            with self._counter_lock:
                self.dropped += 1
                count = self.dropped
            if count == 1 or count % 100 == 0:
                logger.warning(f"上报队列已满，容量={self.maxsize}，累计跳过={count}")
            return False
