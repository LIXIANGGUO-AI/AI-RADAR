from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
import uvicorn

from src.ai_summary import generate_ai_summary
from src.config import AppConfig, load_config
from src.manual_ingest import build_manual_summary_rows, manual_signature
from src.manual_store import add_item, delete_item, list_items
from src.llm import llm_backend_label, resolved_llm
from src.paths import app_root, output_dir
from src.pipeline.run import run_pipeline
from src.utils.http import HttpError


APP_ROOT = app_root()
OUTPUT_DIR = output_dir()
WEB_DIR = APP_ROOT / "web"
SOURCES_PATH = APP_ROOT / "configs" / "sources.json"
ENV_PATH = APP_ROOT / ".env"
SUMMARY_CACHE_PATH = OUTPUT_DIR / "summary-latest.json"
LAYOUT_PATH = OUTPUT_DIR / "layout-latest.json"
MANUAL_ITEMS_PATH = OUTPUT_DIR / "manual-items.json"


def _latest_snapshot_path() -> Path | None:
    files = sorted(OUTPUT_DIR.glob("run-*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not files:
        return None
    return files[0]


def _read_snapshot(path: Path) -> list[dict[str, Any]]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=500, detail=f"Invalid snapshot json: {exc}") from exc
    if not isinstance(raw, list):
        raise HTTPException(status_code=500, detail="Snapshot format is invalid.")
    return raw


def _default_layout() -> dict[str, Any]:
    # 主次两栏：左（总结→深度洞察→资讯）右（TOP3）
    return {
        "version": 2,
        "updated_at": datetime.utcnow().isoformat() + "Z",
        "cards": {
            "summary": {"x": 16, "y": 20, "w": 1180, "h": 320, "z": 1, "hidden": False},
            "insights": {"x": 16, "y": 364, "w": 1180, "h": 280, "z": 1, "hidden": False},
            "news": {"x": 16, "y": 668, "w": 1180, "h": 480, "z": 1, "hidden": False},
            "top3": {"x": 1220, "y": 20, "w": 460, "h": 760, "z": 1, "hidden": False},
        },
    }


def _validate_layout_payload(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Layout payload must be an object.")
    cards = payload.get("cards")
    if not isinstance(cards, dict):
        raise HTTPException(status_code=400, detail="Layout payload.cards must be an object.")
    allowed = {"summary", "insights", "news", "top3"}
    out_cards: dict[str, Any] = {}
    for card_id, card in cards.items():
        if card_id not in allowed:
            continue
        if not isinstance(card, dict):
            raise HTTPException(status_code=400, detail=f"cards.{card_id} must be an object.")
        try:
            x = int(card.get("x", 0))
            y = int(card.get("y", 0))
            w = int(card.get("w", 220))
            h = int(card.get("h", 140))
            z = int(card.get("z", 1))
            hidden = bool(card.get("hidden", False))
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=f"cards.{card_id} has invalid numeric fields.") from exc
        out_cards[card_id] = {
            "x": max(0, min(10000, x)),
            "y": max(0, min(10000, y)),
            "w": max(180, min(4000, w)),
            "h": max(120, min(4000, h)),
            "z": max(1, min(999, z)),
            "hidden": hidden,
        }
    if not out_cards:
        raise HTTPException(status_code=400, detail="cards has no valid board items.")
    required = {"summary", "insights", "news", "top3"}
    if set(out_cards.keys()) != required:
        raise HTTPException(status_code=400, detail="Layout must define exactly summary, insights, news, top3.")
    return {
        "version": int(payload.get("version", 1)),
        "updated_at": datetime.utcnow().isoformat() + "Z",
        "cards": out_cards,
    }


app = FastAPI(title="AI Frontier Dashboard API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    index_path = WEB_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="web/index.html not found.")
    return index_path.read_text(encoding="utf-8")


@app.get("/api/health")
def health() -> dict[str, Any]:
    cfg = load_config(source_config_path=str(SOURCES_PATH), env_path=str(ENV_PATH))
    return {
        "ok": True,
        "time": datetime.utcnow().isoformat() + "Z",
        "has_snapshot": _latest_snapshot_path() is not None,
        "runtime": "vercel" if os.environ.get("VERCEL") else "local",
        "llm_configured": resolved_llm(cfg) is not None,
        "llm_backend": llm_backend_label(cfg),
        "notion_configured": bool(
            cfg.notion_token and cfg.notion_database_id and cfg.notion_daily_parent_page_id
        ),
    }


@app.get("/api/news")
def news(limit: int = 50) -> dict[str, Any]:
    snapshot = _latest_snapshot_path()
    if snapshot is None:
        return {"items": [], "snapshot_path": None}
    rows = _read_snapshot(snapshot)
    limited = rows[: max(1, min(200, limit))]
    return {"items": limited, "snapshot_path": str(snapshot)}


@app.post("/api/sync")
def sync(
    dry_run: bool = False,
    with_ai_summary: bool = False,
    with_ai_item_summaries: bool = False,
) -> dict[str, Any]:
    config = load_config(source_config_path=str(SOURCES_PATH), env_path=str(ENV_PATH))
    try:
        return run_pipeline(
            config,
            dry_run=dry_run,
            with_ai_summary=with_ai_summary,
            with_ai_item_summaries=with_ai_item_summaries,
        )
    except HttpError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 — 同步链路多，统一返回可读错误
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/daily/latest")
def daily_latest() -> dict[str, Any]:
    snapshot = _latest_snapshot_path()
    if snapshot is None:
        return {"date": None, "top3": [], "snapshot_path": None}
    rows = _read_snapshot(snapshot)
    top3 = sorted(rows, key=lambda r: float(r.get("score", 0.0)), reverse=True)[:3]
    return {
        "date": datetime.now().strftime("%Y-%m-%d"),
        "top3": top3,
        "snapshot_path": str(snapshot),
    }


def _manual_items_and_rows(cfg: AppConfig) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str]:
    items = list_items(MANUAL_ITEMS_PATH)
    sig = manual_signature(items)
    manual_rows = build_manual_summary_rows(items, cfg)
    return items, manual_rows, sig


@app.get("/api/manual")
def get_manual() -> dict[str, Any]:
    items = list_items(MANUAL_ITEMS_PATH)
    return {"items": items, "count": len(items)}


@app.post("/api/manual")
def post_manual(payload: dict[str, Any]) -> dict[str, Any]:
    raw = payload.get("raw_text")
    if not isinstance(raw, str) or not raw.strip():
        raise HTTPException(status_code=400, detail="raw_text is required and must be non-empty.")
    title = payload.get("title") if isinstance(payload.get("title"), str) else None
    source_note = payload.get("source_note") if isinstance(payload.get("source_note"), str) else None
    try:
        item = add_item(MANUAL_ITEMS_PATH, raw_text=raw, title=title, source_note=source_note)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "item": item}


