"""Opt-in monotonic timings. Never pass transcripts or audio to the logger."""
import threading
import time
import uuid


class VoiceTiming:
    def __init__(self, logger):
        self.logger = logger
        self.turn = uuid.uuid4().hex
        self.start = time.monotonic()
        self.lock = threading.Lock()
        self.seen = set()
        self.finished = False
        self.mark("speech_end")

    def mark(self, stage, *, final=False):
        with self.lock:
            if self.finished or stage in self.seen:
                return
            # A stop notification can be the only audio sent for a failed turn.
            if stage == "first_audio_sent" and "audio_ready" not in self.seen:
                return
            self.seen.add(stage)
            self.finished = final
            elapsed = (time.monotonic() - self.start) * 1000
        self.logger.info(f"voice_timing turn={self.turn} stage={stage} elapsed_ms={elapsed:.1f}")

    async def measure(self, operation, stage):
        try:
            result = await operation
        except Exception:
            self.mark(stage + "_error")
            raise
        self.mark(stage)
        return result


def timing_for(conn, sentence_id):
    binding = getattr(conn, "_voice_timing", None)
    if binding and sentence_id and binding[0] == sentence_id == conn.sentence_id:
        return binding[1]


def mark_sentence(conn, sentence_id, stage, *, final=False):
    trace = timing_for(conn, sentence_id)
    if trace:
        trace.mark(stage, final=final)
