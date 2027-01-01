#!/usr/bin/env python3
"""Dependency-free structural and secret-hygiene checks for AI-Dev-Team."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

REQUIRED_FILES = (
    "README.md",
    "AGENTS.md",
    "docs/quickstart.md",
    "docs/architecture.md",
    "docs/agent-protocol.md",
    "docs/team-status.md",
    "docs/security-and-costs.md",
    "docs/integrations/antigravity.md",
    "docs/integrations/copilot.md",
    "scripts/team_status.py",
    "scripts/task_packet.py",
    "scripts/prepare_agent_task.py",
    "tests/test_team_status.py",
    "tests/test_task_packet.py",
    ".github/workflows/validate.yml",
    ".github/workflows/team-status.yml",
    ".github/workflows/prepare-agent-task.yml",
    ".github/workflows/dispatch-copilot-task.yml",
    ".github/ISSUE_TEMPLATE/agent-task.yml",
)

AGENT_FILES = (
    ".github/agents/architect.agent.md",
    ".github/agents/implementer.agent.md",
    ".github/agents/reviewer.agent.md",
    ".github/agents/qa.agent.md",
)

SECRET_PATTERNS = (
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9]{24,}\b"),
)

errors: list[str] = []

for relative in REQUIRED_FILES:
    path = ROOT / relative
    if not path.is_file():
        errors.append(f"Missing required file: {relative}")
    elif not path.read_text(encoding="utf-8").strip():
        errors.append(f"Required file is empty: {relative}")

for relative in AGENT_FILES:
    path = ROOT / relative
    if not path.is_file():
        errors.append(f"Missing agent profile: {relative}")
        continue
    content = path.read_text(encoding="utf-8")
    if not content.startswith("---\n") or "\n---\n" not in content[4:]:
        errors.append(f"Agent profile needs YAML frontmatter: {relative}")
        continue
    frontmatter = content.split("---", 2)[1]
    if not re.search(r"(?m)^name:\s*\S+", frontmatter):
        errors.append(f"Agent profile is missing name: {relative}")
    if not re.search(r"(?m)^description:\s*\S+", frontmatter):
        errors.append(f"Agent profile is missing description: {relative}")

for relative in ("team-status.yml", "prepare-agent-task.yml"):
    workflow_path = ROOT / ".github/workflows" / relative
    if not workflow_path.is_file():
        continue
    workflow = workflow_path.read_text(encoding="utf-8")
    if not re.search(r"(?m)^\s+workflow_dispatch:\s*$", workflow):
        errors.append(f"{relative} must be manually triggered.")
    if re.search(r"(?m)^(push|pull_request|schedule|issues|pull_request_target):", workflow):
        errors.append(f"{relative} must not have automatic triggers.")
    if relative == "team-status.yml":
        for permission in ("contents", "issues", "pull-requests"):
            if not re.search(rf"(?m)^  {re.escape(permission)}:\s*read\s*$", workflow):
                errors.append(f"Team status workflow must grant {permission}: read.")
    else:
        for permission in ("contents", "issues"):
            if not re.search(rf"(?m)^  {re.escape(permission)}:\s*read\s*$", workflow):
                errors.append(f"Task packet workflow must grant {permission}: read.")
    if re.search(r"(?m)^  (contents|issues|pull-requests):\s*write\s*$", workflow):
        errors.append(f"{relative} must not request write permissions.")

for path in ROOT.rglob("*"):
    if not path.is_file() or ".git" in path.parts:
        continue
    try:
        content = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    for pattern in SECRET_PATTERNS:
        if pattern.search(content):
            errors.append(f"Possible credential pattern in: {path.relative_to(ROOT)}")
            break

if errors:
    print("Repository validation failed:")
    for error in errors:
        print(f"- {error}")
    sys.exit(1)

print(f"Repository validation passed: {len(REQUIRED_FILES)} required files and {len(AGENT_FILES)} agent profiles checked.")
