from __future__ import annotations

from datetime import datetime
from typing import Any

from src.utils.http import request_json


class NotionClient:
    def __init__(self, token: str) -> None:
        self.token = token
        self.base_headers = {
            "Authorization": f"Bearer {token}",
            "Notion-Version": "2022-06-28",
        }

    def query_database(self, database_id: str, filter_body: dict[str, Any]) -> list[dict[str, Any]]:
        url = f"https://api.notion.com/v1/databases/{database_id}/query"
        body = {"filter": filter_body, "page_size": 10}
        data = request_json(url, headers=self.base_headers, method="POST", body=body)
        return data.get("results", [])

    def create_page(self, body: dict[str, Any]) -> dict[str, Any]:
        url = "https://api.notion.com/v1/pages"
        return request_json(url, headers=self.base_headers, method="POST", body=body)

    def update_page(self, page_id: str, body: dict[str, Any]) -> dict[str, Any]:
        url = f"https://api.notion.com/v1/pages/{page_id}"
        return request_json(url, headers=self.base_headers, method="PATCH", body=body)

    def append_block_children(self, block_id: str, children: list[dict[str, Any]]) -> dict[str, Any]:
        """Notion 单次 PATCH 最多 100 个子块，超出会整批失败。"""
        url = f"https://api.notion.com/v1/blocks/{block_id}/children"
        last: dict[str, Any] = {}
        batch = 100
        for i in range(0, len(children), batch):
            chunk = children[i : i + batch]
            if not chunk:
                continue
            last = request_json(
                url, headers=self.base_headers, method="PATCH", body={"children": chunk}
            )
        return last

    @staticmethod
    def rich_text(value: str) -> list[dict[str, Any]]:
        return [{"type": "text", "text": {"content": value}}]

    @staticmethod
    def date_property(value: datetime) -> dict[str, Any]:
        return {"date": {"start": value.isoformat()}}
