from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from src.manual_ingest import clean_text


def _now_iso() -> str:
    return datetime.utcnow().isoformat() + "Z"


def load_manual_file(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {"items": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"items": []}
    if not isinstance(data, dict) or "items" not in data:
        return {"items": []}
    if not isinstance(data["items"], list):
        return {"items": []}
    return data


def save_manual_file(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def list_items(path: Path) -> list[dict[str, Any]]:
    return list(load_manual_file(path).get("items", []))


def add_item(
    path: Path,
    raw_text: str,
    title: str | None = None,
    source_note: str | None = None,
) -> dict[str, Any]:
    cleaned = clean_text(raw_text)
    if not cleaned:
        raise ValueError("内容为空或清洗后无有效文本")
    item = {
        "id": str(uuid.uuid4()),
        "title": (title or "").strip() or cleaned[:80].replace("。", "").strip(),
        "raw_text": raw_text.strip(),
        "source_note": (source_note or "").strip(),
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
    }
    data = load_manual_file(path)
    data.setdefault("items", []).append(item)
    save_manual_file(path, data)
    return item


def delete_item(path: Path, item_id: str) -> bool:
    data = load_manual_file(path)
    items = data.get("items", [])
    new_items = [it for it in items if str(it.get("id")) != item_id]
    if len(new_items) == len(items):
        return False
    data["items"] = new_items
    save_manual_file(path, data)
    return True
