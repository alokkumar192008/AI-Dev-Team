#!/usr/bin/env python3
"""Plan bounded, provider-neutral multi-agent missions without dispatching agents."""
from __future__ import annotations
import hashlib, json, re, sys
from typing import Any

REPO_RE = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")
PROVIDER_RE = re.compile(r"[a-z][a-z0-9_-]{0,31}")
PATH_RE = re.compile(r"[A-Za-z0-9_.@+-]+(?:/[A-Za-z0-9_.@+-]+)*")
ROLES = {"architect", "implementer", "reviewer", "qa", "integrator"}
READ_ONLY = {"architect", "reviewer", "qa"}
SECRETS = [re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"), re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"), re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"), re.compile(r"\bsk-[A-Za-z0-9]{24,}\b")]

def text(value: Any, field: str, limit: int, multiline: bool = False) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text.")
    value = value.strip()
    if not value or len(value) > limit:
        raise ValueError(f"{field} must contain 1 to {limit} characters.")
    if any(ord(c) < 32 and c not in ("\n", "\t") for c in value):
        raise ValueError(f"{field} contains control characters.")
    if not multiline and ("\n" in value or "\r" in value):
        raise ValueError(f"{field} must be a single line.")
    return value

def strings(value: Any, field: str, maximum: int = 30) -> list[str]:
    if not isinstance(value, list) or not 1 <= len(value) <= maximum:
        raise ValueError(f"{field} must contain 1 to {maximum} items.")
    return [text(item, field, 500) for item in value]

