from __future__ import annotations

import re
from datetime import datetime, timezone
from xml.etree import ElementTree as ET

from src.models import NewsItem
from src.utils.http import HttpError, request_text
from src.utils.text_clean import clean_feed_text, clean_title


def _parse_time(value: str) -> datetime:
    value = value.strip()
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except ValueError:
        pass
    try:
        # RSS pubDate like: Wed, 08 Apr 2026 06:00:00 GMT
        return datetime.strptime(value, "%a, %d %b %Y %H:%M:%S %Z").replace(tzinfo=timezone.utc)
    except ValueError:
        pass
    for pattern in ("%a, %d %b %Y %H:%M:%S %z", "%Y-%m-%d %H:%M:%S  %z", "%Y-%m-%d %H:%M:%S %z"):
        try:
            return datetime.strptime(value, pattern).astimezone(timezone.utc)
        except ValueError:
            continue
    raise ValueError(f"Unsupported time format: {value}")


def collect_rss_updates(feeds: list[str], max_items_per_feed: int) -> list[NewsItem]:
    output: list[NewsItem] = []
    per_feed = max(1, min(30, max_items_per_feed))
    for feed_url in feeds:
        try:
            xml_text = request_text(feed_url, headers={"Accept": "application/rss+xml, application/atom+xml"})
        except HttpError:
            continue
        output.extend(_parse_feed(feed_url, xml_text, per_feed))
    return output


def _infer_tags(title: str, summary: str) -> list[str]:
    text = f"{title} {summary}".lower()
    tags = {"rss", "ai"}

    # 主题标签
    if any(k in text for k in ("agent", "agents", "智能体", "workflow")):
        tags.add("agent")
    if any(k in text for k in ("open source", "opensource", "开源", "github")):
        tags.add("open-source")
    if any(k in text for k in ("release", "launched", "发布", "new model", "gpt-4o", "gpt-4.1")):
        tags.add("model-release")
    if any(k in text for k in ("paper", "arxiv", "benchmark", "基准", "evaluation")):
        tags.add("paper")
    if any(k in text for k in ("sdk", "api", "tool", "tooling", "framework", "inference", "推理")):
        tags.add("tooling")

    return sorted(tags)


def _is_ai_relevant(title: str, summary: str) -> bool:
    text = f"{title} {summary}".lower()
    strong_keywords = (
        "aigc",
        "llm",
        "gpt",
        "agent",
        "agents",
        "openai",
        "anthropic",
        "deepmind",
        "hugging face",
        "model",
        "inference",
        "benchmark",
        "copilot",
        "生成式",
        "大模型",
        "模型",
        "智能体",
        "推理",
        "机器学习",
        "人工智能",
        "开源模型",
    )
    weak_keywords = ("ai", "智能")
    reject_keywords = (
        "手机",
        "手表",
        "电视",
        "汽车",
        "折叠屏",
        "耳机",
        "平板",
        "家电",
        "oled",
        "mini led",
    )

    has_strong = any(k in text for k in strong_keywords)
    has_weak = bool(re.search(r"\bai\b", text)) or any(k in text for k in weak_keywords)
    has_reject = any(k in text for k in reject_keywords)
    if has_reject and not has_strong:
        return False
    return has_strong or has_weak


def _parse_feed(feed_url: str, xml_text: str, limit: int) -> list[NewsItem]:
    output: list[NewsItem] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return output

    tag = root.tag.lower()
    if "rss" in tag:
        items = root.findall("./channel/item")[:limit]
        for item in items:
            title = clean_title((item.findtext("title") or "").strip())
            link = (item.findtext("link") or "").strip()
            published = (item.findtext("pubDate") or "").strip()
            summary = clean_feed_text((item.findtext("description") or "").strip())
            if not (title and link and published) or not _is_ai_relevant(title, summary):
                continue
            output.append(
                NewsItem(
                    title=title[:180],
                    source="rss",
                    url=link,
                    published_at=_parse_time(published),
                    raw_text=summary[:2000],
                    author=feed_url,
                    tags=_infer_tags(title, summary),
                    metadata={"feed": feed_url},
                )
            )
        return output

    ns = {"atom": "http://www.w3.org/2005/Atom"}
    entries = root.findall("atom:entry", ns)[:limit]
    for entry in entries:
        title = clean_title((entry.findtext("atom:title", default="", namespaces=ns) or "").strip())
        link_elem = entry.find("atom:link", ns)
        link = (link_elem.get("href", "") if link_elem is not None else "").strip()
        updated = (
            entry.findtext("atom:updated", default="", namespaces=ns)
            or entry.findtext("atom:published", default="", namespaces=ns)
        ).strip()
        summary = clean_feed_text(
            (
            entry.findtext("atom:summary", default="", namespaces=ns)
            or entry.findtext("atom:content", default="", namespaces=ns)
            ).strip()
        )
        if not (title and link and updated) or not _is_ai_relevant(title, summary):
            continue
        output.append(
            NewsItem(
                title=title[:180],
                source="rss",
                url=link,
                published_at=_parse_time(updated),
                raw_text=summary[:2000],
                author=feed_url,
                tags=_infer_tags(title, summary),
                metadata={"feed": feed_url},
            )
        )
    return output
