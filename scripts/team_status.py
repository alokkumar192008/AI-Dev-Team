#!/usr/bin/env python3
"""Generate a read-only Markdown snapshot of open AI-Dev-Team work.

Uses only Python's standard library and the GitHub REST API. It never writes to
GitHub, starts an agent, or includes issue bodies in the report.
"""

from __future__ import annotations

from http.client import HTTPException
import json
import os
import re
import sys
from datetime import datetime
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urljoin, urlparse, urlunparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

API_VERSION = "2022-11-28"
TIMEOUT_SECONDS = 30
MAX_PAGES = 20
MAX_REDIRECTS = 3
MAX_RESPONSE_BYTES = 5 * 1024 * 1024
REPOSITORY_PATTERN = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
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


def _safe_markdown_url(value: Any) -> str | None:
    """Return value only if it is a safe HTTPS URL for a Markdown link."""
    if (
        not isinstance(value, str)
        or not value
        or any(
            ch.isspace() or ord(ch) < 32 or ord(ch) == 127 or ch in "\\()[]<>"
            for ch in value
        )
    ):
        return None
    try:
        parsed = urlparse(value)
        _ = parsed.port
    except ValueError:
        return None
    if (
        parsed.scheme != "https"
        or not parsed.netloc
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or "@" in parsed.netloc
    ):
        return None
    return value


def _read_bounded(response, max_bytes: int = MAX_RESPONSE_BYTES) -> bytes:
    """Read an HTTP response in chunks and abort if it exceeds max_bytes."""
    if max_bytes < 0:
        raise ValueError("max_bytes must be non-negative.")
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = response.read(min(65536, max_bytes - total + 1))
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise RuntimeError("GitHub API response exceeded the maximum allowed size.")
        chunks.append(chunk)
    return b"".join(chunks)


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


def _is_valid_repository(value: str) -> bool:
    if not isinstance(value, str) or not REPOSITORY_PATTERN.fullmatch(value):
        return False
    owner, repo = value.split("/", 1)
    return owner not in {".", ".."} and repo not in {".", ".."}


def _validate_api_url(api_url: str) -> str:
    if (
        not isinstance(api_url, str)
        or not api_url
        or any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in api_url)
        or "\\" in api_url
        or "?" in api_url
        or "#" in api_url
    ):
        raise RuntimeError("GITHUB_API_URL must be a valid HTTPS URL.")
    try:
        parsed = urlparse(api_url)
        _ = parsed.port
    except ValueError:
        raise RuntimeError("GITHUB_API_URL must be a valid HTTPS URL.") from None
    if (
        parsed.scheme != "https"
        or not parsed.netloc
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
    ):
        raise RuntimeError(
            "GITHUB_API_URL must use HTTPS without credentials, query parameters, or fragments."
        )
    return api_url


def _validate_endpoint(endpoint: str) -> str:
    if (
        not isinstance(endpoint, str)
        or not endpoint
        or any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in endpoint)
        or "\\" in endpoint
        or "#" in endpoint
        or endpoint.startswith("//")
    ):
        raise RuntimeError("GitHub API endpoint is invalid.")
    try:
        parsed = urlparse(endpoint)
    except ValueError:
        raise RuntimeError("GitHub API endpoint is invalid.") from None
    if parsed.scheme or parsed.netloc:
        raise RuntimeError("GitHub API endpoint must be a relative path.")
    if ".." in parsed.path.split("/") or ".." in unquote(parsed.path).split("/"):
        raise RuntimeError("GitHub API endpoint must not contain parent path segments.")
    return endpoint


def _normalize_url(url: str) -> str:
    parsed = urlparse(url)
    return urlunparse(
        parsed._replace(scheme=parsed.scheme.lower(), netloc=parsed.netloc.lower())
    )


def _validate_next_url(next_url: str, base_netloc: str, allowed_path: str | None = None) -> str:
    if (
        not isinstance(next_url, str)
        or not next_url
        or any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in next_url)
        or "\\" in next_url
        or "#" in next_url
    ):
        raise RuntimeError("GitHub API pagination returned an invalid Link URL.")
    try:
        parsed = urlparse(next_url)
        _ = parsed.port
    except ValueError:
        raise RuntimeError("GitHub API pagination returned an invalid Link URL.") from None
    if (
        parsed.scheme != "https"
        or not parsed.netloc
        or not parsed.hostname
        or parsed.netloc.lower() != base_netloc
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
    ):
        raise RuntimeError("GitHub API pagination Link URL must stay on the same HTTPS origin.")
    if ".." in parsed.path.split("/") or ".." in unquote(parsed.path).split("/"):
        raise RuntimeError("GitHub API pagination Link URL must not contain parent path segments.")
    if allowed_path is not None:
        base_prefix = allowed_path.rstrip("/")
        if parsed.path != allowed_path and not (
            base_prefix and parsed.path.startswith(base_prefix + "/")
        ):
            raise RuntimeError(
                "GitHub API pagination Link URL must stay within the requested endpoint path."
            )
    return next_url