def build_mission_plan(data: Any) -> dict[str, Any]:
    """Validate one mission, then return issue-ready task packets in dependency order."""
    required_top = {"mission_id", "repository", "goal", "no_spend", "tasks"}
    if not isinstance(data, dict) or set(data) != required_top:
        raise ValueError("Mission must contain exactly mission_id, repository, goal, no_spend, tasks.")
    serialized = json.dumps(data, ensure_ascii=True, sort_keys=True)
    if any(pattern.search(serialized) for pattern in SECRETS):
        raise ValueError("Possible credential detected; remove and revoke it before resubmitting.")
    mission_id, repository = data["mission_id"], data["repository"]
    goal = text(data["goal"], "Mission goal", 2000, True)
    if not isinstance(mission_id, str) or not ID_RE.fullmatch(mission_id):
        raise ValueError("mission_id must be a lowercase ID using letters, digits, and hyphens.")
    if not isinstance(repository, str) or not REPO_RE.fullmatch(repository) or any(p in {".", ".."} for p in repository.split("/")):
        raise ValueError("repository must be a safe owner/repository name.")
    if data["no_spend"] is not True:
        raise ValueError("no_spend must be true.")
    raw_tasks = data["tasks"]
    if not isinstance(raw_tasks, list) or not 1 <= len(raw_tasks) <= 12:
        raise ValueError("A mission must contain 1 to 12 tasks.")

    required = {"task_id", "title", "provider", "agent_name", "role", "depends_on", "allowed_paths", "acceptance_criteria", "out_of_scope", "instructions", "risk"}
    tasks: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(raw_tasks, 1):
        if not isinstance(item, dict) or set(item) != required:
            raise ValueError(f"Task {index} must contain exactly the documented fields.")
        tid, provider, role = item["task_id"], item["provider"], item["role"]
        if not isinstance(tid, str) or not ID_RE.fullmatch(tid) or tid in tasks:
            raise ValueError(f"Task {index} has an invalid or duplicate task_id.")
        if not isinstance(provider, str) or not PROVIDER_RE.fullmatch(provider):
            raise ValueError(f"Task {tid} has an invalid provider identifier.")
        if not isinstance(role, str) or role not in ROLES:
            raise ValueError(f"Task {tid} has an unsupported role.")
        if not isinstance(item["risk"], str) or item["risk"] not in {"low", "medium"}:
            raise ValueError(f"Task {tid} risk must be low or medium.")
        deps = item["depends_on"]
        if not isinstance(deps, list) or len(deps) > 12 or any(not isinstance(d, str) or not ID_RE.fullmatch(d) for d in deps) or len(set(deps)) != len(deps):
            raise ValueError(f"Task {tid} has invalid dependencies.")
        paths = strings(item["allowed_paths"], f"Task {tid} allowed_paths")
        for path in paths:
            parts = path.split("/")
            if len(path) > 240 or not PATH_RE.fullmatch(path) or any(p in {"", ".", ".."} or p.lower() == ".git" for p in parts):
                raise ValueError(f"Task {tid} contains an unsafe repository-relative path.")
        if len(set(paths)) != len(paths):
            raise ValueError(f"Task {tid} repeats an allowed path.")
        tasks[tid] = {
            "task_id": tid, "title": text(item["title"], f"Task {tid} title", 180),
            "provider": provider, "agent_name": text(item["agent_name"], f"Task {tid} agent_name", 80),
            "role": role, "depends_on": deps, "allowed_paths": paths,
            "acceptance_criteria": strings(item["acceptance_criteria"], f"Task {tid} acceptance_criteria"),
            "out_of_scope": strings(item["out_of_scope"], f"Task {tid} out_of_scope"),
            "instructions": text(item["instructions"], f"Task {tid} instructions", 4000, True),
            "risk": item["risk"],
        }

    # Stable topological ordering; fail closed on missing references and cycles.
    for tid, task in tasks.items():
        if tid in task["depends_on"] or any(dep not in tasks for dep in task["depends_on"]):
            raise ValueError(f"Task {tid} has a self or unknown dependency.")
    remaining = {tid: set(task["depends_on"]) for tid, task in tasks.items()}
    order: list[str] = []
    while remaining:
        ready = [tid for tid in tasks if tid in remaining and not remaining[tid]]
        if not ready:
            raise ValueError("Mission dependencies contain a cycle.")
        for tid in ready:
            order.append(tid)
            del remaining[tid]
        for dependencies in remaining.values():
            dependencies.difference_update(ready)

    # A writer may own a path only once; Architects, reviewers, and QA never write.
    owners: list[tuple[str, str]] = []
    for tid in order:
        task = tasks[tid]
        if task["role"] in READ_ONLY:
            continue
        for path in task["allowed_paths"]:
            current = path.casefold()
            for previous_path, previous_task in owners:
                previous = previous_path.casefold()
                if current == previous or current.startswith(previous + "/") or previous.startswith(current + "/"):
                    raise ValueError(f"File ownership overlaps between tasks {previous_task} and {tid}.")
            owners.append((path, tid))

    packets = []
    for tid in order:
        task = tasks[tid]
        read_only = task["role"] in READ_ONLY
        dependencies = ", ".join(task["depends_on"]) or "None"
        if not task["depends_on"]:
            wait = "No upstream task dependency."
        elif read_only:
            wait = "Wait until every upstream writer PR is non-draft and ready for review, and every read-only dependency issue is closed."
        else:
            wait = "Wait until every upstream writer PR is approved and merged into main, and every read-only dependency issue is closed."
        branch = None if read_only else f"agent/{mission_id}/{tid}-{task['role']}"
        body = "\n".join([
            f"# {task['title']}", "", "## Mission", f"- Mission ID: {mission_id}", f"- Goal: {goal}", f"- Repository: {repository}", "",
            "## Assignment", f"- Task ID: {mission_id}-{tid}", f"- Agent: {task['agent_name']}", f"- Provider: {task['provider']}", f"- Role: {task['role']}", f"- Risk: {task['risk']}", f"- Depends on: {dependencies}",
            f"- Branch: {branch}" if branch else "- Branch: none (read-only role)", f"- Start condition: {wait}", "",
            "## Scope (read-only)" if read_only else "## Owned files (write scope)", *[f"- {path}" for path in task["allowed_paths"]], "",
            "## Acceptance criteria", *[f"- [ ] {criterion}" for criterion in task["acceptance_criteria"]], "", "## Out of scope", *[f"- {item}" for item in task["out_of_scope"]], "",
            "## Instructions", task["instructions"], "", "## Required hand-off",
            "- Read AGENTS.md and the repository contribution protocol first.",
            "- Architect, Reviewer, and QA tasks are read-only; do not edit, push, or create a branch." if read_only else "- Work only in the assigned paths; use the task-specific branch and open a PR.",
            "- Report changed paths, commit SHA, checks actually run, results, and blockers.",
            "- A packet is not proof that an agent has started; report a launch only after provider confirmation.",
            "- Do not merge, deploy, publish, add credentials, or enable paid services.", "", "The Product Owner makes the final merge decision.",
        ])
        fingerprint = hashlib.sha256(json.dumps(task, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        packets.append({"task_id": tid, "request_id": f"{mission_id}-{tid}", "fingerprint": fingerprint,
            "title": f"[{mission_id}/{tid}] {task['title']}", "provider": task["provider"],
            "agent_name": task["agent_name"], "role": task["role"], "depends_on": task["depends_on"],
            "allowed_paths": task["allowed_paths"], "branch": branch, "base_ref": None if read_only else "main",
            "issue_body": body})
    return {"mission_id": mission_id, "repository": repository, "task_order": order, "tasks": packets,
        "dispatch_note": "Plan only. No GitHub issue was created and no agent was launched."}

def main() -> int:
    try:
        plan = build_mission_plan(json.load(sys.stdin))
    except (ValueError, json.JSONDecodeError, OSError) as error:
        print(f"Mission rejected: {error}", file=sys.stderr)
        return 1
    print(json.dumps(plan, indent=2, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
