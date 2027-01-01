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
    "docs/multi-agent-workflow.md",
    "docs/team-status.md",
    "docs/security-and-costs.md",
    "docs/integrations/antigravity.md",
    "docs/integrations/copilot.md",
    "scripts/team_status.py",
    "scripts/task_packet.py",
    "scripts/prepare_agent_task.py",
    "tests/test_team_status.py",
    "tests/test_task_packet.py",
    "tests/test_prepare_agent_task.py",
    ".github/workflows/validate.yml",
    ".github/workflows/team-status.yml",
    ".github/workflows/prepare-agent-task.yml",
    ".github/ISSUE_TEMPLATE/agent-task.yml",
)

AGENT_FILES = (
    ".github/agents/architect.agent.md",
    ".github/agents/implementer.agent.md",
    ".github/agents/reviewer.agent.md",
    ".github/agents/qa.agent.md",
)

NATIVE_AGENT_FILES = (
    ".agents/agents/architect.md",
    ".agents/agents/implementer.md",
    ".agents/agents/reviewer.md",
    ".agents/agents/qa.md",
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

for relative in NATIVE_AGENT_FILES:
    if not (ROOT / relative).is_file():
        errors.append(f"Missing native agent profile: {relative}")

native_agent_dir = ROOT / ".agents" / "agents"
native_agent_paths = sorted(native_agent_dir.glob("*.md")) if native_agent_dir.is_dir() else []
for path in native_agent_paths:
    relative = str(path.relative_to(ROOT))
    content = path.read_text(encoding="utf-8")
    if not content.startswith("---\n"):
        errors.append(f"Native agent profile needs YAML frontmatter: {relative}")
        continue
    end_idx = content.find("\n---\n", 3)
    if end_idx == -1:
        errors.append(f"Native agent profile needs closing YAML frontmatter delimiter: {relative}")
        continue
    frontmatter = content[4:end_idx]
    body = content[end_idx + 5:]
    if not body.strip():
        errors.append(f"Native agent profile body is empty: {relative}")
    name_match = re.search(r"(?m)^name:\s*(\S+)\s*$", frontmatter)
    if not name_match:
        errors.append(f"Native agent profile is missing a single-token name: {relative}")
    elif name_match.group(1) != path.stem:
        errors.append(
            f"Native agent profile name '{name_match.group(1)}' must match file stem '{path.stem}': {relative}"
        )
    desc_match = re.search(r"(?m)^description:[ \t]*(.*)$", frontmatter)
    if not desc_match:
        errors.append(f"Native agent profile is missing description: {relative}")
    else:
        desc_val = desc_match.group(1).strip()
        if re.fullmatch(r"[|>][+-]?", desc_val):
            after_lines = frontmatter[desc_match.end():].lstrip("\r\n").splitlines()
            has_block_text = False
            for after_line in after_lines:
                if not after_line.strip():
                    continue
                if len(after_line) - len(after_line.lstrip(" \t")) > 0:
                    has_block_text = True
                break
            if not has_block_text:
                errors.append(f"Native agent profile description is empty: {relative}")
        else:
            if (
                len(desc_val) >= 2
                and desc_val[0] == desc_val[-1]
                and desc_val[0] in {'"', "'"}
            ):
                desc_unquoted = desc_val[1:-1].strip()
            else:
                desc_unquoted = desc_val
            if not desc_unquoted:
                errors.append(f"Native agent profile description is empty: {relative}")
    if not re.search(r"(?m)^subagent:\s*true\s*$", frontmatter):
        errors.append(f"Native agent profile must set subagent: true: {relative}")
    if not re.search(r"(?m)^mainAgent:\s*false\s*$", frontmatter):
        errors.append(f"Native agent profile must set mainAgent: false: {relative}")
    in_block_scalar = False
    block_indent = 0
    for line in frontmatter.splitlines():
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" \t"))
        if in_block_scalar:
            if indent > block_indent:
                continue
            in_block_scalar = False
        key_match = re.match(r"^[ \t]*([A-Za-z0-9_-]+)[ \t]*:(.*)$", line)
        if key_match:
            key_name = key_match.group(1)
            key_value = key_match.group(2).strip()
            if key_name == "tools":
                errors.append(
                    f"Native agent profile must not define tools: (unmapped tool names can stall subagents): {relative}"
                )
            elif key_name == "model":
                errors.append(
                    f"Native agent profile must not define model: (omit to inherit session model): {relative}"
                )
            if re.fullmatch(r"[|>][+-]?", key_value):
                in_block_scalar = True
                block_indent = indent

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

print(
    f"Repository validation passed: {len(REQUIRED_FILES)} required files, "
    f"{len(AGENT_FILES)} agent profiles, and {len(native_agent_paths)} native agent profiles checked."
)
