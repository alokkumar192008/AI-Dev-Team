#!/usr/bin/env python3
"""Create mission task issues only after explicit approval; dry-run is the default."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

REPO_RE = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
MISSION_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")
MARKER_RE = re.compile(r"<!-- ai-dev-team:mission=([a-z0-9-]+);task=([a-z0-9-]+);fingerprint=([0-9a-f]{64}) -->")
API = "https://api.github.com"
MAX_BYTES = 5 * 1024 * 1024
SECRET_PATTERNS = [re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"), re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"), re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"), re.compile(r"\bsk-[A-Za-z0-9]{24,}\b")]


def validate_plan(plan: Any, target: str) -> tuple[str, list[dict[str, Any]]]:
    if not isinstance(plan, dict) or not isinstance(plan.get("mission_id"), str):
        raise ValueError("Input must be a mission-plan JSON object.")
    mission_id = plan["mission_id"]
    if not MISSION_RE.fullmatch(mission_id):
        raise ValueError("Invalid mission ID.")
    if not isinstance(target, str) or not REPO_RE.fullmatch(target) or any(p in {".", ".."} for p in target.split("/")):
        raise ValueError("Target repository must use safe owner/name format.")
    tasks = plan.get("tasks")
    if not isinstance(tasks, list) or not 1 <= len(tasks) <= 12:
        raise ValueError("Mission plan must contain 1 to 12 tasks.")
    seen: set[str] = set()
    prepared = []
    for item in tasks:
        if not isinstance(item, dict):
            raise ValueError("Every task must be an object.")
        tid = item.get("task_id")
        title, body = item.get("title"), item.get("issue_body")
        if not isinstance(tid, str) or not MISSION_RE.fullmatch(tid) or tid in seen:
            raise ValueError("Task IDs must be valid and unique.")
        if not isinstance(title, str) or not title.strip() or len(title) > 180:
            raise ValueError(f"Task {tid} has an invalid title.")
        if not isinstance(body, str) or not body.strip() or len(body) > 60000:
            raise ValueError(f"Task {tid} has an invalid issue body.")
        if any(pattern.search(title + "\n" + body) for pattern in SECRET_PATTERNS):
            raise ValueError(f"Task {tid} contains a possible credential; remove and revoke it before publishing.")
        seen.add(tid)
        fingerprint = hashlib.sha256((title.strip() + "\n" + body.strip()).encode("utf-8")).hexdigest()
        marker = f"<!-- ai-dev-team:mission={mission_id};task={tid};fingerprint={fingerprint} -->"
        prepared.append({"task_id": tid, "title": title.strip(), "body": marker + "\n\n" + body.strip(), "fingerprint": fingerprint})
    return mission_id, prepared


def _request(url: str, token: str, method: str = "GET", payload: dict | None = None) -> Any:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = Request(url, data=data, method=method, headers={
        "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + token,
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "AI-Dev-Team-mission-fanout",
        **({"Content-Type": "application/json"} if data is not None else {}),
    })
    try:
        with urlopen(req, timeout=20) as response:
            raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise RuntimeError("GitHub response exceeded the maximum allowed size.")
        return json.loads(raw.decode("utf-8"))
    except HTTPError as exc:
        raise RuntimeError(f"GitHub API returned HTTP {exc.code}.") from None
    except (URLError, TimeoutError, OSError):
        raise RuntimeError("Could not reach GitHub API.") from None
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise RuntimeError("GitHub returned invalid JSON.") from None


def existing_mission_issues(repo: str, mission_id: str, token: str) -> dict[str, dict]:
    found: dict[str, dict] = {}
    for page in range(1, 21):
        query = urlencode({"state": "all", "per_page": 100, "page": page})
        rows = _request(f"{API}/repos/{repo}/issues?{query}", token)
        if not isinstance(rows, list):
            raise RuntimeError("GitHub returned an unexpected issue list.")
        for row in rows:
            if not isinstance(row, dict) or "pull_request" in row:
                continue
            body = row.get("body") or ""
            for match in MARKER_RE.finditer(body):
                if match.group(1) == mission_id:
                    if match.group(2) in found:
                        raise RuntimeError("Duplicate mission/task markers already exist; resolve manually.")
                    found[match.group(2)] = {"issue": row, "fingerprint": match.group(3)}
        if len(rows) < 100:
            return found
    raise RuntimeError("Issue scan reached its safety page limit; refusing to risk duplicate creation.")


def fanout(repo: str, tasks: list[dict], mission_id: str, token: str, approve: bool) -> dict:
    existing = existing_mission_issues(repo, mission_id, token)
    results = []
    for task in tasks:
        prior = existing.get(task["task_id"])
        if prior:
            if prior["fingerprint"] != task["fingerprint"]:
                raise RuntimeError(f"Task {task['task_id']} already exists with different content; review it manually.")
            results.append({"task_id": task["task_id"], "status": "already_exists", "number": prior["issue"].get("number"), "url": prior["issue"].get("html_url")})
            continue
        if not approve:
            results.append({"task_id": task["task_id"], "status": "dry_run", "title": task["title"], "body": task["body"]})
            continue
        created = _request(f"{API}/repos/{repo}/issues", token, "POST", {"title": task["title"], "body": task["body"]})
        if not isinstance(created, dict) or not isinstance(created.get("number"), int) or not isinstance(created.get("html_url"), str):
            raise RuntimeError("GitHub returned an incomplete issue creation response; rerun safely to reconcile.")
        existing[task["task_id"]] = {"issue": created, "fingerprint": task["fingerprint"]}
        results.append({"task_id": task["task_id"], "status": "created", "number": created["number"], "url": created["html_url"]})
    return {"mission_id": mission_id, "repository": repo, "approved": approve, "tasks": results}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", required=True, help="Explicit target owner/repository")
    parser.add_argument("--input", default="-", help="Mission-plan JSON file (default: stdin)")
    parser.add_argument("--approve", action="store_true", help="Actually create missing task issues")
    args = parser.parse_args(argv)
    try:
        source = sys.stdin.read() if args.input == "-" else open(args.input, encoding="utf-8").read()
        mission_id, tasks = validate_plan(json.loads(source), args.repository)
        token = os.environ.get("GITHUB_TOKEN", "").strip()
        if not token:
            raise ValueError("GITHUB_TOKEN is required to check existing issues and prepare a safe fan-out.")
        result = fanout(args.repository, tasks, mission_id, token, args.approve)
        print(json.dumps(result, indent=2))
        return 0
    except (OSError, json.JSONDecodeError, ValueError, RuntimeError) as exc:
        print(f"Mission fan-out stopped: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
