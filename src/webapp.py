from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
import uvicorn

from src.ai_summary import generate_ai_summary
from src.config import load_config
from src.pipeline.run import run_pipeline


APP_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = APP_ROOT / "output"
WEB_DIR = APP_ROOT / "web"
SOURCES_PATH = APP_ROOT / "configs" / "sources.json"
ENV_PATH = APP_ROOT / ".env"
SUMMARY_CACHE_PATH = OUTPUT_DIR / "summary-latest.json"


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
    return {
        "ok": True,
        "time": datetime.utcnow().isoformat() + "Z",
        "has_snapshot": _latest_snapshot_path() is not None,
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
def sync(dry_run: bool = False) -> dict[str, Any]:
    config = load_config(source_config_path=str(SOURCES_PATH), env_path=str(ENV_PATH))
    return run_pipeline(config, dry_run=dry_run)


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


@app.get("/api/summary")
def summary(force: bool = False) -> dict[str, Any]:
    snapshot = _latest_snapshot_path()
    if snapshot is None:
        return {"overview": "", "trends": [], "actions": [], "used_ai": False, "snapshot_path": None}

    if (not force) and SUMMARY_CACHE_PATH.exists():
        try:
            cached = json.loads(SUMMARY_CACHE_PATH.read_text(encoding="utf-8"))
            if cached.get("snapshot_path") == str(snapshot):
                return cached
        except json.JSONDecodeError:
            pass

    rows = _read_snapshot(snapshot)
    cfg = load_config(source_config_path=str(SOURCES_PATH), env_path=str(ENV_PATH))
    result = generate_ai_summary(rows, cfg)
    payload = {
        **result,
        "snapshot_path": str(snapshot),
        "generated_at": datetime.utcnow().isoformat() + "Z",
    }
    SUMMARY_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY_CACHE_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def main() -> None:
    uvicorn.run("src.webapp:app", host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    main()