@app.delete("/api/manual/{item_id}")
def delete_manual(item_id: str) -> dict[str, Any]:
    ok = delete_item(MANUAL_ITEMS_PATH, item_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Manual item not found.")
    return {"ok": True}


@app.get("/api/summary")
def summary(force: bool = False) -> dict[str, Any]:
    cfg = load_config(source_config_path=str(SOURCES_PATH), env_path=str(ENV_PATH))
    manual_items, manual_rows, manual_sig = _manual_items_and_rows(cfg)

    snapshot = _latest_snapshot_path()
    snapshot_str = str(snapshot) if snapshot is not None else None

    if (not force) and SUMMARY_CACHE_PATH.exists():
        try:
            cached = json.loads(SUMMARY_CACHE_PATH.read_text(encoding="utf-8"))
            if cached.get("snapshot_path") == snapshot_str and cached.get("manual_signature") == manual_sig:
                return cached
        except json.JSONDecodeError:
            pass

    rows: list[dict[str, Any]] = []
    if snapshot is not None:
        rows = _read_snapshot(snapshot)
    merged = rows + manual_rows
    manual_ids = [str(r.get("manual_id")) for r in manual_rows if r.get("manual_id")]

    if not merged:
        return {
            "overview": "",
            "trends": [],
            "actions": [],
            "risks": [],
            "opportunities": [],
            "used_ai": False,
            "snapshot_path": snapshot_str,
            "manual_count": 0,
            "manual_ids": [],
            "manual_signature": manual_sig,
        }

    result = generate_ai_summary(merged, cfg)
    payload = {
        **result,
        "snapshot_path": snapshot_str,
        "manual_count": len(manual_rows),
        "manual_ids": manual_ids,
        "manual_signature": manual_sig,
        "generated_at": datetime.utcnow().isoformat() + "Z",
    }
    SUMMARY_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY_CACHE_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


@app.get("/api/layout")
def get_layout() -> dict[str, Any]:
    if not LAYOUT_PATH.exists():
        return _default_layout()
    try:
        data = json.loads(LAYOUT_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return _default_layout()
    try:
        return _validate_layout_payload(data)
    except HTTPException:
        return _default_layout()


@app.put("/api/layout")
def put_layout(payload: dict[str, Any]) -> dict[str, Any]:
    layout = _validate_layout_payload(payload)
    LAYOUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    LAYOUT_PATH.write_text(json.dumps(layout, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True, "layout": layout}


def main() -> None:
    uvicorn.run("src.webapp:app", host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    main()
