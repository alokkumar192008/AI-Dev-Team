#!/usr/bin/env python3
"""Render a read-only, mission-grouped GitHub issue/PR status board.

Mission task issues remain the durable ledger. This report reads only the
specific metadata emitted by mission_planner.py and never prints issue bodies.
"""
from __future__ import annotations

import os
import re
import sys
from typing import Any

from team_status import (
    _is_valid_repository,
    _safe_markdown_url,
    _validate_api_url,
    github_get_all,
    markdown_cell,
    short_date,
    task_state,
)

ID_PATTERN = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")
PROVIDER_PATTERN = re.compile(r"[a-z][a-z0-9_-]{0,31}")
PATH_PATTERN = re.compile(r"[A-Za-z0-9_.@+-]+(?:/[A-Za-z0-9_.@+-]+)*")
FIELD_NAMES = ("Mission ID", "Task ID", "Agent", "Provider", "Role", "Depends on", "Branch")
FIELD_PATTERNS = {
    name: re.compile(rf"(?m)^- {re.escape(name)}:\s*(.*?)\s*$")
    for name in FIELD_NAMES
}


def parse_mission_task(issue: dict[str, Any]) -> dict[str, Any] | None:
    """Extract the narrow mission metadata contract; ignore arbitrary issue text."""
    body = issue.get("body")
    if not isinstance(body, str):
        return None
    fields: dict[str, str] = {}
    for name, pattern in FIELD_PATTERNS.items():
        match = pattern.search(body)
        if match:
            fields[name] = match.group(1).strip()

    mission_id = fields.get("Mission ID", "")
    request_id = fields.get("Task ID", "")
    if not ID_PATTERN.fullmatch(mission_id):
        return None
    prefix = mission_id + "-"
    if not request_id.startswith(prefix):
        return None
    task_id = request_id[len(prefix):]
    if not ID_PATTERN.fullmatch(task_id):
        return None

    provider = fields.get("Provider", "")
    if not PROVIDER_PATTERN.fullmatch(provider):
        return None
    role = fields.get("Role", "")
    if role not in {"architect", "implementer", "reviewer", "qa", "integrator"}:
        return None
    raw_dependencies = fields.get("Depends on", "None")
    dependencies = [] if raw_dependencies == "None" else [value.strip() for value in raw_dependencies.split(",")]
    if (
        any(not ID_PATTERN.fullmatch(value) for value in dependencies)
        or len(set(dependencies)) != len(dependencies)
        or task_id in dependencies
    ):
        return None

    branch_text = fields.get("Branch", "")
    read_only = role in {"architect", "reviewer", "qa"}
    expected_branch = None if read_only else f"agent/{mission_id}/{task_id}-{role}"
    branch = None if branch_text in {"none (read-only role)", "none"} else branch_text
    if branch != expected_branch:
        return None

    owned_paths: list[str] = []
    if not read_only:
        ownership_section = re.search(
            r"(?ms)^## Owned files \(write scope\)\s*\n(?P<paths>.*?)(?=^## |\Z)",
            body,
        )
        if ownership_section is None:
            return None
        owned_paths = [
            line[2:].strip()
            for line in ownership_section.group("paths").splitlines()
            if line.startswith("- ")
        ]
        if (
            not owned_paths
            or len({path.casefold() for path in owned_paths}) != len(owned_paths)
            or any(
                len(path) > 240
                or not PATH_PATTERN.fullmatch(path)
                or any(part in {"", ".", ".."} or part.lower() == ".git" for part in path.split("/"))
                for path in owned_paths
            )
        ):
            return None

    number = issue.get("number")
    if not isinstance(number, int) or isinstance(number, bool) or number < 1:
        return None
    return {
        "mission_id": mission_id,
        "task_id": task_id,
        "issue_number": number,
        "issue_url": issue.get("html_url"),
        "title": issue.get("title", "Untitled task"),
        "agent": fields.get("Agent", "not selected"),
        "provider": provider,
        "role": role,
        "dependencies": dependencies,
        "branch": branch,
        "owned_paths": owned_paths,
        "issue_state": issue.get("state", "open"),
        "labels_state": task_state(issue),
        "updated_at": issue.get("updated_at"),
    }



