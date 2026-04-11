"""可写目录与项目根路径（本地 / Vercel serverless 兼容）。"""

from __future__ import annotations

import os
from pathlib import Path


def app_root() -> Path:
    return Path(__file__).resolve().parent.parent


def output_dir() -> Path:
    """快照、布局、手动库、摘要缓存等落盘目录。"""
    override = os.environ.get("BIORADAR_OUTPUT_DIR", "").strip()
    if override:
        p = Path(override)
        p.mkdir(parents=True, exist_ok=True)
        return p
    if os.environ.get("VERCEL") == "1":
        p = Path("/tmp/bioradar-output")
        p.mkdir(parents=True, exist_ok=True)
        return p
    p = app_root() / "output"
    p.mkdir(parents=True, exist_ok=True)
    return p
