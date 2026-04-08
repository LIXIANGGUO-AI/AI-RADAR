from __future__ import annotations

from datetime import datetime, timezone
from xml.etree import ElementTree as ET

from src.models import NewsItem
from src.utils.http import HttpError, request_json, request_text


def _parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def _auth_headers(token: str) -> dict[str, str]:
    headers = {"X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def collect_github_updates(
    repos: list[str],
    token: str,
    max_items_per_repo: int,
) -> list[NewsItem]:
    if not repos:
        return []

    headers = _auth_headers(token)
    output: list[NewsItem] = []
    per_repo = max(1, min(20, max_items_per_repo))

    for repo in repos:
        api_ok = True
        try:
            release_url = f"https://api.github.com/repos/{repo}/releases?per_page={per_repo}"
            releases = request_json(release_url, headers=headers)
            if isinstance(releases, list):
                for rel in releases:
                    name = rel.get("name") or rel.get("tag_name") or "New release"
                    body = (rel.get("body") or "").strip()
                    output.append(
                        NewsItem(
                            title=f"{repo} 发布 {name}",
                            source="github_release",
                            url=rel.get("html_url", f"https://github.com/{repo}/releases"),
                            published_at=_parse_time(rel["published_at"] or rel["created_at"]),
                            raw_text=body[:2000],
                            author=repo,
                            tags=["github", "release", "ai"],
                            metadata={"repo": repo, "tag_name": rel.get("tag_name", "")},
                        )
                    )
        except HttpError:
            api_ok = False

        try:
            issue_url = (
                f"https://api.github.com/repos/{repo}/issues"
                f"?state=open&sort=updated&direction=desc&per_page={per_repo}"
            )
            issues = request_json(issue_url, headers=headers)
            if isinstance(issues, list):
                for issue in issues:
                    if "pull_request" in issue:
                        continue
                    title = issue.get("title") or "Issue update"
                    body = (issue.get("body") or "").strip()
                    output.append(
                        NewsItem(
                            title=f"{repo} Issue: {title}",
                            source="github_issue",
                            url=issue.get("html_url", f"https://github.com/{repo}/issues"),
                            published_at=_parse_time(issue["updated_at"]),
                            raw_text=body[:2000],
                            author=repo,
                            tags=["github", "issue", "ai"],
                            metadata={
                                "repo": repo,
                                "comments": issue.get("comments", 0),
                                "reactions": issue.get("reactions", {}),
                            },
                        )
                    )
        except HttpError:
            api_ok = False

        if (not token) or (not api_ok):
            output.extend(_collect_repo_atom(repo, per_repo))
    return output


def _collect_repo_atom(repo: str, per_repo: int) -> list[NewsItem]:
    output: list[NewsItem] = []
    for kind, feed_url in (
        ("github_release", f"https://github.com/{repo}/releases.atom"),
        ("github_issue", f"https://github.com/{repo}/issues.atom"),
    ):
        try:
            xml_text = request_text(feed_url, headers={"Accept": "application/atom+xml"})
        except HttpError:
            continue
        output.extend(_parse_atom_entries(repo=repo, feed_kind=kind, xml_text=xml_text, limit=per_repo))
    return output


def _parse_atom_entries(repo: str, feed_kind: str, xml_text: str, limit: int) -> list[NewsItem]:
    output: list[NewsItem] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return output
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    entries = root.findall("atom:entry", ns)[:limit]
    for entry in entries:
        title = (entry.findtext("atom:title", default="", namespaces=ns) or "").strip()
        url = (entry.findtext("atom:id", default="", namespaces=ns) or "").strip()
        published_at = (
            entry.findtext("atom:updated", default="", namespaces=ns)
            or entry.findtext("atom:published", default="", namespaces=ns)
            or ""
        )
        summary = (entry.findtext("atom:summary", default="", namespaces=ns) or "").strip()
        if not (title and url and published_at):
            continue
        output.append(
            NewsItem(
                title=f"{repo} {'发布' if feed_kind == 'github_release' else '动态'}: {title}",
                source=feed_kind,
                url=url,
                published_at=_parse_time(published_at),
                raw_text=summary[:2000],
                author=repo,
                tags=["github", "ai", "atom"],
                metadata={"repo": repo, "feed_kind": feed_kind, "source": "atom"},
            )
        )
    return output
