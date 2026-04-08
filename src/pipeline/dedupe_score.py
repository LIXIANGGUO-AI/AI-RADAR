from __future__ import annotations

from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from src.models import NewsItem


def dedupe_items(items: list[NewsItem]) -> list[NewsItem]:
    seen: OrderedDict[str, NewsItem] = OrderedDict()
    for item in sorted(items, key=lambda x: x.published_at, reverse=True):
        if item.dedupe_key not in seen:
            seen[item.dedupe_key] = item
    return list(seen.values())


def score_item(item: NewsItem, now: datetime | None = None) -> float:
    now = now or datetime.now(timezone.utc)
    freshness_hours = max(1.0, (now - item.published_at).total_seconds() / 3600.0)
    freshness_score = max(0.0, 40.0 - freshness_hours)

    source_weight = {
        "x": 25.0,
        "github_release": 30.0,
        "github_issue": 18.0,
        "rss": 24.0,
    }.get(item.source, 12.0)

    text = f"{item.title} {item.raw_text}".lower()
    keyword_weight_map = {
        # 高价值信号
        "gpt-4o": 8.0,
        "gpt-4.1": 8.0,
        "release": 6.0,
        "launch": 6.0,
        "benchmark": 6.0,
        "state-of-the-art": 6.0,
        # 中价值信号
        "agent": 4.0,
        "agents": 4.0,
        "model": 4.0,
        "inference": 4.0,
        "open source": 4.0,
        "fine-tuning": 4.0,
        "evaluation": 4.0,
        # 中文关键词补充
        "发布": 5.0,
        "开源": 4.0,
        "基准": 4.0,
        "智能体": 4.0,
        "推理": 4.0,
    }
    keyword_score = 0.0
    for kw, w in keyword_weight_map.items():
        if kw in text:
            keyword_score += w
    keyword_score = min(28.0, keyword_score)

    source_quality = _source_quality_bonus(item)
    hype_penalty = _hype_penalty(item)

    activity_boost = 0.0
    if item.source == "x":
        metrics = item.metadata.get("public_metrics", {})
        activity_boost = min(20.0, (metrics.get("like_count", 0) / 200.0) + (metrics.get("retweet_count", 0) / 100.0))
    if item.source == "github_issue":
        activity_boost = min(20.0, item.metadata.get("comments", 0) * 0.8)

    return round(source_weight + freshness_score + keyword_score + source_quality + activity_boost - hype_penalty, 2)


def top_items(items: list[NewsItem], top_n: int = 30) -> list[NewsItem]:
    scored = sorted(items, key=score_item, reverse=True)
    return scored[:top_n]


def in_recent_window(item: NewsItem, hours: int = 48) -> bool:
    return datetime.now(timezone.utc) - item.published_at <= timedelta(hours=hours)


def _source_quality_bonus(item: NewsItem) -> float:
    feed_url = str(item.metadata.get("feed", "")).strip() or item.url
    host = (urlparse(feed_url).hostname or "").lower()
    official_hosts = ("openai.com", "anthropic.com", "deepmind.google", "huggingface.co")
    engineering_hosts = ("simonwillison.net", "latent.space", "lilianweng.github.io")
    low_signal_hosts = ("qbitai.com",)

    if any(h in host for h in official_hosts):
        return 10.0
    if any(h in host for h in engineering_hosts):
        return 7.0
    if any(h in host for h in low_signal_hosts):
        return -3.0
    return 0.0


def _hype_penalty(item: NewsItem) -> float:
    text = f"{item.title} {item.raw_text}".lower()
    hype_words = (
        "狂揽",
        "炸裂",
        "震惊",
        "最强",
        "封神",
        "一夜",
        "爆火",
        "吊打",
        "碾压",
        "颠覆",
        "惊呆",
    )
    hits = sum(1 for w in hype_words if w in text)
    return min(15.0, hits * 4.0)
