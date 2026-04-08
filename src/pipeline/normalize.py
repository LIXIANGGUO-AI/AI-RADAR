from __future__ import annotations

from src.models import NewsItem


def normalize_items(items: list[NewsItem]) -> list[NewsItem]:
    normalized: list[NewsItem] = []
    for item in items:
        title = " ".join(item.title.split())
        raw_text = " ".join(item.raw_text.split())
        tags = sorted({t.strip().lower() for t in item.tags if t.strip()})
        normalized.append(
            NewsItem(
                title=title,
                source=item.source.lower(),
                url=item.url.strip(),
                published_at=item.published_at,
                raw_text=raw_text,
                author=item.author.strip(),
                tags=tags,
                metadata=item.metadata,
                collected_at=item.collected_at,
            )
        )
    return normalized
