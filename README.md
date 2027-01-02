# AI-Dev-Team

A GitHub-first control centre for coordinating cloud coding agents from a phone.

The aim: one task queue, clear ownership, isolated agent work, independent checks, and a human decision before anything is merged. GitHub is the shared memory and hand-off point; no laptop, Termux server, or always-on machine is required.

## What is ready
- Repository-wide agent rules and architect, implementer, reviewer, and QA profiles.
- A mobile-friendly Agent task issue template with required scope and acceptance criteria.
- A manual **Prepare agent task** workflow that validates an issue and creates a copyable hand-off packet.
- A manual, read-only team status report.
- A provider-neutral, fail-closed coordinator contract with deterministic fake-provider tests.
- A dependency-aware mission planner for 1–12 tasks, including dependency and write-ownership checks plus agent-specific issue bodies.
- A mission-grouped, read-only GitHub issue/PR board that flags cross-mission writer path conflicts.
- An approval-gated, duplicate-safe issue fan-out command (dry-run by default).
- Deterministic repository checks and dependency-free Python unit tests.

## Free-first operating model
Google Antigravity Remote Agents on a personal Google Account Free plan are the default coding path. They run in Google's cloud and support GitHub repositories from a mobile browser, subject to a baseline quota that refreshes weekly. The agent is launched manually; GitHub prepares the task packet but never starts paid or unattended inference.

No AI API keys, paid API credentials, or billing setup are required. Public-repository GitHub Actions standard runners are free under GitHub's current Actions billing policy. See [Security and costs](docs/security-and-costs.md) for guardrails and [Antigravity integration](docs/integrations/antigravity.md) for the actual phone workflow.

## Intended loop
1. Product owner describes one mission and selects participating agents.
2. The mission planner validates task boundaries, dependencies, and file ownership, then produces one issue body per agent.
3. The manager reviews the packets and creates bounded task issues in the target project.
4. Agents use their supported hand-off path. Antigravity launches manually; unsupported providers are not shown as running.
5. Agents work on isolated branches and open pull requests.
6. CI, independent review, and QA check the changes; the Product Owner decides whether to merge.

Copilot and other tools remain optional alternatives only when the account already includes suitable free access. This is not an autonomous or self-launching agent system: agent execution stays explicit and human-controlled.

The mission planner produces issue-ready packets. The fan-out command can publish them to an explicitly supplied target repository only after an explicit approval flag; dry-run is the default. The read-only mission board then tracks issue and PR state. It does not dispatch provider tasks automatically. No packet is treated as proof that an agent started. See [Mission planning](docs/mission-planning.md), [Mission status board](docs/mission-status.md), and [Provider-neutral orchestration](docs/provider-neutral-orchestration.md) for contracts and limits.

## Start here
- [Quick start](docs/quickstart.md)
- [Mission planning](docs/mission-planning.md)
- [Mission status board](docs/mission-status.md)
- [Approved mission issue fan-out](docs/mission-fanout.md)
- [Architecture](docs/architecture.md)
- [Agent protocol](docs/agent-protocol.md)
- [Provider-neutral orchestration](docs/provider-neutral-orchestration.md)
- [Team status report](docs/team-status.md)
- [Security and cost controls](docs/security-and-costs.md)
- [Roadmap](docs/roadmap.md)

Do not commit credentials, send private FitStep material to this public repository, auto-merge agent work, or enable paid inference.
