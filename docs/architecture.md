# Architecture

## Design decision
Use GitHub as the durable control plane rather than building a custom always-on server first.

GitHub provides the task queue (Issues), workspaces and isolation (branches), review gates (Pull Requests), deterministic automation (Actions), and an audit trail (commits and discussions). This keeps the system accessible from a phone and minimizes infrastructure.

## Logical components

| Component | Responsibility | Initial implementation |
|---|---|---|
| Product owner | Defines goals and approves consequential decisions | Human |
| Coordinator | Breaks goals into tasks, chooses agents, prevents collisions, reports progress | ChatGPT acting as project manager |
| Task ledger | Stores scope, owner, status, criteria, and blockers | GitHub Issues |
| Coding agents | Research, design, implement, explain | Copilot cloud agent; Antigravity Remote Agents |
| Workspace isolation | Prevents agents editing the same working tree | One branch / PR per task |
| Verification | Runs repeatable checks independent of agent claims | GitHub Actions |
| Review gate | Challenges implementation and checks diffs | Separate reviewer agent + human |
| Shared memory | Preserves decisions, architecture, and hand-offs | AGENTS.md, docs, issues, PRs |

## Execution paths

### GitHub Copilot
Copilot can be started through GitHub's interface or, where the account and token qualify, through the Agent Tasks REST API. This repository includes a manual Actions dispatcher as an optional entry point. It is not automatically triggered.

### Google Antigravity
Antigravity Remote Agents provide a Google-managed cloud workspace and support GitHub-connected projects. The task is handed over through its web/mobile interface using the same task contract. This project does not assume a public API for creating Remote Agent sessions.

### Future agent paths
A new agent is added only when it can accept a scoped task, work in an isolated branch or produce a patch, report evidence, and hand off a reviewable result.

## Task lifecycle
proposed -> ready -> assigned -> working -> review -> accepted / changes-requested -> merged

blocked can be used from any active state. Closing an issue does not mean its code is merged.

## Concurrency
Different agents may work in parallel only when their file ownership areas do not overlap. If two tasks need the same files, queue one behind the other or make one a parent design task. Never ask several agents to "work on the whole project" at once.

## Why no custom server yet?
A persistent server adds hosting, authentication, monitoring, and maintenance before proving GitHub's native primitives insufficient. A lightweight dashboard can be evaluated later; the issue/PR control plane remains the source of truth.
