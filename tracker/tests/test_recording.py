import json
import re

import pytest

from ble_tracker import recording
from ble_tracker.recording import Message
from conftest import TRACKER

MESSAGES = [Message(1770000000.5, "bletracker/mast1/online", b"online", True),
            Message(1770000001.0, "a/b", 'né\n"'.encode()),
            Message(1770000002.0, "a/b", b"\xff\x00")]


@pytest.mark.parametrize("name", ["run.jsonl", "run.jsonl.gz"])
def test_round_trip(tmp_path, name):
    with recording.Writer(tmp_path / name, 1770000000) as w:
        for m in MESSAGES:
            w.write(m)
    assert list(recording.read(tmp_path / name)) == MESSAGES


def test_same_messages_same_bytes(tmp_path):
    for name in ("a.jsonl.gz", "b.jsonl.gz"):
        with recording.Writer(tmp_path / name, 0) as w:
            w.write(MESSAGES[0])
    assert (tmp_path / "a.jsonl.gz").read_bytes() == (tmp_path / "b.jsonl.gz").read_bytes()


def test_cut_short_and_bad(tmp_path):
    path = tmp_path / "run.jsonl"
    with recording.Writer(path, 0) as w:
        w.write(MESSAGES[0])
    path.write_text(path.read_text() + '{"t":1,"to')
    assert list(recording.read(path)) == MESSAGES[:1]
    path.write_text(path.read_text() + "\n")
    with pytest.raises(recording.RecordingError, match="line 3"):
        list(recording.read(path))
    path.write_text("{}\n")
    with pytest.raises(recording.RecordingError, match="not a version 1"):
        list(recording.read(path))


def test_documented_lines_parse():
    doc = (TRACKER.parent / "docs" / "recording_format.md").read_text()
    for block in re.findall(r"```json\n(.*?)```", doc, re.S):
        json.loads(block)
