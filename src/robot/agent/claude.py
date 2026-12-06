"""Claude agent — Anthropic Messages API (Haiku by default)."""

from __future__ import annotations

import os

from robot.agent.base import Agent, AgentReply

# Cheapest current Claude tier; override with ROBOT_CLAUDE_MODEL.
DEFAULT_MODEL = "claude-haiku-4-5-20251001"

SYSTEM = (
    "You are a small voice robot. Reply only in clear spoken English "
    "(Latin letters only). Keep answers short (1–2 sentences). "
    "No markdown, no lists, no code, no other languages."
)


class ClaudeAgent(Agent):
    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        max_tokens: int = 120,
    ) -> None:
        key = (api_key or os.environ.get("ANTHROPIC_API_KEY", "")).strip()
        if not key:
            raise RuntimeError(
                "ANTHROPIC_API_KEY is not set. Put it in .env and run with "
                "`uv run --env-file .env robot once --agent claude --speaker esp32`."
            )
        self.model = (model or os.environ.get("ROBOT_CLAUDE_MODEL", DEFAULT_MODEL)).strip()
        self.max_tokens = max_tokens
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover
            raise RuntimeError(
                "anthropic package missing. Run: uv add anthropic"
            ) from exc
        self._client = anthropic.Anthropic(api_key=key)

    def reply(self, user_text: str) -> AgentReply:
        text = (user_text or "").strip()
        if not text:
            return AgentReply(text="I did not catch that. Please try again.")

        try:
            msg = self._client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=SYSTEM,
                messages=[{"role": "user", "content": text}],
            )
        except Exception as exc:  # noqa: BLE001
            return AgentReply(text=f"Sorry, the brain failed: {exc}")

        parts: list[str] = []
        for block in msg.content:
            if getattr(block, "type", None) == "text":
                parts.append(block.text)
        out = " ".join(p.strip() for p in parts if p and p.strip()).strip()
        if not out:
            return AgentReply(text="I have nothing to say.")
        return AgentReply(text=out)
