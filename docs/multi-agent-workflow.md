# Multi-agent workflow runbook

This runbook defines a repeatable, zero-spend multi-agent workflow for AI-Dev-Team and future repositories. It uses five distinct roles, keeps GitHub as the durable system of record, and enforces a human merge gate.

## Roles

| Role | Definition | File access | Responsibility |
|---|---|---|---|
| **Coordinator** | Main session agent | Orchestrates branches, git ops, PRs, and hand-offs | Turns the owner's goal or task issue into bounded briefs, delegates sequentially, resolves findings, prepares the PR, and waits for human approval to merge. |
| **Architect** | `.agents/agents/architect.md` | Read-only | Designs the smallest safe solution, identifies risks and trust boundaries, sets exact file ownership, acceptance criteria, and validation commands. |
| **Implementer** | `.agents/agents/implementer.md` | Sole writer (assigned files only) | Makes minimal, tested edits on a task-specific branch within the exact assigned file list. Never merges or commits to `main`. |
| **Reviewer** | `.agents/agents/reviewer.md` | Read-only | Independently inspects the diff for correctness, security, edge cases, scope, regressions, and secret hygiene. Reports findings by severity with file and line references. |
| **QA** | `.agents/agents/qa.md` | Read-only | Plans and runs deterministic verification against acceptance criteria, checks boundary/error paths, and reports exact command outputs and remaining gaps. |

The repository owner acts as the **product owner** and final approval authority. Agents propose decisions; they never approve or merge their own work.

The provider adapter contract and current capability gates are documented in [Provider-neutral orchestration](provider-neutral-orchestration.md). These primitives do not replace the role hand-off sequence or imply that any external agent has been started.

## Native Antigravity subagents and compatibility

- **Native definitions (`.agents/agents/*.md`):** Used by Antigravity sessions via `define_subagent` and `invoke_subagent`. Each file uses YAML frontmatter with `name` (matching the file stem), `description`, `subagent: true`, and `mainAgent: false`.
  - **Omit `tools:` and `model:`:** Do not put unverified `tools:` lists in `.agents/agents/*.md` frontmatter (unmapped tool names can stall subagents). Omitting `model:` inherits the active session model cleanly.
- **Legacy/compatibility profiles (`.github/agents/*.agent.md`):** Retained for cross-tool portability (for example, GitHub Copilot or other coding tools that read `.github/agents/`). Both sets stay aligned in role intent; `scripts/validate_repo.py` checks both.

## Workspace constraint (`inherit` mode)

When subagents run in `inherit` mode, they share the same workspace directory rather than isolated worktrees:

- **One writer at a time:** Only the **Implementer** edits files, and only within its explicitly assigned file list.
- **Sequential writes:** Never run two writing subagents concurrently.
- **Parallel reads are safe:** Read-only specialists (**Reviewer** and **QA**, or research checks) may run in parallel **after** the Implementer has finished writing.
- **No overlapping edits:** Re-run **Implementer** sequentially to fix any findings from **Reviewer** or **QA**, then re-verify.

## Step-by-step flow

```mermaid
flowchart TD
    Issue["Owner creates Agent task issue on GitHub"] --> Coord["Coordinator prepares task brief on task branch"]
    Coord --> Arch["Architect (read-only): plan, file list, criteria, checks"]
    Arch --> Gate1{"Plan clear and scoped?"}
    Gate1 -- No --> Arch
    Gate1 -- Yes --> Impl["Implementer (sole writer): edit assigned files and tests"]
    Impl --> Parallel["Reviewer and QA run in parallel (read-only)"]
    Parallel --> Rev["Reviewer: diff, security, scope"]
    Parallel --> Qa["QA: automated checks and outputs"]
    Rev --> Gate2{"Any blocking findings?"}
    Qa --> Gate2
    Gate2 -- Yes --> Impl
    Gate2 -- No --> PR["Coordinator commits, pushes branch, opens PR"]
    PR --> Human{"Product owner reviews and merges"}
```

### Checklist for each task

