"""Conversation log writes You/STT/Agent rows."""

from __future__ import annotations

import json
from pathlib import Path

from robot.conversation_log import ConversationLog
from robot.pipeline import TurnResult


def test_conversation_log_writes_jsonl(tmp_path: Path) -> None:
    path = tmp_path / "turns.jsonl"
    log = ConversationLog(path)
    log.record(
        TurnResult(user_text="hello", reply_text="Hi there"),
        source="voice",
    )
    log.record(
        TurnResult(user_text="", reply_text="", skipped=True, reason="silence"),
        source="voice",
    )
    log.close()

    lines = path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2
    row = json.loads(lines[0])
    assert row["you"] == "hello"
    assert row["stt"] == "hello"
    assert row["agent"] == "Hi there"
    assert row["skipped"] is False
    skip = json.loads(lines[1])
    assert skip["skipped"] is True
    assert skip["reason"] == "silence"
