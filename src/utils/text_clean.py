from __future__ import annotations

import html
import re


_HTML_TAG_RE = re.compile(r"<[^>]+>")
_MULTI_SPACE_RE = re.compile(r"\s+")
_URL_TRACK_RE = re.compile(r"(utm_[^=&\s]+=[^&\s]+)")


def clean_feed_text(text: str) -> str:
    if not text:
        return ""
    value = html.unescape(text)
    value = _HTML_TAG_RE.sub(" ", value)
    value = _URL_TRACK_RE.sub("", value)

    # Remove common media boilerplate and noisy wrappers.
    noisy_patterns = [
        r"^作者\s*[|：:].*$",
        r"^编辑\s*[|：:].*$",
        r"^来源[:：].*$",
        r"^责任编辑[:：].*$",
        r"查看全文.*$",
        r"点击.*阅读.*$",
        r"本文来自.*$",
        r"转载.*请注明.*$",
        r"更多精彩内容.*$",
        r"本文首发于.*$",
        r"欢迎关注.*$",
        r"扫码.*$",
        r"IT之家.*消息[,，]?",
    ]
    for pattern in noisy_patterns:
        value = re.sub(pattern, " ", value, flags=re.IGNORECASE | re.MULTILINE)

    value = _MULTI_SPACE_RE.sub(" ", value).strip()
    return value


def clean_title(text: str) -> str:
    if not text:
        return ""
    value = html.unescape(text)
    # Trim only explicit site suffix, keep semantic split titles like "产品观察 | xxx".
    value = re.sub(r"\s*\|\s*(36氪|InfoQ|机器之心|量子位|雷锋网|IT之家|极客公园)\s*$", "", value, flags=re.IGNORECASE)
    value = _MULTI_SPACE_RE.sub(" ", value).strip()
    return value
