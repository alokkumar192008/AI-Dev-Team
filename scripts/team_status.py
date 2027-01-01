#!/usr/bin/env python3
"""Generate a read-only Markdown snapshot of open AI-Dev-Team work.

Uses only Python's standard library and the GitHub REST API. It never writes to
GitHub, starts an agent, or includes issue bodies in the report.
"""

from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen

API_VERSION = "2022-11-28"
TIMEOUT_SECONDS = 30
FIELD_PATTERN = re.compile(
    r"(?ims)^###\s+(?P<name>[^\n]+)\s*\n+"
    r"(?P<value>.*?)(?=^###\s+|\Z)"
)


def parse_issue_fields(body: str | None) -> dict[str, str]:
    """Parse GitHub Issue Forms' rendered Markdown headings without trusting HTML."""
    fields: dict[str, str] = {}
    for match in FIELD_PATTERN.finditer(body or ""):
        name = re.sub(r"\s+", " ", match.group("name")).strip().lower()
        value = match.group("value").strip()
        if value and value.lower() not in {"_no response_", "n/a"}:
            fields[name] = value
    return fields


def label_values(item: dict[str, Any], prefix: str) -> list[str]:
    values = []
    for label in item.get("labels") or []:
        name = label.get("name", "") if isinstance(label, dict) else str(label)
        if name.startswith(prefix):
            values.append(name[len(prefix):])
    return sorted(set(values))


def task_agent(issue: dict[str, Any]) -> str:
    labelled = label_values(issue, "agent:")
    if len(labelled) == 1:
        return labelled[0]
    if len(labelled) > 1:
        return "conflicting agent labels"
    fields = parse_issue_fields(issue.get("body"))
    return fields.get("primary agent", "not selected")


def task_state(issue: dict[str, Any]) -> str:
    statuses = label_values(issue, "status:")
    if len(statuses) == 1:
        return statuses[0]
    if len(statuses) > 1:
        return "conflicting status labels"
    if issue.get("assignees"):
        return "assigned (status not labelled)"
    return "ready / unassigned"


def markdown_cell(value: Any) -> str:
    """Keep untrusted GitHub titles, labels, and branch names inside one Markdown cell."""
    text = re.sub(r"\s+", " ", str(value or "—")).strip()
    return re.sub(r"([\\`*_{}\[\]()#+.!|<>~-])", r"\\\1", text)


def short_date(value: str | None) -> str:
    if not value:
        return "unknown"
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return "unknown"


def next_link(header: str | None) -> str | None:
    """Return the URL marked rel=next in an RFC 8288 Link response header."""
    if not header:
        return None
    for part in header.split(","):
        match = re.match(r'\s*<([^>]+)>\s*;\s*rel="([^"]+)"', part)
        if match and match.group(2) == "next":
            return match.group(1)
    return None


def github_get_all(api_url: str, endpoint: str, token: str) -> list[dict[str, Any]]:
    url = urljoin(api_url.rstrip("/") + "/", endpoint.lstrip("/"))
    if "?" not in url:
        url += "?per_page=100"
    items: list[dict[str, Any]] = []
    while url:
        request = Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {token}",
                "X-GitHub-Api-Version": API_VERSION,
                "User-Agent": "AI-Dev-Team-status-report",
            },
        )
        try:
            with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                page = json.loads(response.read().decode("utf-8"))
                if not isinstance(page, list):
                    raise RuntimeError("GitHub API returned an unexpected response shape.")
                items.extend(item for item in page if isinstance(item, dict))
                url = next_link(response.headers.get("Link"))
        except HTTPError as exc:
            raise RuntimeError(
                f"GitHub API request failed (HTTP {exc.code}); "
                "check repository permissions and the GitHub Actions token."
            ) from None
        except URLError as exc:
            raise RuntimeError(f"Could not reach the GitHub API: {exc.reason}") from None
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise RuntimeError("GitHub API returned invalid JSON.") from None
    return items


def render_report(repository: str, issues: list[dict[str, Any]], pulls: list[dict[str, Any]]) -> str:
    task_issues = [item for item in issues if "pull_request" not in item]
    task_issues.sort(key=lambda item: (item.get("created_at", ""), item.get("number", 0)))

    lines = [
        f"# AI-Dev-Team status — {repository}",
        "",
        f"- Open task issues: **{len(task_issues)}**",
        f"- Open pull requests: **{len(pulls)}**",
        "- Access: **read-only**",
        "- Agent execution: **not started by this report**",
        "",
        "## Task queue",
        "",
    ]
    if task_issues:
        lines.extend([
            "| Issue | Task | Primary agent | State | Updated |",
            "|---|---|---|---|---|",
        ])
        for item in task_issues:
            number = item.get("number", "?")
            url = item.get("html_url", "")
            title = markdown_cell(item.get("title"))
            issue_link = f"[#{number}]({url})" if url else f"#{number}"
            lines.append(
                f"| {issue_link} | {title} | {markdown_cell(task_agent(item))} | "
                f"{markdown_cell(task_state(item))} | {short_date(item.get('updated_at'))} |"
            )
    else:
        lines.append("No open task issues.")

    lines.extend(["", "## Pull requests", ""])
    if pulls:
        lines.extend([
            "| PR | Change | Stage | Branch | Updated |",
            "|---|---|---|---|---|",
        ])
        for item in sorted(pulls, key=lambda pr: pr.get("number", 0)):
            number = item.get("number", "?")
            url = item.get("html_url", "")
            title = markdown_cell(item.get("title"))
            pr_link = f"[#{number}]({url})" if url else f"#{number}"
            stage = "draft" if item.get("draft") else "open"
            head = (item.get("head") or {}).get("ref", "unknown")
            lines.append(
                f"| {pr_link} | {title} | {stage} | {markdown_cell(head)} | "
                f"{short_date(item.get('updated_at'))} |"
            )
    else:
        lines.append("No open pull requests.")

    unassigned = [item for item in task_issues if task_agent(item) == "not selected"]
    if unassigned:
        lines.extend([
            "",
            "## Attention needed",
            "",
            f"- **{len(unassigned)}** open task issue(s) do not name a primary agent yet.",
        ])
    lines.extend([
        "",
        "## Notes",
        "",
        "- This is a snapshot of GitHub metadata, not proof that an agent is currently running.",
        "- A task is not considered complete until its acceptance criteria and review are verified.",
        "- No issue, pull request, label, branch, or repository setting was changed.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    repository = os.environ.get("GITHUB_REPOSITORY", "").strip()
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    api_url = os.environ.get("GITHUB_API_URL", "https://api.github.com").strip()
    if not repository or "/" not in repository:
        print("GITHUB_REPOSITORY must be set to owner/repository.", file=sys.stderr)
        return 2
    if not token:
        print("GITHUB_TOKEN is required; use the workflow-provided read-only token.", file=sys.stderr)
        return 2

    try:
        issues = github_get_all(api_url, f"/repos/{repository}/issues?state=open&per_page=100", token)
        pulls = github_get_all(api_url, f"/repos/{repository}/pulls?state=open&per_page=100", token)
        report = render_report(repository, issues, pulls)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(report, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
