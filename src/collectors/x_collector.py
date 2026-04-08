from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import quote

from src.models import NewsItem
from src.utils.http import HttpError, request_json


def _parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def collect_x_posts(
    accounts: list[str],
    bearer_token: str,
    max_results_per_account: int,
) -> list[NewsItem]:
    if not accounts or not bearer_token:
        return []

    headers = {"Authorization": f"Bearer {bearer_token}"}
    output: list[NewsItem] = []
    for account in accounts:
        query = quote(f"from:{account} -is:retweet")
        url = (
            "https://api.twitter.com/2/tweets/search/recent"
            f"?query={query}"
            f"&max_results={max(10, min(100, max_results_per_account))}"
            "&tweet.fields=created_at,author_id,lang,public_metrics"
        )
        try:
            data = request_json(url, headers=headers)
        except HttpError:
            continue
        for tweet in data.get("data", []):
            tweet_id = tweet.get("id", "")
            text = (tweet.get("text") or "").strip()
            if not text:
                continue
            created_at = _parse_time(tweet["created_at"])
            output.append(
                NewsItem(
                    title=(text[:110] + "...") if len(text) > 110 else text,
                    source="x",
                    url=f"https://x.com/{account}/status/{tweet_id}",
                    published_at=created_at,
                    raw_text=text,
                    author=account,
                    tags=["x", "ai"],
                    metadata={"tweet_id": tweet_id, "public_metrics": tweet.get("public_metrics", {})},
                )
            )
    return output
