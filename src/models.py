from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from hashlib import sha256
from typing import Any


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class NewsItem:
    title: str
    source: str
    url: str
    published_at: datetime
    raw_text: str
    author: str = ""
    tags: list[str] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    collected_at: datetime = field(default_factory=utc_now)

    @property
    def dedupe_key(self) -> str:
        base = f"{self.source}|{self.url.strip().lower()}"
        return sha256(base.encode("utf-8")).hexdigest()


@dataclass
class SummaryItem:
    item: NewsItem
    summary: str
    impact: str
    audience: str
    score: float
