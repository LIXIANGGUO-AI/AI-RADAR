from __future__ import annotations

import json
import logging
from typing import Any

from src.config import AppConfig
from src.llm import resolved_llm
from src.utils.http import HttpError, request_json

_logger = logging.getLogger(__name__)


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
    top5 = ranked[:5]
    sources: dict[str, int] = {}
    for r in rows:
        source = str(r.get("source", "unknown"))
        sources[source] = sources.get(source, 0) + 1
    top_sources = sorted(sources.items(), key=lambda kv: kv[1], reverse=True)[:5]
    titles_preview = "；".join(str(t.get("title", ""))[:80] for t in top5 if t.get("title"))
    overview = (
        f"本次雷达共收录 {len(rows)} 条资讯。从高分条目看，近期讨论集中在：{titles_preview}。"
        f"来源侧，重点渠道包括 {', '.join(f'{k}（{v} 条）' for k, v in top_sources[:4])}。"
        "整体呈现「模型与工具迭代快、应用落地与商业化的讨论增多」的特征；同时也反复出现对算力成本、数据合规与评测可靠性的关注。"
        "建议先把 Top 资讯映射到你关心的 1～2 条业务主线，再决定是「跟踪技术」还是「跟踪市场信号」，避免在噪声里平均用力。"
    )
    return {
        "overview": overview,
        "trends": [
            f"【热度结构】高分 Top3 为：{'；'.join(str(t.get('title', '')) for t in top)}。这三条往往决定了本周讨论的主轴，适合作为你内部分享或立项讨论的锚点。",
            f"【来源画像】{', '.join(f'{k} 出现 {v} 次' for k, v in top_sources[:4])}。若某渠道短期激增，通常意味着该主题在社群或媒体侧被放大，需要区分「一次性热点」与「可持续趋势」。",
            "【主题聚类】从摘要与标签观察，模型发布与 Agent/工具链类资讯占比偏高，说明生态仍在快速迭代；同时评测、安全与成本相关条目在增多，提示行业从「能跑」走向「能稳、能省、能管」。",
            "【阅读策略】信息变多不等于决策变快。建议固定「每周一次」做主题复盘：本周新增的关键结论是什么、哪些假设被推翻、哪些需要进入实验或采购流程。",
        ],
        "actions": [
            "用 30～60 分钟做「Top3 落地映射」：每条高分资讯写清「若采纳，影响谁、依赖什么数据、多久能验证」，没有答案的先标红，避免只停留在转发层。",
            "为模型/API 类资讯建立「成本与 SLA 便签」：记录单价、配额、故障窗口与替代方案；一旦出现供应商风险，你能在一页表里看到备选路径而不是临时救火。",
            "对连续两天同主题（如某模型发布、某框架更新）建立跟踪清单：谁在跟进、下一步产出是什么、何时关闭；防止多人重复阅读同一条噪声。",
            "每季度做一次信源体检：保留高信噪比来源，淘汰长期低价值订阅；把时间留给深度材料与可执行实验，而不是无限扩容阅读列表。",
        ],
        "risks": [
            "监管与数据合规压力可能随模型能力外溢而上升：一旦业务接入第三方大模型处理用户数据，需明确数据出境、留存周期与可解释性边界，否则审计与客诉成本会集中爆发。建议把「隐私影响评估」纳入发版清单，并对模型调用链做访问留痕。",
            "算力与 API 成本存在波动与单点依赖：推理单价、配额与故障窗口会直接影响体验与预算。可做用量分层（冷热模型分流）、设置熔断与降级副本，并保留一条备用推理通道以降低锁死风险。",
            "信息过载与信噪比下降会导致决策延迟：来源越多，越容易「看了很多却不敢动」。应固定周节奏做主题复盘，淘汰低价值源，将高分条目同步进任务系统，避免停留在阅读层。",
        ],
        "opportunities": [
            "开源与工具链成熟降低了试验门槛：可以把「最小可行智能体」作为四周内的验证目标，从内部文档问答或工单摘要切入，快速拿到可量化指标（耗时、准确率、采纳率）再决定是否扩面。",
            "产品与商业化信号增多时，适合用「场景切片」抢跑：先锁定一个垂直流程（客服辅助、代码审查、研报摘要），用现成 SDK 与评测集做对照实验，避免一上来就做泛化助手。",
            "生态合作与社区热度往往预示下一波人才与集成需求：可关注与你的栈兼容的框架与插件，提前准备对接清单与演示环境，把外部创新转化为内部 PoC 的候选清单。",
        ],
        "used_ai": False,
    }


def generate_ai_summary(rows: list[dict[str, Any]], config: AppConfig) -> dict[str, Any]:
    if not rows:
        return {"overview": "", "trends": [], "actions": [], "risks": [], "opportunities": [], "used_ai": False}
    resolved = resolved_llm(config)
    if resolved is None:
        return local_summary(rows)
    base_url, api_key, model = resolved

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
你是 AI 资讯主编。请根据以下资讯生成「信息量大、便于决策」的中文总结，并严格输出 JSON（仅 JSON，无 markdown）：
{{
  "overview": "整体概览：单段中文，约 280-480 字，需覆盖：本周信号是什么、主要矛盾或张力、读者应如何理解这批资讯在更大周期里的位置",
  "trends": ["趋势1", "趋势2", "趋势3", "趋势4"],
  "actions": ["行动建议1", "行动建议2", "行动建议3", "行动建议4"],
  "risks": ["风险分析1", "风险分析2", "风险分析3"],
  "opportunities": ["机会分析1", "机会分析2", "机会分析3"]
}}

资讯列表：
{chr(10).join(lines)}

要求：
1) 全中文；句子要具体，少用空话；不要输出 markdown、不要代码块
2) overview 必须足够长：约 280-480 字，至少 4 句，可包含并列与转折
3) trends / actions 各 **4 条**；每条 **约 90-200 字**，含「观察 + 含义或下一步」
4) risks / opportunities 各 3 条；每条 **约 100-220 字**；写清情景、影响与可执行缓解/验证方式
5) 若资讯条数较少，仍按字数要求写满分析，可结合行业常识做谨慎推断并标明不确定性
""".strip()
    try:
        data = request_json(
            url=f"{base_url}/chat/completions",
            headers={"Authorization": f"Bearer {api_key}"},
            method="POST",
            body={
                "model": model,
                "temperature": 0.3,
                "messages": [
                    {
                        "role": "system",
                        "content": "你只输出可解析的 JSON 对象。允许长字符串。键名与示例一致。",
                    },
                    {"role": "user", "content": prompt},
                ],
                "max_tokens": 8192,
            },
            timeout=120,
        )
        content = data["choices"][0]["message"]["content"]
        parsed = extract_json(content)
        return {
            "overview": parsed.get("overview", ""),
            "trends": (parsed.get("trends") or [])[:8],
            "actions": (parsed.get("actions") or [])[:8],
            "risks": (parsed.get("risks") or parsed.get("risk") or [])[:6],
            "opportunities": (parsed.get("opportunities") or parsed.get("opportunity") or [])[:6],
            "used_ai": True,
        }
    except (HttpError, KeyError, IndexError, json.JSONDecodeError) as exc:
        _logger.warning("LLM 总结失败，使用本地降级：%s", exc)
        return local_summary(rows)
