"""Reject a stale transcript using only temporary, synthetic scan files."""
import json
import os
import pytest
import identify


def test_stale_transcript(tmp_path, monkeypatch):
    ref = tmp_path / "ref.json"
    times = tmp_path / "times.json"
    transcript = tmp_path / "transcript.json"
    ref.write_text(json.dumps([{"name": "Examplemon", "number": "1"}]))
    times.write_text("{}")
    transcript.write_text("[]")
    os.utime(transcript, (times.stat().st_mtime - 3600,) * 2)
    monkeypatch.setattr(identify, "REF", ref)
    monkeypatch.setattr(identify, "TIMES", times)
    monkeypatch.setattr(identify, "TRANSCRIPT", transcript)
    with pytest.raises(SystemExit, match="older than"):
        identify.main()
