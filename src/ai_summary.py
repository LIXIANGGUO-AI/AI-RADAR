from __future__ import annotations

import json
from typing import Any

from src.config import AppConfig
from src.utils.http import HttpError, request_json


def extract_json(content: str) -> dict[str, Any]:
    text = content.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.startswith("json"):
            text = text[4:]
        text = text.strip()
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        text = text[start : end + 1]
    return json.loads(text)


def local_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    ranked = sorted(rows, key=lambda x: float(x.get("score", 0.0)), reverse=True)
    top = ranked[:3]
    sources: dict[str, int] = {}
    for r in rows:
        source = str(r.get("source", "unknown"))
        sources[source] = sources.get(source, 0) + 1
    top_sources = sorted(sources.items(), key=lambda kv: kv[1], reverse=True)[:3]
    return {
        "overview": f"本次共 {len(rows)} 条资讯，重点集中在模型发布、工具实践和行业动态。",
        "trends": [
            f"高分Top3分别是：{'; '.join(str(t.get('title', '')) for t in top)}",
            f"主要来源分布：{', '.join(f'{k}({v})' for k, v in top_sources)}",
            "整体信息偏向中文科技媒体，官方源占比中等。",
        ],
        "actions": [
            "优先跟进Top3里与你业务最相关的1-2条，安排30分钟验证。",
            "对连续两天出现的同主题（如模型发布/Agent）建立跟踪清单。",
            "每周清理一次信源，保留高信噪比来源。",
        ],
        "used_ai": False,
    }


def generate_ai_summary(rows: list[dict[str, Any]], config: AppConfig) -> dict[str, Any]:
    if not rows:
        return {"overview": "", "trends": [], "actions": [], "used_ai": False}
    if not config.siliconflow_api_key:
        return local_summary(rows)

    brief_rows = sorted(rows, key=lambda x: float(x.get("score", 0.0)), reverse=True)[:10]
    lines = []
    for r in brief_rows:
        lines.append(
            f"- 标题: {r.get('title','')}\n"
            f"  来源: {r.get('source','')}\n"
            f"  分数: {r.get('score',0)}\n"
            f"  影响: {r.get('impact','')}\n"
            f"  摘要: {r.get('summary','')}"
        )
    prompt = f"""
你是 AI 资讯主编。请根据以下资讯生成“便于决策”的中文总结，并严格输出 JSON：
{{
  "overview": "2-3句整体概览",
  "trends": ["趋势1", "趋势2", "趋势3"],
  "actions": ["行动建议1", "行动建议2", "行动建议3"]
}}

资讯列表：
{chr(10).join(lines)}

要求：
1) 用中文，简洁、具体、可执行
2) 不要输出 markdown 和多余解释
3) trends/actions 各输出 3 条
""".strip()
    try:
        data = request_json(
            url=f"{config.siliconflow_base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {config.siliconflow_api_key}"},
            method="POST",
            body={
                "model": config.siliconflow_model,
                "temperature": 0.3,
                "messages": [
                    {"role": "system", "content": "你只输出可解析JSON。"},
                    {"role": "user", "content": prompt},
                ],
            },
        )
        content = data["choices"][0]["message"]["content"]
        parsed = extract_json(content)
        return {
            "overview": parsed.get("overview", ""),
            "trends": parsed.get("trends", [])[:3],
            "actions": parsed.get("actions", [])[:3],
            "used_ai": True,
        }
    except (HttpError, KeyError, IndexError, json.JSONDecodeError):
        return local_summary(rows)
