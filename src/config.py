from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class SourceConfig:
    rss_feeds: list[str]
    rss_max_items_per_feed: int


@dataclass
class AppConfig:
    notion_token: str
    notion_database_id: str
    notion_daily_parent_page_id: str
    siliconflow_api_key: str
    siliconflow_model: str
    siliconflow_base_url: str
    source: SourceConfig


def _read_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def _read_env_file(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def load_config(
    source_config_path: str = "configs/sources.json",
    env_path: str = ".env",
) -> AppConfig:
    env = {**_read_env_file(Path(env_path)), **os.environ}
    source_data = _read_json(Path(source_config_path))
    source = SourceConfig(
        rss_feeds=source_data.get("rss_feeds", []),
        rss_max_items_per_feed=int(source_data.get("rss_max_items_per_feed", 10)),
    )
    return AppConfig(
        notion_token=env.get("NOTION_TOKEN", ""),
        notion_database_id=env.get("NOTION_DATABASE_ID", ""),
        notion_daily_parent_page_id=env.get("NOTION_DAILY_PARENT_PAGE_ID", ""),
        siliconflow_api_key=env.get("SILICONFLOW_API_KEY", ""),
        siliconflow_model=env.get("SILICONFLOW_MODEL", "Qwen/Qwen2.5-7B-Instruct"),
        siliconflow_base_url=env.get("SILICONFLOW_BASE_URL", "https://api.siliconflow.cn/v1"),
        source=source,
    )
