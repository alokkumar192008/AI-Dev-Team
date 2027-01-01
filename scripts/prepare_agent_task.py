#!/usr/bin/env python3
"""Fetch one open GitHub issue and print a validated agent task packet."""

from __future__ import annotations

import json
import os
import re
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from task_packet import build_task_packet


def fetch_issue(api_url: str, repository: str, issue_number: int, token: str) -> dict:
    url = (
        api_url.rstrip("/")
        + "/repos/"
        + repository
        + "/issues/"
        + str(issue_number)
    )
    request = Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": "Bearer " + token,
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "AI-Dev-Team-task-packet",
        },
    )
    try:
        with urlopen(request, timeout=20) as response:
            data = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise RuntimeError(
            f"GitHub could not read issue #{issue_number} (HTTP {exc.code})."
        ) from None
    except URLError:
        raise RuntimeError("Could not reach GitHub to read the task issue.") from None
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise RuntimeError("GitHub returned an invalid issue response.") from None
    if not isinstance(data, dict):
        raise RuntimeError("GitHub returned an unexpected issue response.")
    return data


def main() -> int:
    repository = os.environ.get("GITHUB_REPOSITORY", "").strip()
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    api_url = os.environ.get("GITHUB_API_URL", "https://api.github.com").strip()
    issue_number_text = os.environ.get("TASK_ISSUE_NUMBER", "").strip()
    base_ref = os.environ.get("TASK_BASE_REF", "main").strip()

    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        print("GITHUB_REPOSITORY must use owner/name format.", file=sys.stderr)
        return 2
    if not token:
        print("GITHUB_TOKEN is missing.", file=sys.stderr)
        return 2
    if not issue_number_text.isdigit() or int(issue_number_text) < 1:
        print("Enter a positive issue number.", file=sys.stderr)
        return 2

    try:
        issue = fetch_issue(api_url, repository, int(issue_number_text), token)
        packet = build_task_packet(issue, repository, base_ref)
    except (RuntimeError, ValueError) as exc:
        print(f"Task packet not generated: {exc}", file=sys.stderr)
        return 1

    print(packet, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