1. **Task definition (GitHub):** Create or pick an issue using the **Agent task** template. Optionally run **Actions -> Prepare agent task** to build a validated Markdown packet.
2. **Branch setup (Coordinator):** Start from the base branch (usually `main`) on a dedicated task branch (for example, `agent/<short-topic>`). Never work directly on `main`.
3. **Architecture pass (Architect, read-only):** Produce the smallest plan, exact file allowlist, acceptance criteria, edge cases, and validation commands.
4. **Implementation pass (Implementer, sole writer):** Read `AGENTS.md` and target files first. Edit only the assigned files. Add or update deterministic unit tests. Run checks before handing back.
5. **Independent verification (Reviewer + QA, read-only in parallel):**
   - Reviewer checks the real diff against every acceptance criterion, error path, security invariant, and file boundary.
   - QA runs reproducible validation and test commands and reports actual outputs and unverified gaps.
6. **Remediation loop (if needed):** If Reviewer or QA finds defects, the Coordinator dispatches a follow-up **Implementer** pass (sequentially), followed by re-verification on the changed scope.
7. **Proposal (Coordinator):** Commit only intended files, push the task branch, and open a pull request linking the issue with the complete hand-off report.
8. **Human gate (Product owner):** Review the PR diff and checks on GitHub. Merge only after explicit human approval.

## Hand-off contract

Every hand-off between specialists and every pull request must include:

- **What changed:** concise summary mapped to acceptance criteria.
- **Exact files changed:** list of created/modified files (confirming zero out-of-scope edits).
- **Checks actually run and results:** exact commands and pass/fail outputs (never claim an unrun test passed).
- **Known limitations and unrun checks:** explicit gaps, manual checks still needed, or environment assumptions.
- **Risks and human decisions needed:** security, compatibility, quota, or policy questions for the owner.

## Evidence required before opening a PR

For Python/docs changes in this repository, require fresh passing outputs after the final edit:

- `python3 scripts/validate_repo.py`
- `python3 -m unittest discover -s tests -v`
- `python3 -m compileall -q scripts tests`
- `git status --short` (confirming only intended files are modified/added)
- Reviewer verdict with file/line references (or explicit statement of what was checked when no findings remain)
- QA report confirming command outputs and noting any unverified paths
- `scripts/validate_repo.py` parses `team-status.yml` and `prepare-agent-task.yml` with Ruby `Psych.parse_stream` and `YAML.safe_load` (failing closed if Ruby is unavailable, YAML is invalid, multi-document, or contains aliases, merge keys, non-scalar keys, or duplicate keys at any nesting level including quoted/unquoted and YAML 1.1 equivalents), enforcing a strict `workflow_dispatch`-only trigger allowlist and `read`/`none`-only permissions at both top level and every job level (plus required `read` scopes).
- Optional UI check: when a task changes web UI or browser-rendered behavior, verify the user flow end-to-end with the `browser` tool (outside deterministic CI/unit checks) and record what was checked and any limitations.


## GitHub as the durable record

- Chat transcripts and ephemeral subagent memories are working context, not the source of truth.
- Durable artifacts live in GitHub: task issues, pull requests, diffs, review comments, CI logs, and decision records under `docs/decisions/`.
- Report and task-packet workflows (`team-status.yml`, `prepare-agent-task.yml`) are read-only and manually dispatched (`workflow_dispatch`); CI validation (`validate.yml`) runs read-only on `pull_request`, `push` to `main`, and `workflow_dispatch`.
- Do not place FitStep or other private project material in this public repository.

## Zero-spend rules

- **Target extra spend: ₹0 / $0.**
- Rely on Python's standard library and GitHub-native features; do not add paid dependencies, cloud infrastructure, or external servers.
- Do not add Gemini API keys, paid AI-credit overages, Copilot API tokens, purchased credits, or paid subscriptions.
- If a free quota is exhausted, stop. Do not upgrade or enable billing; wait for quota refresh or hand off to another already-free tool.
- Never commit secrets, FitStep/private project content, or ask the owner to paste credentials into chat.

## Honest limitations

- **Account-dependent availability:** Access to Antigravity Remote Agents, baseline Free quotas, and Cloud Automations depends on Google's current plan rules and the personal account being used; do not assume fixed quota numbers or guaranteed automation availability.
- **Manual launch:** No issue, label, comment, or push event automatically starts an agent session.
- **Shared workspace in `inherit` mode:** Parallel writing is unsafe without separate isolated worktrees; this workflow enforces sequential single-writer execution instead.
- **No auto-merge:** A pull request is a proposal, never permission to merge. Human review and merge remain mandatory.
- **Mocked vs live API checks:** Unit tests cover mocked GitHub API responses and error handling without making network calls; live GitHub Actions execution still needs manual verification when workflows change.
