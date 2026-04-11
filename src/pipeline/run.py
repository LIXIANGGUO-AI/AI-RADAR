from __future__ import annotations

import json
from collections import Counter
from datetime import datetime, timezone
from typing import Any

from src.ai_summary import generate_ai_summary
from src.collectors.github_collector import collect_github_updates
from src.collectors.rss_collector import collect_rss_updates
from src.config import AppConfig
from src.paths import output_dir
from src.pipeline.dedupe_score import dedupe_items, in_recent_window, top_items
from src.pipeline.normalize import normalize_items
from src.pipeline.summarize import summarize_items_with_siliconflow
from src.writers.notion_client import NotionClient
from src.writers.notion_writer import upsert_database_rows, write_daily_page


def _export_run_snapshot(rows: list[dict[str, Any]]) -> str:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    base = output_dir()
    path = base / f"run-{timestamp}.json"
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(path)


def run_pipeline(config: AppConfig, dry_run: bool = False) -> dict[str, Any]:
    stats = Counter()
    raw_items = []

    rss_items = collect_rss_updates(
        feeds=config.source.rss_feeds,
        max_items_per_feed=config.source.rss_max_items_per_feed,
    )
    raw_items.extend(rss_items)
    stats["rss_collected"] = len(rss_items)

    github_items = collect_github_updates(
        repos=config.source.github_repos,
        token=config.github_token,
        max_items_per_repo=config.source.github_max_items_per_repo,
    )
    raw_items.extend(github_items)
    stats["github_collected"] = len(github_items)

    normalized = normalize_items(raw_items)
    recent = [i for i in normalized if in_recent_window(i, hours=168)]
    baseline_items = recent if recent else normalized
    unique = dedupe_items(baseline_items)
    picked = top_items(unique, top_n=20)
    summarized = summarize_items_with_siliconflow(
        picked,
        siliconflow_api_key=config.siliconflow_api_key,
        siliconflow_model=config.siliconflow_model,
        siliconflow_base_url=config.siliconflow_base_url,
    )
    stats["after_dedupe"] = len(unique)
    stats["selected"] = len(summarized)

    snapshot_rows = [
        {
            "title": s.item.title,
            "source": s.item.source,
            "url": s.item.url,
            "published_at": s.item.published_at.isoformat(),
            "summary": s.summary,
            "impact": s.impact,
            "audience": s.audience,
            "tags": s.item.tags,
            "score": s.score,
            "dedupe_key": s.item.dedupe_key,
        }
        for s in summarized
    ]
    snapshot_path = _export_run_snapshot(snapshot_rows)

    daily_ai_summary = generate_ai_summary(snapshot_rows, config)

    if dry_run:
        db_stats = {"skipped": len(summarized)}
        page_id = f"DRY_RUN {datetime.now(timezone.utc).strftime('%Y-%m-%d')}"
    elif config.notion_token and config.notion_database_id and config.notion_daily_parent_page_id:
        client = NotionClient(config.notion_token)
        db_stats = upsert_database_rows(client, config.notion_database_id, summarized, dry_run=dry_run)
        page_id = write_daily_page(
            client,
            config.notion_daily_parent_page_id,
            summarized,
            ai_summary=daily_ai_summary,
            dry_run=dry_run,
        )
    else:
        db_stats = {"skipped": len(summarized)}
        page_id = "SKIPPED(no notion config)"

    return {
        "stats": {**dict(stats), **db_stats},
        "daily_page": page_id,
        "summary_used_ai": bool(daily_ai_summary.get("used_ai", False)),
        "dry_run": dry_run,
        "snapshot_path": snapshot_path,
    }
