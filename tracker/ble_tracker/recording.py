"""Recordings: every input message with its arrival time (docs/recording_format.md)."""
import base64
import gzip
import io
import json
from dataclasses import dataclass

FORMAT = "bletracker-recording"


class RecordingError(ValueError):
    pass


@dataclass(frozen=True)
class Message:
    t: float                # arrival, seconds since the Unix epoch
    topic: str
    payload: bytes
    retain: bool = False


class Writer:
    """Write messages to `path`, gzipped if it ends in .gz. The same messages give the same bytes."""

    def __init__(self, path, started):
        path = str(path)
        if path.endswith(".gz"):
            # No file name or time in the gzip header, so a rerun gives the same bytes
            self._raw = open(path, "wb")
            self._f = io.TextIOWrapper(gzip.GzipFile(filename="", mode="wb", fileobj=self._raw, mtime=0),
                                       encoding="utf-8", newline="\n")
        else:
            self._raw = None
            self._f = open(path, "w", encoding="utf-8", newline="\n")
        self._line({"format": FORMAT, "version": 1, "started": round(started, 3)})

    def _line(self, obj):
        self._f.write(json.dumps(obj, separators=(",", ":"), ensure_ascii=False) + "\n")

    def write(self, m):
        obj = {"t": round(m.t, 3), "topic": m.topic}
        try:
            obj["payload"] = m.payload.decode("utf-8")
        except UnicodeDecodeError:
            obj["payload_b64"] = base64.b64encode(m.payload).decode("ascii")
        if m.retain:
            obj["retain"] = True
        self._line(obj)

    def flush(self):
        """Put what has been written on disk, so that it can be read even if this never closes."""
        self._f.flush()
        if self._raw:
            self._raw.flush()

    def close(self):
        self._f.close()
        if self._raw:
            self._raw.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def read(path):
    """Yield the Messages of a recording. A file or last line cut short (the recorder was killed) is read up to there."""
    path = str(path)
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8", newline="\n") as f:
        try:
            header = json.loads(f.readline())
            ok = header["format"] == FORMAT and header["version"] == 1
        except (ValueError, KeyError, TypeError, EOFError):
            ok = False
        if not ok:
            raise RecordingError(f"{path}: not a version 1 recording")
        number = 1
        for number, line in enumerate(_lines(f), 2):
            if not line.endswith("\n"):
                return
            try:
                o = json.loads(line)
                payload = (o["payload"].encode("utf-8") if "payload" in o
                           else base64.b64decode(o["payload_b64"], validate=True))
                yield Message(float(o["t"]), str(o["topic"]), payload, bool(o.get("retain", False)))
            except (ValueError, KeyError, TypeError, AttributeError):
                raise RecordingError(f"{path}: line {number} is not a message") from None


def _lines(f):
    try:
        yield from f
    except EOFError:        # a gzip file that was never closed
        return
