"""OpenAI 兼容 Chat Completions：硅基流动优先，否则 DeepSeek。"""

from __future__ import annotations

from src.config import AppConfig


def resolved_llm(config: AppConfig) -> tuple[str, str, str] | None:
    """
    返回 (base_url, api_key, model)，用于 POST {base_url}/chat/completions。
    优先 SILICONFLOW_*；未配置时再使用 DEEPSEEK_*。
    """
    if (config.siliconflow_api_key or "").strip():
        return (
            config.siliconflow_base_url.rstrip("/"),
            config.siliconflow_api_key.strip(),
            config.siliconflow_model,
        )
    if (config.deepseek_api_key or "").strip():
        return (
            config.deepseek_base_url.rstrip("/"),
            config.deepseek_api_key.strip(),
            config.deepseek_model,
        )
    return None


def llm_backend_label(config: AppConfig) -> str | None:
    if (config.siliconflow_api_key or "").strip():
        return "siliconflow"
    if (config.deepseek_api_key or "").strip():
        return "deepseek"
    return None
