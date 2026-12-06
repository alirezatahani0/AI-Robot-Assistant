"""Append-only conversation log: STT transcript + agent reply per turn."""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import TextIO

from robot.pipeline import TurnResult

DEFAULT_LOG_PATH = Path(os.environ.get("ROBOT_LOG_FILE", "logs/conversation.jsonl"))


class ConversationLog:
    """Writes human-readable lines to stdout and JSONL to a file."""

    def __init__(self, path: Path | str | None = None) -> None:
        self.path = Path(path) if path is not None else DEFAULT_LOG_PATH
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh: TextIO = self.path.open("a", encoding="utf-8")
        print(f"Log: {self.path.resolve()}", flush=True)

    def close(self) -> None:
        self._fh.close()

    def record(self, result: TurnResult, *, source: str = "voice") -> None:
        ts = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
        row = {
            "ts": ts,
            "source": source,
            "you": result.user_text,
            "stt": result.user_text,
            "agent": result.reply_text,
            "skipped": result.skipped,
            "reason": result.reason,
        }
        self._fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        self._fh.flush()

        if result.skipped:
            print(f"[{ts}] Skipped: {result.reason}", flush=True)
            if result.user_text:
                print(f"[{ts}] STT (partial): {result.user_text}", flush=True)
            return

        print(f"[{ts}] You / STT: {result.user_text}", flush=True)
        print(f"[{ts}] Agent:     {result.reply_text}", flush=True)
