#!/usr/bin/env python3
"""Dependency-free structural and secret-hygiene checks for AI-Dev-Team."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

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
    "docs/provider-neutral-orchestration.md",
    "docs/mission-planning.md",
    "docs/mission-status.md",
    "docs/mission-fanout.md",
    "scripts/mission_planner.py",
    "scripts/mission_fanout.py",
    "scripts/mission_status.py",
    "tests/test_mission_planner.py",
    "tests/test_mission_fanout.py",
    "tests/test_mission_status.py",
    "scripts/agent_coordinator.py",
    "scripts/team_status.py",
    "scripts/task_packet.py",
    "scripts/prepare_agent_task.py",
    "tests/test_team_status.py",
    "tests/test_agent_coordinator.py",
    "tests/test_task_packet.py",
    "tests/test_prepare_agent_task.py",
    "tests/test_validate_repo.py",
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

REQUIRED_READ_PERMISSIONS = {
    "team-status.yml": ("contents", "issues", "pull-requests"),
    "prepare-agent-task.yml": ("contents", "issues"),
}
ALLOWED_PERMISSION_LEVELS = {"read", "none"}
RUBY_YAML_TO_JSON = r'''
require "yaml"
require "json"

scanner = Psych::ScalarScanner.new(Psych::ClassLoader::Restricted.new([], []))

def scalar_value(node, scanner)
  if node.quoted || node.tag == "tag:yaml.org,2002:str"
    node.value
  else
    scanner.tokenize(node.value)
  end
end

def check_node(node, path, scanner, root_keys)
  case node
  when Psych::Nodes::Alias
    raise "YAML aliases are not allowed at #{path}"
  when Psych::Nodes::Mapping
    seen_decoded = {}
    seen_raw = {}
    seen_json = {}
    seen_ci = {}
    seen_on_equiv = nil
    ci_scope = path == "$" || path == "$.on" || path == "$.permissions" || path == "$.jobs" || path.end_with?(".permissions")

    node.children.each_slice(2) do |key_node, val_node|
      unless key_node.is_a?(Psych::Nodes::Scalar)
        raise "Non-scalar YAML mapping key at #{path}"
      end
      if key_node.tag == "tag:yaml.org,2002:merge" || (!key_node.quoted && key_node.value == "<<")
        raise "YAML merge key '<<' is not allowed at #{path}"
      end
      decoded = scalar_value(key_node, scanner)
      raw = key_node.value
      json_key = decoded.to_s
      is_on_equiv = path == "$" && (decoded == true || raw.downcase == "on")

      if is_on_equiv && !seen_on_equiv.nil?
        raise "Duplicate YAML key '#{raw}' (conflicts with '#{seen_on_equiv}') at #{path}"
      end
      if seen_decoded.key?([decoded.class, decoded])
        raise "Duplicate YAML key '#{raw}' (conflicts with '#{seen_decoded[[decoded.class, decoded]]}') at #{path}"
      end
      if seen_raw.key?(raw)
        raise "Duplicate YAML key '#{raw}' (conflicts with '#{seen_raw[raw]}') at #{path}"
      end
      if seen_json.key?(json_key)
        raise "Duplicate YAML key '#{raw}' (conflicts with '#{seen_json[json_key]}') at #{path}"
      end
      if ci_scope && seen_ci.key?(json_key.downcase)
        raise "Duplicate YAML key '#{raw}' (conflicts with '#{seen_ci[json_key.downcase]}') at #{path}"
      end

      seen_decoded[[decoded.class, decoded]] = raw
      seen_raw[raw] = raw
      seen_json[json_key] = raw
      seen_ci[json_key.downcase] = raw if ci_scope
      seen_on_equiv = raw if is_on_equiv

      if path == "$"
        root_keys << {
          "raw" => raw,
          "quoted" => !!key_node.quoted,
          "tag" => key_node.tag,
          "decoded_is_true" => (decoded == true),
          "json_key" => json_key,
        }
      end

      child_label = is_on_equiv ? "on" : json_key
      check_node(val_node, "#{path}.#{child_label}", scanner, root_keys)
    end
  when Psych::Nodes::Sequence
    node.children.each_with_index do |item, idx|
      check_node(item, "#{path}[#{idx}]", scanner, root_keys)
    end
  when Psych::Nodes::Document
    node.children.each { |child| check_node(child, path, scanner, root_keys) }
  when Psych::Nodes::Scalar
    nil
  else
    raise "Unsupported YAML node #{node.class} at #{path}"
  end
end

input = STDIN.read
stream = Psych.parse_stream(input)
if stream.nil? || stream.children.empty?
  raise "Workflow YAML document is empty"
end
if stream.children.length != 1
  raise "Multi-document YAML is not allowed (#{stream.children.length} documents found)"
end
root_keys = []
check_node(stream.children.first, "$", scanner, root_keys)
doc = YAML.safe_load(input, permitted_classes: [], aliases: false)
puts JSON.generate({ "doc" => doc, "root_keys" => root_keys })
'''


def _parse_workflow_yaml(name: str, text: str) -> Any:
    try:
        proc = subprocess.run(
            ["ruby", "-e", RUBY_YAML_TO_JSON],
            input=text,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=10,
            check=False,
        )
    except FileNotFoundError:
        raise RuntimeError(
            f"Cannot validate {name}: ruby is required to parse workflow YAML safely."
        ) from None
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"Cannot validate {name}: YAML parser timed out.") from None
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip().splitlines()
        summary = detail[0] if detail else f"exit code {proc.returncode}"
        raise RuntimeError(f"Invalid YAML in {name}: {summary}")
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError:
        raise RuntimeError(f"Cannot validate {name}: YAML parser returned invalid JSON.") from None


def _validate_permission_map(name: str, label: str, permissions: Any) -> list[str]:
    if not isinstance(permissions, dict):
        return [
            f"{name} {label} must define permissions as a mapping with only read or none values."
        ]
    errors: list[str] = []
    for scope, level in permissions.items():
        if (
            not isinstance(scope, str)
            or not isinstance(level, str)
            or level not in ALLOWED_PERMISSION_LEVELS
        ):
            errors.append(
                f"{name} {label} must not request non-read permission '{scope}: {level}'."
            )
    return errors


def validate_workflow_text(name: str, text: str) -> list[str]:
    """Validate manual-only triggers and read/none permissions via Ruby YAML.safe_load."""
    try:
        parsed = _parse_workflow_yaml(name, text)
    except RuntimeError as exc:
        return [str(exc)]

    if not isinstance(parsed, dict) or "doc" not in parsed or "root_keys" not in parsed:
        return [f"Cannot validate {name}: YAML parser returned unexpected structure."]

    doc = parsed["doc"]
    root_keys = parsed["root_keys"]
    if not isinstance(doc, dict) or not isinstance(root_keys, list):
        return [f"{name} must be a YAML mapping."]

    errors: list[str] = []

    trigger_entries = [
        entry
        for entry in root_keys
        if isinstance(entry, dict)
        and (entry.get("decoded_is_true") is True or str(entry.get("raw", "")).lower() == "on")
    ]
    if len(trigger_entries) > 1:
        errors.append(f"{name} has ambiguous 'on' trigger keys.")
    elif not trigger_entries:
        errors.append(f"{name} must be manually triggered.")
    else:
        entry = trigger_entries[0]
        raw_key = entry.get("raw")
        tag = entry.get("tag")
        quoted = bool(entry.get("quoted"))
        valid_on_key = (
            raw_key == "on"
            and tag != "tag:yaml.org,2002:bool"
            and (quoted or tag is None or tag == "tag:yaml.org,2002:str")
        )
        if not valid_on_key:
            errors.append(
                f"{name} must use an exact lowercase 'on' trigger key (got '{raw_key}')."
            )
        else:
            json_key = entry.get("json_key")
            on_value = doc.get(json_key) if isinstance(json_key, str) else None
            if isinstance(on_value, str):
                if on_value != "workflow_dispatch":
                    errors.append(f"{name} must only use the workflow_dispatch trigger.")
            elif isinstance(on_value, list):
                if not on_value or not all(item == "workflow_dispatch" for item in on_value):
                    errors.append(f"{name} must only use the workflow_dispatch trigger.")
            elif isinstance(on_value, dict):
                if set(on_value.keys()) != {"workflow_dispatch"}:
                    errors.append(f"{name} must only use the workflow_dispatch trigger.")
                elif on_value["workflow_dispatch"] is not None and not isinstance(
                    on_value["workflow_dispatch"], dict
                ):
                    errors.append(f"{name} has an invalid workflow_dispatch trigger configuration.")
            else:
                errors.append(f"{name} must only use the workflow_dispatch trigger.")

    permissions = doc.get("permissions")
    if not isinstance(permissions, dict):
        errors.append(
            f"{name} must define top-level permissions as a mapping with only read or none values."
        )
    else:
        for scope in REQUIRED_READ_PERMISSIONS.get(name, ()):
            if permissions.get(scope) != "read":
                errors.append(f"{name} must grant {scope}: read.")
        errors.extend(_validate_permission_map(name, "top-level", permissions))

    jobs = doc.get("jobs")
    if jobs is not None:
        if not isinstance(jobs, dict):
            errors.append(f"{name} jobs section must be a YAML mapping.")
        else:
            for job_name, job_cfg in jobs.items():
                if isinstance(job_cfg, dict) and "permissions" in job_cfg:
                    errors.extend(
                        _validate_permission_map(
                            name, f"job '{job_name}'", job_cfg["permissions"]
                        )
                    )

    return errors


def validate_repo(root: Path = ROOT) -> tuple[list[str], int]:
    errors: list[str] = []

    for relative in REQUIRED_FILES:
        path = root / relative
        if not path.is_file():
            errors.append(f"Missing required file: {relative}")
        elif not path.read_text(encoding="utf-8").strip():
            errors.append(f"Required file is empty: {relative}")

    for relative in AGENT_FILES:
        path = root / relative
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
        if not (root / relative).is_file():
            errors.append(f"Missing native agent profile: {relative}")

    native_agent_dir = root / ".agents" / "agents"
    native_agent_paths = sorted(native_agent_dir.glob("*.md")) if native_agent_dir.is_dir() else []
    for path in native_agent_paths:
        relative = str(path.relative_to(root))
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
        workflow_path = root / ".github/workflows" / relative
        if not workflow_path.is_file():
            continue
        workflow = workflow_path.read_text(encoding="utf-8")
        errors.extend(validate_workflow_text(relative, workflow))

    for path in root.rglob("*"):
        if not path.is_file() or ".git" in path.parts:
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for pattern in SECRET_PATTERNS:
            if pattern.search(content):
                errors.append(f"Possible credential pattern in: {path.relative_to(root)}")
                break

    return errors, len(native_agent_paths)


def main() -> int:
    errors, native_agent_count = validate_repo(ROOT)
    if errors:
        print("Repository validation failed:")
        for error in errors:
            print(f"- {error}")
        return 1

    print(
        f"Repository validation passed: {len(REQUIRED_FILES)} required files, "
        f"{len(AGENT_FILES)} agent profiles, and {native_agent_count} native agent profiles checked."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