def find_active_write_conflicts(tasks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Find overlapping writer scopes among open task issues across missions."""
    writers = [
        task for task in tasks
        if task.get("issue_state") == "open"
        and task.get("role") not in {"architect", "reviewer", "qa"}
        and task.get("owned_paths")
    ]
    conflicts: list[dict[str, Any]] = []
    for index, left in enumerate(writers):
        for right in writers[index + 1:]:
            if left["mission_id"] == right["mission_id"]:
                continue
            for left_path in left["owned_paths"]:
                left_normal = left_path.casefold()
                for right_path in right["owned_paths"]:
                    right_normal = right_path.casefold()
                    if (
                        left_normal == right_normal
                        or left_normal.startswith(right_normal + "/")
                        or right_normal.startswith(left_normal + "/")
                    ):
                        conflicts.append({
                            "left": left,
                            "right": right,
                            "left_path": left_path,
                            "right_path": right_path,
                        })
    return conflicts


def _pulls_by_branch(pulls: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    result: dict[str, list[dict[str, Any]]] = {}
    for pull in pulls:
        head = pull.get("head")
        branch = head.get("ref") if isinstance(head, dict) else None
        if isinstance(branch, str) and branch:
            result.setdefault(branch, []).append(pull)
    for branch in result:
        # Prefer an open PR, then the most recently updated PR on that branch.
        result[branch].sort(
            key=lambda item: str(item.get("updated_at") or ""),
            reverse=True,
        )
        result[branch].sort(key=lambda item: item.get("state") != "open")
    return result


def _is_merged(pull: dict[str, Any]) -> bool:
    # The GitHub list-pull-requests response exposes merged_at; merged is not guaranteed.
    return pull.get("merged") is True or bool(pull.get("merged_at"))


def _pull_request_status(pull: dict[str, Any] | None, issue_state: str) -> str:
    if pull is None:
        return "closed (no linked PR)" if issue_state == "closed" else "no PR linked"
    number = pull.get("number", "?")
    state = pull.get("state")
    if _is_merged(pull):
        return f"PR #{number} merged" if issue_state == "closed" else f"PR #{number} merged; issue open"
    if state == "open":
        return f"PR #{number} draft" if pull.get("draft") else f"PR #{number} open"
    if state == "closed":
        return f"PR #{number} closed"
    return f"PR #{number} state unknown"



def dependency_gate(
    task: dict[str, Any],
    mission_tasks: dict[str, dict[str, Any]],
    pull_map: dict[str, list[dict[str, Any]]],
) -> str:
    """Explain whether this task's upstream dependencies satisfy its role gate."""
    dependencies = task["dependencies"]
    if not dependencies:
        return "ready (no dependencies)"
    read_only = task["role"] in {"architect", "reviewer", "qa"}
    blockers: list[str] = []
    for dependency_id in dependencies:
        upstream = mission_tasks.get(dependency_id)
        if upstream is None:
            blockers.append(f"{dependency_id} (issue missing)")
            continue
        if upstream["role"] in {"architect", "reviewer", "qa"}:
            if upstream["issue_state"] != "closed":
                blockers.append(f"{dependency_id} (read-only issue open)")
            continue
        matching = pull_map.get(upstream["branch"], []) if upstream["branch"] else []
        selected = matching[0] if matching else None
        if selected is None:
            blockers.append(f"{dependency_id} (no PR)")
        elif _is_merged(selected):
            continue
        elif selected.get("state") == "open" and read_only and not selected.get("draft"):
            continue
        elif selected.get("state") == "open" and selected.get("draft"):
            blockers.append(f"{dependency_id} (PR is draft)")
        elif selected.get("state") == "open":
            blockers.append(f"{dependency_id} (waiting for PR merge)")
        else:
            blockers.append(f"{dependency_id} (PR not merged)")
    return "blocked: " + "; ".join(blockers) if blockers else "ready"


def render_report(
    repository: str,
    issues: list[dict[str, Any]],
    pulls: list[dict[str, Any]],
) -> str:
    mission_tasks: dict[str, list[dict[str, Any]]] = {}
    for issue in issues:
        if "pull_request" in issue:
            continue
        task = parse_mission_task(issue)
        if task is not None:
            mission_tasks.setdefault(task["mission_id"], []).append(task)

    all_tasks = [task for tasks in mission_tasks.values() for task in tasks]
    conflicts = find_active_write_conflicts(all_tasks)
    pull_map = _pulls_by_branch(pulls)
    parsed_count = len(all_tasks)
    lines = [
        f"# Mission status — {markdown_cell(repository)}",
        "",
        f"- Mission task issues found: **{parsed_count}**",
        f"- Missions tracked: **{len(mission_tasks)}**",
        f"- Pull requests scanned: **{len(pulls)}**",
        "- Access: **read-only**",
        "- Agent execution: **not started by this report**",
        f"- Active cross-mission write-scope conflicts: **{len(conflicts)}**",
        "",
    ]

    if conflicts:
        lines.extend([
            "## Active write-scope conflicts",
            "",
            "| Task issue | Conflicting task issue | Overlapping paths |",
            "|---|---|---|",
        ])
        for conflict in conflicts:
            left = conflict["left"]
            right = conflict["right"]
            left_url = _safe_markdown_url(left["issue_url"])
            right_url = _safe_markdown_url(right["issue_url"])
            left_ref = f"[#{left['issue_number']}]({left_url})" if left_url else f"#{left['issue_number']}"
            right_ref = f"[#{right['issue_number']}]({right_url})" if right_url else f"#{right['issue_number']}"
            overlap = f"{conflict['left_path']} ↔ {conflict['right_path']}"
            lines.append(f"| {left_ref} | {right_ref} | {markdown_cell(overlap)} |")
        lines.append("")

    if not mission_tasks:
        lines.extend(["No mission-formatted task issues were found.", ""])
    for mission_id in sorted(mission_tasks):
        tasks = sorted(mission_tasks[mission_id], key=lambda item: item["task_id"])
        merged = 0
        active = 0
        blocked = 0
        for task in tasks:
            matching = pull_map.get(task["branch"], []) if task["branch"] else []
            selected = matching[0] if matching else None
            if selected and _is_merged(selected):
                merged += 1
            elif selected and selected.get("state") == "open":
                active += 1
            elif task["labels_state"] in {"blocked", "conflicting status labels"}:
                blocked += 1
        lines.extend([
            f"## Mission `{mission_id}`",
            "",
            f"- Tasks: **{len(tasks)}** · Merged PRs: **{merged}** · Open PRs: **{active}** · Blocked/label conflicts: **{blocked}**",
            "",
            "| Task | Issue | Agent / provider | Depends on | Dependency gate | Status | PR | Updated |",
            "|---|---|---|---|---|---|---|---|",
        ])
        for task in tasks:
            matching = pull_map.get(task["branch"], []) if task["branch"] else []
            selected = matching[0] if matching else None
            issue_url = _safe_markdown_url(task["issue_url"])
            issue_ref = f"[#{task['issue_number']}]({issue_url})" if issue_url else f"#{task['issue_number']}"
            pr_url = _safe_markdown_url(selected.get("html_url")) if selected else None
            pr_number = selected.get("number", "?") if selected else None
            pr_ref = f"[#{pr_number}]({pr_url})" if pr_url else (f"#{pr_number}" if selected else "—")
            status = _pull_request_status(selected, task["issue_state"])
            if selected is None and task["issue_state"] != "closed":
                if task["labels_state"] in {"blocked", "conflicting status labels"}:
                    status = task["labels_state"]
                elif task["agent"] != "not selected":
                    status = "planned / no PR"
                else:
                    status = task["labels_state"]
            elif selected is not None and task["labels_state"] not in {
                "ready / unassigned", "assigned (status not labelled)"
            }:
                status += f"; status label: {task['labels_state']}"
            if len(matching) > 1:
                status += f" ({len(matching)} PRs use branch)"
            agent_provider = f"{task['agent']} / {task['provider']} ({task['role']})"
            dependencies = ", ".join(task["dependencies"]) or "—"
            dependency_gate_label = dependency_gate(
                task, mission_tasks[mission_id] and {item["task_id"]: item for item in mission_tasks[mission_id]}, pull_map
            )
            task_label = task["task_id"] + " — " + str(task["title"])
            lines.append(
                f"| {markdown_cell(task_label)} | {issue_ref} | {markdown_cell(agent_provider)} | "
                f"{markdown_cell(dependencies)} | {markdown_cell(dependency_gate_label)} | {markdown_cell(status)} | {pr_ref} | "
                f"{short_date(task['updated_at'])} |"
            )
        lines.append("")

    lines.extend([
        "## How to read this board",
        "",
        "- GitHub task issues are the durable mission ledger; this report does not create or edit records.",
        "- PRs are linked by the exact task branch declared in the issue packet.",
        "- A merged PR is not silently treated as a closed issue; the report shows that mismatch.",
        "- A task without a linked PR is not assumed to be running or complete.",
        "- Open writer issues retain their declared paths as active ownership; overlapping paths across missions are flagged. Closed issues and read-only reviewers/QA do not hold write ownership.",
        "- Only extracted mission metadata is shown; arbitrary issue bodies are never reproduced.",
        "- No agent was launched, assigned, merged, or deployed by this report.",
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
        issues = github_get_all(api_url, f"/repos/{repository}/issues?state=all&per_page=100", token)
        pulls = github_get_all(api_url, f"/repos/{repository}/pulls?state=all&per_page=100", token)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(render_report(repository, issues, pulls), end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