class _SafeRedirectHandler(HTTPRedirectHandler):
    def __init__(self, base_netloc: str, max_redirects: int = MAX_REDIRECTS) -> None:
        self._base_netloc = base_netloc.lower()
        self._max_redirects = max_redirects
        self._redirects = 0

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        self._redirects += 1
        if self._redirects > self._max_redirects:
            raise HTTPError(newurl, code, "Too many redirects", headers, fp)
        if (
            not isinstance(newurl, str)
            or not newurl
            or any(ch.isspace() or ord(ch) < 32 or ord(ch) == 127 for ch in newurl)
            or "\\" in newurl
            or "#" in newurl
        ):
            raise HTTPError(newurl, code, "Unsafe redirect URL", headers, fp)
        try:
            parsed = urlparse(newurl)
            _ = parsed.port
        except ValueError:
            raise HTTPError(newurl, code, "Invalid redirect URL", headers, fp) from None
        if (
            parsed.scheme != "https"
            or not parsed.netloc
            or not parsed.hostname
            or parsed.netloc.lower() != self._base_netloc
            or parsed.username is not None
            or parsed.password is not None
            or parsed.fragment
        ):
            raise HTTPError(newurl, code, "Unsafe redirect target", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def github_get_all(api_url: str, endpoint: str, token: str) -> list[dict[str, Any]]:
    validated_api_url = _validate_api_url(api_url)
    validated_endpoint = _validate_endpoint(endpoint)
    base_netloc = urlparse(validated_api_url).netloc.lower()
    initial_url = _validate_next_url(
        urljoin(validated_api_url.rstrip("/") + "/", validated_endpoint.lstrip("/")),
        base_netloc,
    )
    endpoint_path = urlparse(initial_url).path
    url: str | None = initial_url
    if "?" not in url:
        url += "?per_page=100"
    items: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    pages = 0
    while url:
        normalized_url = _normalize_url(url)
        if normalized_url in seen_urls:
            raise RuntimeError("GitHub API pagination returned a repeated URL.")
        if pages >= MAX_PAGES:
            raise RuntimeError("GitHub API pagination exceeded the maximum page limit.")
        seen_urls.add(normalized_url)
        pages += 1
        try:
            request = Request(
                url,
                headers={
                    "Accept": "application/vnd.github+json",
                    "Authorization": f"Bearer {token}",
                    "X-GitHub-Api-Version": API_VERSION,
                    "User-Agent": "AI-Dev-Team-status-report",
                },
            )
            opener = build_opener(_SafeRedirectHandler(base_netloc))
            with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
                page = json.loads(_read_bounded(response).decode("utf-8"))
                if not isinstance(page, list) or not all(isinstance(item, dict) for item in page):
                    raise RuntimeError("GitHub API returned an unexpected response shape.")
                items.extend(page)
                next_url = next_link(response.headers.get("Link"))
        except HTTPError as exc:
            raise RuntimeError(
                f"GitHub API request failed (HTTP {exc.code}); "
                "check repository permissions and the GitHub Actions token."
            ) from None
        except (URLError, TimeoutError, HTTPException, OSError):
            raise RuntimeError("Could not reach the GitHub API.") from None
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise RuntimeError("GitHub API returned invalid JSON.") from None
        except ValueError:
            raise RuntimeError("Could not build a valid GitHub API request.") from None
        url = (
            _validate_next_url(next_url, base_netloc, allowed_path=endpoint_path)
            if next_url
            else None
        )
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
            safe_url = _safe_markdown_url(item.get("html_url"))
            title = markdown_cell(item.get("title"))
            issue_link = f"[#{number}]({safe_url})" if safe_url else f"#{number}"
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
            safe_url = _safe_markdown_url(item.get("html_url"))
            title = markdown_cell(item.get("title"))
            pr_link = f"[#{number}]({safe_url})" if safe_url else f"#{number}"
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
    if not _is_valid_repository(repository):
        print("GITHUB_REPOSITORY must be set to owner/repository.", file=sys.stderr)
        return 2
    if not token:
        print("GITHUB_TOKEN is required; use the workflow-provided read-only token.", file=sys.stderr)
        return 2
    try:
        _validate_api_url(api_url)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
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
