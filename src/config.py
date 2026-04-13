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
    github_repos: list[str]
    github_max_items_per_repo: int


@dataclass
class AppConfig:
    notion_token: str
    notion_database_id: str
    notion_daily_parent_page_id: str
    siliconflow_api_key: str
    siliconflow_model: str
    siliconflow_base_url: str
    deepseek_api_key: str
    deepseek_model: str
    deepseek_base_url: str
    github_token: str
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
    raw_repos = source_data.get("github_repos") or []
    github_repos: list[str] = []
    if isinstance(raw_repos, list):
        for r in raw_repos:
            if not isinstance(r, str):
                continue
            s = r.strip().strip("/")
            parts = [p for p in s.split("/") if p]
            if len(parts) == 2:
                github_repos.append(f"{parts[0]}/{parts[1]}")
    source = SourceConfig(
        rss_feeds=source_data.get("rss_feeds", []),
        rss_max_items_per_feed=int(source_data.get("rss_max_items_per_feed", 10)),
        github_repos=github_repos,
        github_max_items_per_repo=int(source_data.get("github_max_items_per_repo", 5)),
    )
    return AppConfig(
        notion_token=env.get("NOTION_TOKEN", ""),
        notion_database_id=env.get("NOTION_DATABASE_ID", ""),
        notion_daily_parent_page_id=env.get("NOTION_DAILY_PARENT_PAGE_ID", ""),
        siliconflow_api_key=env.get("SILICONFLOW_API_KEY", ""),
        siliconflow_model=env.get("SILICONFLOW_MODEL", "Qwen/Qwen2.5-7B-Instruct"),
        siliconflow_base_url=env.get("SILICONFLOW_BASE_URL", "https://api.siliconflow.cn/v1"),
        deepseek_api_key=env.get("DEEPSEEK_API_KEY", ""),
        deepseek_model=env.get("DEEPSEEK_MODEL", "deepseek-chat"),
        deepseek_base_url=env.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1"),
        github_token=env.get("GITHUB_TOKEN", ""),
        source=source,
    )
