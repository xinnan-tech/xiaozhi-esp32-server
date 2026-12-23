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
        self._offer_lock = threading.Lock()

    def offer(self, item, logger, context=""):
        """入队；队满时丢最旧腾位，保留最新记录。"""
        count = 0
        with self._offer_lock:
            try:
                self.put_nowait(item)
                return
            except queue.Full:
                pass
            # 腾位需容忍消费方并发取空
            try:
                self.get_nowait()
                self.task_done()
                self.dropped += 1
                count = self.dropped
            except queue.Empty:
                pass
            self.put_nowait(item)  # 持锁内 put 必成功
        if count and (count == 1 or count % 100 == 0):
            msg = f"上报队列已满，丢弃最旧记录腾位，容量={self.maxsize}，累计丢弃={count}"
            if context:
                msg += f"，设备={context}"
            logger.warning(msg)
