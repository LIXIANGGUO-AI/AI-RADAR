from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from src.config import AppConfig
from src.llm import resolved_llm
from src.utils.http import HttpError, request_json

# Rough char budget before map-reduce kicks in (per item body fed to main summary)
MAX_SINGLE_BODY_CHARS = 12000
CHUNK_SIZE = 4000
CHUNK_OVERLAP = 200


def clean_text(text: str) -> str:
    """Normalize pasted text: strip URLs noise, collapse whitespace, drop very short junk lines."""
    if not text or not str(text).strip():
        return ""
    t = str(text)
    # Replace URLs with placeholder to reduce token noise (keep structure)
    t = re.sub(r"https?://\S+", "[链接]", t)
    t = re.sub(r"\s+", " ", t)
    t = t.strip()
    # Drop duplicate sentences (simple: split by 。 and dedupe)
    parts = [p.strip() for p in re.split(r"[。．.!！?？\n]", t) if len(p.strip()) > 8]
    seen: set[str] = set()
    uniq: list[str] = []
    for p in parts:
        key = p[:120]
        if key in seen:
            continue
        seen.add(key)
        uniq.append(p)
    if not uniq:
        return t[:50000]
    return ("。".join(uniq[:80]) + "。")[:50000]


def _extract_summary_line(content: str) -> str:
    text = content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
        text = text.strip()
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        try:
            obj = json.loads(text[start : end + 1])
            s = obj.get("summary") or obj.get("text")
            if isinstance(s, str) and s.strip():
                return s.strip()[:4000]
        except json.JSONDecodeError:
            pass
    return text[:4000]


def _summarize_text_chunk(chunk: str, config: AppConfig) -> str:
    resolved = resolved_llm(config)
    if resolved is None:
        return chunk[:2000]
    base_url, api_key, model = resolved
    prompt = f"""请将下列文本压缩为一段中文摘要（保留关键事实与名词），严格输出 JSON：
{{"summary": "..."}}

文本：
{chunk}
""".strip()
    data = request_json(
        url=f"{base_url}/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        method="POST",
        body={
            "model": model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": "你只输出可解析JSON。"},
                {"role": "user", "content": prompt},
            ],
        },
        timeout=90,
    )
    content = data["choices"][0]["message"]["content"]
    return _extract_summary_line(content)


def _merge_chunk_summaries(summaries: list[str], config: AppConfig) -> str:
    resolved = resolved_llm(config)
    if resolved is None:
        return "\n".join(summaries)[:MAX_SINGLE_BODY_CHARS]
    base_url, api_key, model = resolved
    joined = "\n---\n".join(summaries)
    if len(joined) <= MAX_SINGLE_BODY_CHARS:
        return joined
    prompt = f"""以下为多段摘要，请合并为一段连贯中文摘要，严格输出 JSON：
{{"summary": "..."}}

内容：
{joined[:48000]}
""".strip()
    data = request_json(
        url=f"{base_url}/chat/completions",
        headers={"Authorization": f"Bearer {api_key}"},
        method="POST",
        body={
            "model": model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": "你只输出可解析JSON。"},
                {"role": "user", "content": prompt},
            ],
        },
        timeout=90,
    )
    content = data["choices"][0]["message"]["content"]
    return _extract_summary_line(content)


def chunk_and_summarize_long_text(text: str, config: AppConfig) -> str:
    """Map-reduce: summarize each chunk via API, then merge if still too long."""
    if len(text) <= MAX_SINGLE_BODY_CHARS:
        return text
    if resolved_llm(config) is None:
        return text[:MAX_SINGLE_BODY_CHARS]
    chunks = chunk_text(text)
    summaries: list[str] = []
    for ch in chunks:
        try:
            summaries.append(_summarize_text_chunk(ch, config))
        except (HttpError, KeyError, IndexError, TypeError):
            summaries.append(ch[:2000])
    merged = "\n".join(summaries)
    if len(merged) > MAX_SINGLE_BODY_CHARS:
        try:
            merged = _merge_chunk_summaries(summaries, config)
        except (HttpError, KeyError, IndexError, TypeError):
            merged = merged[:MAX_SINGLE_BODY_CHARS]
    return merged[:MAX_SINGLE_BODY_CHARS]


def body_for_manual_item(raw: str, config: AppConfig | None) -> str:
    cleaned = clean_text(raw)
    if not cleaned:
        return ""
    if config and resolved_llm(config) is not None and len(cleaned) > MAX_SINGLE_BODY_CHARS:
        return chunk_and_summarize_long_text(cleaned, config)
    return cleaned[:MAX_SINGLE_BODY_CHARS]


def build_manual_summary_rows(items: list[dict[str, Any]], config: AppConfig | None) -> list[dict[str, Any]]:
    """Convert manual library items to snapshot-compatible rows for AI summary."""
    rows: list[dict[str, Any]] = []
    for it in items:
        body = body_for_manual_item(it.get("raw_text") or "", config)
        if not body:
            continue
        title = (it.get("title") or "").strip() or body[:100]
        note = (it.get("source_note") or "").strip()
        rows.append(
            {
                "title": title,
                "summary": body[:50000],
                "source": "manual",
                "score": 0.95,
                "impact": "手动输入",
                "url": f"manual://{it.get('id', '')}",
                "published_at": it.get("created_at", ""),
                "manual_id": it.get("id"),
                "manual_note": note,
            }
        )
    return rows


def manual_signature(items: list[dict[str, Any]]) -> str:
    """Stable signature for cache invalidation when manual library changes."""
    if not items:
        return "0"
    blob = "|".join(
        f"{it.get('id','')}:{len(it.get('raw_text') or '')}:{it.get('updated_at','')}"
        for it in sorted(items, key=lambda x: str(x.get("id", "")))
    )
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    if len(text) <= size:
        return [text] if text else []
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        chunks.append(text[start:end])
        if end >= len(text):
            break
        start = end - overlap
        if start < 0:
            start = 0
    return chunks
