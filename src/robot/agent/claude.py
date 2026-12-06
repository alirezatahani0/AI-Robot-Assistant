"""Claude agent — Anthropic Messages API (Haiku by default)."""

from __future__ import annotations

import os
import re

from robot.agent.base import Agent, AgentReply

# Cheapest current Claude tier; override with ROBOT_CLAUDE_MODEL.
DEFAULT_MODEL = "claude-haiku-4-5-20251001"

SYSTEM = (
    "You are a small voice robot. Reply only in clear spoken English "
    "(Latin letters only). Keep answers short (1–2 sentences). "
    "No markdown, no lists, no code, no other languages. "
    "For current facts like prices, news, or sports scores, use web search "
    "then say one short spoken sentence with the key number only. "
    "When the user asks for a price of anything, end with a machine tag "
    "exactly like [[PRICE|Bitcoin|$42,922]] using the asset name and a "
    "compact numeric value (with $ or currency symbol when it is money). "
    "The tag is stripped before speaking — never read it aloud."
)

# Anthropic server-side web search (same capability as claude.ai search).
WEB_SEARCH_TOOL = {
    "type": "web_search_20250305",
    "name": "web_search",
    "max_uses": 3,
}


def _env_flag(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _spoken_text(msg) -> str:
    """Join text blocks; drop citation junk that sounds bad on a speaker."""
    parts: list[str] = []
    for block in msg.content:
        if getattr(block, "type", None) != "text":
            continue
        text = (getattr(block, "text", None) or "").strip()
        if not text:
            continue
        # Strip markdown-ish citation leftovers if the API embeds them.
        text = re.sub(r"\[\d+\]", "", text)
        text = re.sub(r"\s+", " ", text).strip()
        if text:
            parts.append(text)
    return " ".join(parts).strip()


class ClaudeAgent(Agent):
    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        max_tokens: int = 180,
        web_search: bool | None = None,
    ) -> None:
        key = (api_key or os.environ.get("ANTHROPIC_API_KEY", "")).strip()
        if not key:
            raise RuntimeError(
                "ANTHROPIC_API_KEY is not set. Put it in .env and run with "
                "`uv run --env-file .env robot once --agent claude --speaker esp32`."
            )
        self.model = (model or os.environ.get("ROBOT_CLAUDE_MODEL", DEFAULT_MODEL)).strip()
        self.max_tokens = max_tokens
        self.web_search = (
            _env_flag("ROBOT_CLAUDE_WEB_SEARCH", default=True)
            if web_search is None
            else web_search
        )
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

        kwargs: dict = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": SYSTEM,
            "messages": [{"role": "user", "content": text}],
        }
        if self.web_search:
            kwargs["tools"] = [WEB_SEARCH_TOOL]

        try:
            msg = self._client.messages.create(**kwargs)
        except Exception as exc:  # noqa: BLE001
            return AgentReply(text=f"Sorry, the brain failed: {exc}")

        out = _spoken_text(msg)
        if not out:
            return AgentReply(text="I have nothing to say.")
        return AgentReply(text=out)
