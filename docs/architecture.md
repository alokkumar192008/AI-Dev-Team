# Architecture

## Design decision
Use GitHub as the durable control plane rather than building a custom always-on server first.

GitHub provides the task queue (Issues), workspaces and isolation (branches), review gates (Pull Requests), deterministic automation (Actions), and an audit trail (commits and discussions). This keeps the system accessible from a phone and minimizes infrastructure.

## Logical components

| Component | Responsibility | Initial implementation |
|---|---|---|
| Product owner | Defines goals and approves consequential decisions | Human |
| Coordinator | Breaks goals into tasks, chooses agents, prevents collisions, reports progress | ChatGPT acting as project manager; `scripts/agent_coordinator.py` provides a fail-closed contract/core |
| Task ledger | Stores scope, owner, status, criteria, and blockers | GitHub Issues |
| Packet builder | Validates issue structure and prepares a safe hand-off prompt | Manual GitHub Actions workflow + Python standard library |
| Primary coding agent | Researches, implements, explains, and opens a PR | Google Antigravity Remote Agents Free baseline |
| Optional agents | Provide additional work only when suitable free access already exists | Copilot/other tools behind verified capability gates; none is currently enabled for automatic dispatch |
| Workspace isolation | Prevents agents editing the same working tree | One branch / PR per task |
| Verification | Runs repeatable checks independent of agent claims | GitHub Actions |
| Review gate | Challenges implementation and checks diffs | Separate reviewer agent + human |
| Shared memory | Preserves decisions and hand-offs | AGENTS.md, docs, issues, PRs |

## Free execution path

The default agent is Google Antigravity Remote Agents on a personal Google Account Free plan. The owner launches a remote session manually from a mobile browser and attaches this GitHub repository. The Free plan has baseline quota limits and does not include scheduled Cloud Automations.

The **Prepare agent task** workflow reads one open task issue using the workflow-provided GitHub token with read-only permissions, validates the packet, and writes the prompt to the run summary and a short-lived artifact. It does not launch an agent, change repository data, or use an AI API.

There is no supported public workflow in this repository for creating an Antigravity Remote Agent session automatically. The manual launch is intentional.

The provider-neutral coordinator validates a JSON intake, rejects repositories outside its allowlist, and requires an available, verified, automatic-dispatch capability before calling an adapter. The built-in Antigravity adapter is manual-only and Copilot remains unconfigured. Records and writer locks exist only in the current process; durable GitHub persistence, account capability checks, and real provider adapters remain future work. See [Provider-neutral orchestration](provider-neutral-orchestration.md).

## Optional Copilot path

Copilot plan-level documentation includes agents with Copilot Student, subject to account, repository, and organization settings. That does not prove this account/repository can dispatch. Issue assignment and the Agent Tasks API have different authentication and permission requirements. Until those gates are checked and a safe user-token flow is approved, Copilot is not part of the execution path. Do not upgrade or enable paid access for this project.

## Task lifecycle
proposed -> ready -> packet-prepared -> assigned -> working -> review -> accepted / changes-requested -> merged

blocked can be used from any active state. Preparing a packet does not assign an agent or imply that work has started. Closing an issue does not mean its code is merged.

## Concurrency
Different agents may work in parallel only when their file ownership areas do not overlap. For a first run, use one primary agent. Antigravity subagents may be used for independent research or review, but they must not edit the same files as the primary agent.

## Why no custom server?
A persistent server adds hosting, authentication, monitoring, and maintenance before proving GitHub's native primitives insufficient. GitHub Issues, Actions, and PRs remain the source of truth.
