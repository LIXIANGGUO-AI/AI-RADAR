"""Vercel Serverless 入口：将项目根加入 PYTHONPATH 后暴露 FastAPI ASGI `app`。"""

from __future__ import annotations

import os
import sys

_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if _root not in sys.path:
    sys.path.insert(0, _root)

from src.webapp import app  # noqa: E402

