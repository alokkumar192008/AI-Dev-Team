#!/usr/bin/env python3
"""Fetch one open GitHub issue and print a validated agent task packet."""

from __future__ import annotations

from http.client import HTTPException
import json
import os
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from task_packet import build_task_packet, valid_ref
from mission_status import parse_mission_task
from mission_task_packet import build_mission_task_packet

REPOSITORY_PATTERN = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
MAX_REDIRECTS = 3
MAX_ISSUE_NUMBER_DIGITS = 10
MAX_RESPONSE_BYTES = 5 * 1024 * 1024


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


def fetch_issue(api_url: str, repository: str, issue_number: int, token: str) -> dict:
    validated_api_url = _validate_api_url(api_url)
    if not _is_valid_repository(repository):
        raise RuntimeError("GITHUB_REPOSITORY must use owner/name format.")
    if isinstance(issue_number, bool) or not isinstance(issue_number, int) or issue_number < 1:
        raise RuntimeError("Issue number must be a positive integer.")

    base_netloc = urlparse(validated_api_url).netloc.lower()
    url = (
        validated_api_url.rstrip("/")
        + "/repos/"
        + repository
        + "/issues/"
        + str(issue_number)
    )
    try:
        request = Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": "Bearer " + token,
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "AI-Dev-Team-task-packet",
            },
        )
        opener = build_opener(_SafeRedirectHandler(base_netloc))
        with opener.open(request, timeout=20) as response:
            data = json.loads(_read_bounded(response).decode("utf-8"))
    except HTTPError as exc:
        raise RuntimeError(
            f"GitHub could not read issue #{issue_number} (HTTP {exc.code})."
        ) from None
    except (URLError, TimeoutError, HTTPException, OSError):
        raise RuntimeError("Could not reach GitHub to read the task issue.") from None
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise RuntimeError("GitHub returned an invalid issue response.") from None
    except ValueError:
        raise RuntimeError("Could not build a valid GitHub request.") from None
    if not isinstance(data, dict):
        raise RuntimeError("GitHub returned an unexpected issue response.")
    return data



def build_packet(issue: dict, repository: str, base_ref: str = "main") -> str:
    """Route legacy Agent task forms and mission planner issues to their validators."""
    body = issue.get("body") if isinstance(issue, dict) else None
    looks_like_mission = isinstance(body, str) and bool(re.search(r"(?m)^## Mission\s*$|^- Mission ID:", body))
    parsed_mission = parse_mission_task(issue) if isinstance(issue, dict) else None
    if parsed_mission is not None or looks_like_mission:
        return build_mission_task_packet(issue, repository, base_ref)
    return build_task_packet(issue, repository, base_ref)


def main() -> int:
    repository = os.environ.get("GITHUB_REPOSITORY", "").strip()
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    api_url = os.environ.get("GITHUB_API_URL", "https://api.github.com").strip()
    issue_number_text = os.environ.get("TASK_ISSUE_NUMBER", "").strip()
    base_ref = os.environ.get("TASK_BASE_REF", "main").strip()

    if not _is_valid_repository(repository):
        print("GITHUB_REPOSITORY must use owner/name format.", file=sys.stderr)
        return 2
    if not token:
        print("GITHUB_TOKEN is missing.", file=sys.stderr)
        return 2
    try:
        _validate_api_url(api_url)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if (
        not re.fullmatch(r"[0-9]+", issue_number_text)
        or len(issue_number_text) > MAX_ISSUE_NUMBER_DIGITS
    ):
        print("Enter a positive issue number.", file=sys.stderr)
        return 2
    try:
        issue_number = int(issue_number_text)
    except ValueError:
        print("Enter a positive issue number.", file=sys.stderr)
        return 2
    if issue_number < 1:
        print("Enter a positive issue number.", file=sys.stderr)
        return 2
    if not valid_ref(base_ref):
        print("Invalid base branch name.", file=sys.stderr)
        return 2

    try:
        issue = fetch_issue(api_url, repository, issue_number, token)
        packet = build_packet(issue, repository, base_ref)
    except (RuntimeError, ValueError) as exc:
        print(f"Task packet not generated: {exc}", file=sys.stderr)
        return 1

    print(packet, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
