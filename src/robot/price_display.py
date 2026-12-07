"""Parse price tags from agent replies for the ESP LCD."""

from __future__ import annotations

import re
from dataclasses import dataclass

# Optional machine tag for ESP price LCD (Realtime tools can use later).
PRICE_TAG_RE = re.compile(
    r"\[\[\s*PRICE\s*\|\s*([^|\]]+?)\s*\|\s*([^|\]]+?)\s*\]\]",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class PriceCard:
    title: str
    value: str


def split_price_tag(reply: str) -> tuple[str, PriceCard | None]:
    """Return (spoken_text, price_or_none). Tag is removed from spoken text."""
    text = reply or ""
    match = PRICE_TAG_RE.search(text)
    if not match:
        return text.strip(), None
    title = re.sub(r"\s+", " ", match.group(1)).strip()[:24]
    value = re.sub(r"\s+", " ", match.group(2)).strip()[:24]
    spoken = (text[: match.start()] + text[match.end() :]).strip()
    spoken = re.sub(r"\s+", " ", spoken).strip()
    if not title and not value:
        return spoken, None
    return spoken, PriceCard(title=title or "PRICE", value=value or "--")
