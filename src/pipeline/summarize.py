from __future__ import annotations

import json

from src.models import NewsItem, SummaryItem
from src.pipeline.dedupe_score import score_item
from src.utils.http import HttpError, request_json


def _impact_label(score: float) -> str:
    if score >= 70:
        return "高：可能影响近期 AI 工具链或工作流决策"
    if score >= 50:
        return "中：值得持续跟踪，短期可能出现实用落地"
    return "低：信息价值一般，建议观察后续进展"


def _audience_label(item: NewsItem) -> str:
    text = f"{item.title} {item.raw_text}".lower()
    if any(k in text for k in ("api", "sdk", "agent", "repo", "release")):
        return "开发者 / AI 应用工程师"
    if any(k in text for k in ("paper", "benchmark", "evaluation")):
        return "研究人员 / 算法工程师"
    return "产品经理 / 技术观察者"


def _one_line_summary(item: NewsItem) -> str:
    if item.raw_text:
        base = item.raw_text.strip().replace("\n", " ")
        if len(base) > 110:
            base = base[:110] + "..."
        return base
    return item.title


def summarize_items(items: list[NewsItem]) -> list[SummaryItem]:
    output: list[SummaryItem] = []
    for item in items:
        score = score_item(item)
        output.append(
            SummaryItem(
                item=item,
                summary=_one_line_summary(item),
                impact=_impact_label(score),
                audience=_audience_label(item),
                score=score,
            )
        )
    return output


def summarize_items_with_siliconflow(
    items: list[NewsItem],
    siliconflow_api_key: str,
    siliconflow_model: str = "Qwen/Qwen2.5-7B-Instruct",
    siliconflow_base_url: str = "https://api.siliconflow.cn/v1",
) -> list[SummaryItem]:
    if not items:
        return []
    if not siliconflow_api_key:
        print("[info] SiliconFlow disabled: missing SILICONFLOW_API_KEY, using local summary fallback.")
        return summarize_items(items)
    print(f"[info] SiliconFlow enabled: model={siliconflow_model}, base_url={siliconflow_base_url.rstrip('/')}")

    output: list[SummaryItem] = []
    ai_success = 0
    fallback_count = 0
    for item in items:
        score = score_item(item)
        fallback = SummaryItem(
            item=item,
            summary=_one_line_summary(item),
            impact=_impact_label(score),
            audience=_audience_label(item),
            score=score,
        )
        try:
            ai = _ask_siliconflow_for_item(
                item,
                siliconflow_api_key,
                siliconflow_model,
                siliconflow_base_url,
            )
            output.append(
                SummaryItem(
                    item=item,
                    summary=ai.get("summary") or fallback.summary,
                    impact=ai.get("impact") or fallback.impact,
                    audience=ai.get("audience") or fallback.audience,
                    score=score,
                )
            )
            ai_success += 1
        except (HttpError, json.JSONDecodeError, KeyError, IndexError):
            output.append(fallback)
            fallback_count += 1
    print(
        f"[info] SiliconFlow summary usage: ai_success={ai_success}, local_fallback={fallback_count}, total={len(items)}"
    )
    return output


def _ask_siliconflow_for_item(
    item: NewsItem,
    siliconflow_api_key: str,
    siliconflow_model: str,
    siliconflow_base_url: str,
) -> dict[str, str]:
    prompt = f"""
你是 AI 科技资讯编辑。请基于下面内容输出 JSON：
{{
  "summary": "一句话摘要（不超过70字）",
  "impact": "影响判断（高/中/低 + 原因，20-40字）",
  "audience": "适用人群（开发者/产品经理/研究人员中的一个或组合）"
}}

标题：{item.title}
来源：{item.source}
正文：{item.raw_text[:1200]}
链接：{item.url}

只输出 JSON，不要 markdown。
""".strip()
    data = request_json(
        url=f"{siliconflow_base_url.rstrip('/')}/chat/completions",
        headers={"Authorization": f"Bearer {siliconflow_api_key}"},
        method="POST",
        body={
            "model": siliconflow_model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": "你只输出可解析 JSON。"},
                {"role": "user", "content": prompt},
            ],
        },
    )
    content = data["choices"][0]["message"]["content"].strip()
    return json.loads(content)
