"""Recording what comes in, when asked, and deleting old recordings."""
import logging
import time
from pathlib import Path

from . import recording

PREFIX, SUFFIX = "run-", ".jsonl.gz"
MAX_BYTES = 200 * 1024 * 1024     # one recording stops here, so a forgotten one can't fill the disk
log = logging.getLogger(__name__)


class Recorder:
    def __init__(self, folder, keep_days):
        self.folder, self.keep_days = Path(folder), keep_days
        self.writer = self.path = None

    @property
    def recording(self):
        return self.writer is not None

    def start(self, now):
        if self.writer:
            return
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            self.clean(now)
            stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime(now))
            path, n = self.folder / f"{PREFIX}{stamp}{SUFFIX}", 1
            while path.exists():
                n += 1
                path = self.folder / f"{PREFIX}{stamp}-{n}{SUFFIX}"
            self.writer, self.path = recording.Writer(path, now), path
            log.info("recording to %s", path)
        except OSError as e:
            log.error("can't record: %s", e)

    def write(self, message):
        if not self.writer:
            return
        try:
            self.writer.write(message)
            if self.path.stat().st_size > MAX_BYTES:
                log.warning("recording stopped at %d bytes", MAX_BYTES)
                self.stop()
        except OSError as e:
            log.error("recording stopped: %s", e)
            self.stop()

    def stop(self):
        if self.writer:
            writer, self.writer = self.writer, None
            try:
                writer.close()
            except OSError as e:
                log.error("recording not closed cleanly: %s", e)

    def clean(self, now):
        """Delete this app's recordings older than keep_days. Other files are left alone."""
        for path in self.folder.glob(f"{PREFIX}*{SUFFIX}"):
            if now - path.stat().st_mtime > self.keep_days * 86400 and path != self.path:
                path.unlink()
                log.info("deleted old recording %s", path)
