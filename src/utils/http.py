from __future__ import annotations

import json
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


class HttpError(RuntimeError):
    pass


def _should_retry_http(code: int) -> bool:
    return code == 429 or 500 <= code < 600


def request_json(
    url: str,
    headers: dict[str, str] | None = None,
    method: str = "GET",
    body: dict[str, Any] | None = None,
    *,
    timeout: float = 30,
) -> dict[str, Any]:
    payload = None
    merged_headers = {"Accept": "application/json", **(headers or {})}
    if body is not None:
        payload = json.dumps(body).encode("utf-8")
        merged_headers["Content-Type"] = "application/json"
    retries = 2
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        req = Request(url=url, method=method, headers=merged_headers, data=payload)
        try:
            with urlopen(req, timeout=timeout) as response:
                raw = response.read().decode("utf-8")
                if not raw:
                    return {}
                return json.loads(raw)
        except HTTPError as exc:
            details = exc.read().decode("utf-8", errors="replace")
            if attempt < retries and _should_retry_http(exc.code):
                time.sleep(0.6 * (attempt + 1))
                continue
            raise HttpError(f"HTTP {exc.code} for {url}: {details}") from exc
        except URLError as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(0.6 * (attempt + 1))
                continue
            raise HttpError(f"Request failed for {url}: {exc}") from exc
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            if attempt < retries:
                time.sleep(0.6 * (attempt + 1))
                continue
            raise HttpError(f"Request failed for {url}: {exc}") from exc
    raise HttpError(f"Request failed for {url}: {last_error}")


def request_text(
    url: str,
    headers: dict[str, str] | None = None,
    method: str = "GET",
    *,
    timeout: float = 30,
) -> str:
    retries = 2
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        req = Request(url=url, method=method, headers=headers or {})
        try:
            with urlopen(req, timeout=timeout) as response:
                return response.read().decode("utf-8", errors="replace")
        except HTTPError as exc:
            details = exc.read().decode("utf-8", errors="replace")
            if attempt < retries and _should_retry_http(exc.code):
                time.sleep(0.6 * (attempt + 1))
                continue
            raise HttpError(f"HTTP {exc.code} for {url}: {details}") from exc
        except URLError as exc:
            last_error = exc
            if attempt < retries:
                time.sleep(0.6 * (attempt + 1))
                continue
            raise HttpError(f"Request failed for {url}: {exc}") from exc
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            if attempt < retries:
                time.sleep(0.6 * (attempt + 1))
                continue
            raise HttpError(f"Request failed for {url}: {exc}") from exc
    raise HttpError(f"Request failed for {url}: {last_error}")
