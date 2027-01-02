# AI-Dev-Team

A GitHub-first control centre for coordinating cloud coding agents from a phone.

The aim: one task queue, clear ownership, isolated agent work, independent checks, and a human decision before anything is merged. GitHub is the shared memory and hand-off point; no laptop, Termux server, or always-on machine is required.

## What is ready
- Repository-wide agent rules and architect, implementer, reviewer, and QA profiles.
- A mobile-friendly Agent task issue template with required scope and acceptance criteria.
- A manual **Prepare agent task** workflow that validates an issue and creates a copyable hand-off packet.
- A manual, read-only team status report.
- A provider-neutral, fail-closed coordinator contract with deterministic fake-provider tests.
- Deterministic repository checks and dependency-free Python unit tests.

## Free-first operating model
Google Antigravity Remote Agents on a personal Google Account Free plan are the default coding path. They run in Google's cloud and support GitHub repositories from a mobile browser, subject to a baseline quota that refreshes weekly. The agent is launched manually; GitHub prepares the task packet but never starts paid or unattended inference.

No AI API keys, paid API credentials, or billing setup are required. Public-repository GitHub Actions standard runners are free under GitHub's current Actions billing policy. See [Security and costs](docs/security-and-costs.md) for guardrails and [Antigravity integration](docs/integrations/antigravity.md) for the actual phone workflow.

## Intended loop
1. Product owner creates a bounded task issue.
2. **Prepare agent task** validates the issue and produces a hand-off packet.
3. Product owner starts one Antigravity Remote Agent from the phone browser.
4. The agent works on its own branch and opens a pull request.
5. CI validates the change; an independent review checks it.
6. Product owner decides whether to merge.

Copilot and other tools remain optional alternatives only when the account already includes suitable free access. This is not an autonomous or self-launching agent system: agent execution stays explicit and human-controlled.

The coordinator primitives validate and gate requests but are not connected to provider dispatch or a durable GitHub ledger. See [Provider-neutral orchestration](docs/provider-neutral-orchestration.md) for the contract, Copilot Student evidence, and current limits.

## Start here
- [Quick start](docs/quickstart.md)
- [Architecture](docs/architecture.md)
- [Agent protocol](docs/agent-protocol.md)
- [Provider-neutral orchestration](docs/provider-neutral-orchestration.md)
- [Team status report](docs/team-status.md)
- [Security and cost controls](docs/security-and-costs.md)
- [Roadmap](docs/roadmap.md)

Do not commit credentials, send private FitStep material to this public repository, auto-merge agent work, or enable paid inference.
