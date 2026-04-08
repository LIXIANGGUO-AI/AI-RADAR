from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from urllib.parse import urlparse

from src.models import SummaryItem
from src.writers.notion_client import NotionClient


def _db_properties(row: SummaryItem) -> dict:
    item = row.item
    return {
        "Title": {"title": NotionClient.rich_text(item.title)},
        "Source": {"select": {"name": item.source}},
        "URL": {"url": item.url},
        "PublishedAt": NotionClient.date_property(item.published_at),
        "Summary": {"rich_text": NotionClient.rich_text(row.summary)},
        "Impact": {"rich_text": NotionClient.rich_text(row.impact)},
        "Audience": {"rich_text": NotionClient.rich_text(row.audience)},
        "Tags": {"multi_select": [{"name": tag[:100]} for tag in item.tags[:10]]},
        "Score": {"number": row.score},
        "CollectedAt": NotionClient.date_property(item.collected_at),
        "DedupeKey": {"rich_text": NotionClient.rich_text(item.dedupe_key)},
    }


def _dedupe_filter(dedupe_key: str) -> dict:
    return {"property": "DedupeKey", "rich_text": {"equals": dedupe_key}}


def upsert_database_rows(
    client: NotionClient,
    database_id: str,
    rows: list[SummaryItem],
    dry_run: bool = False,
) -> dict[str, int]:
    stats = Counter()
    for row in rows:
        existing = client.query_database(database_id, _dedupe_filter(row.item.dedupe_key))
        props = _db_properties(row)
        if dry_run:
            stats["skipped"] += 1
            continue
        if existing:
            client.update_page(existing[0]["id"], {"properties": props})
            stats["updated"] += 1
        else:
            client.create_page({"parent": {"database_id": database_id}, "properties": props})
            stats["created"] += 1
    return dict(stats)


def _to_bullet(text: str) -> dict:
    return {
        "object": "block",
        "type": "bulleted_list_item",
        "bulleted_list_item": {"rich_text": NotionClient.rich_text(text)},
    }


def _to_heading(level: int, text: str) -> dict:
    block_type = f"heading_{level}"
    return {
        "object": "block",
        "type": block_type,
        block_type: {"rich_text": NotionClient.rich_text(text)},
    }


def _to_paragraph(text: str) -> dict:
    return {
        "object": "block",
        "type": "paragraph",
        "paragraph": {"rich_text": NotionClient.rich_text(text)},
    }


def _to_divider() -> dict:
    return {"object": "block", "type": "divider", "divider": {}}


def _section_name(row: SummaryItem) -> str:
    text = f"{row.item.title} {row.summary}".lower()
    tags = set(row.item.tags)
    if "model-release" in tags or any(k in text for k in ("发布", "release", "launch")):
        return "产品发布"
    if "tooling" in tags or any(k in text for k in ("sdk", "api", "framework", "tool")):
        return "工程动态"
    if any(k in text for k in ("融资", "投资", "估值", "fund", "funding")):
        return "行业与资本"
    return "公司动态"


def _importance_10(score: float) -> int:
    # Keep a stable 1-10 scale for readability.
    return max(1, min(10, int(round(score / 10.0))))


def _source_label(row: SummaryItem) -> str:
    feed = str(row.item.metadata.get("feed", "")).strip() or row.item.url
    host = (urlparse(feed).hostname or "").lower()
    source_map = {
        "openai.com": "OpenAI News",
        "anthropic.com": "Anthropic News",
        "deepmind.google": "Google DeepMind",
        "huggingface.co": "Hugging Face",
        "simonwillison.net": "Simon Willison",
        "latent.space": "Latent Space",
        "jiqizhixin.com": "机器之心",
        "qbitai.com": "量子位",
        "leiphone.com": "雷锋网",
        "infoq.cn": "InfoQ",
        "sspai.com": "少数派",
        "36kr.com": "36氪",
        "ithome.com": "IT之家",
        "geekpark.net": "极客公园",
        "nitter.net": "X 镜像订阅",
    }
    for key, name in source_map.items():
        if key in host:
            return name
    return host or row.item.source.upper()


def write_daily_page(
    client: NotionClient,
    parent_page_id: str,
    rows: list[SummaryItem],
    ai_summary: dict | None = None,
    dry_run: bool = False,
) -> str:
    now = datetime.now(timezone.utc)
    page_title = f"{now.strftime('%Y-%m-%d')} AI前沿日报"
    if dry_run:
        return page_title

    page = client.create_page(
        {
            "parent": {"page_id": parent_page_id},
            "properties": {"title": {"title": NotionClient.rich_text(page_title)}},
        }
    )
    page_id = page["id"]

    ranked = sorted(rows, key=lambda x: x.score, reverse=True)
    sections = {
        "公司动态": [],
        "产品发布": [],
        "工程动态": [],
        "行业与资本": [],
    }
    for row in ranked:
        sections[_section_name(row)].append(row)

    blocks: list[dict] = []
    blocks.append(_to_heading(1, page_title))
    blocks.append(_to_paragraph(f"共收录 {len(ranked)} 条资讯，按重要性排序与分组展示。"))
    if ai_summary:
        ai_mode = "DeepSeek生成" if ai_summary.get("used_ai") else "本地降级"
        blocks.append(_to_heading(2, f"今日AI总结（{ai_mode}）"))
        blocks.append(_to_paragraph(str(ai_summary.get("overview", "暂无概览"))))
        blocks.append(_to_heading(3, "重点趋势"))
        for t in ai_summary.get("trends", [])[:3]:
            blocks.append(_to_bullet(str(t)))
        blocks.append(_to_heading(3, "行动建议"))
        for a in ai_summary.get("actions", [])[:3]:
            blocks.append(_to_bullet(str(a)))
    blocks.append(_to_divider())

    for section in ("公司动态", "产品发布", "工程动态", "行业与资本"):
        section_rows = sections.get(section, [])
        if not section_rows:
            continue
        blocks.append(_to_heading(2, section))
        for row in section_rows:
            importance = _importance_10(row.score)
            blocks.append(_to_heading(3, row.item.title))
            blocks.append(
                _to_paragraph(
                    f"来源: {_source_label(row)} | 重要性: {importance}/10 | 链接: {row.item.url}"
                )
            )
            blocks.append(_to_paragraph(f"解读: {row.summary}"))
            blocks.append(_to_paragraph(f"影响判断: {row.impact} | 适用人群: {row.audience}"))
            blocks.append(_to_divider())

    blocks.append(_to_heading(2, "今日行动建议"))
    blocks.append(_to_paragraph("1) 优先跟进重要性 >= 7/10 的资讯，纳入本周任务池。"))
    blocks.append(_to_paragraph("2) 对产品发布类资讯做一次 30 分钟快速验证，判断是否要试用。"))
    blocks.append(_to_paragraph("3) 每周清理一次信源，保留高信噪比来源。"))

    client.append_block_children(page_id, blocks)
    return page_id
