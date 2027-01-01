# AI-Dev-Team

A GitHub-first control centre for coordinating cloud coding agents from a phone.

The aim: one task queue, clear ownership, isolated agent work, independent checks, and a human decision before anything is merged. GitHub is the shared memory and hand-off point; no laptop, Termux server, or always-on machine is required.

## Foundation included
- Repository rules and a common task / hand-off protocol.
- Separate architecture, implementation, review, and QA agent roles.
- A mobile-friendly task issue template.
- Deterministic repository validation and unit tests on pushes and pull requests.
- A manually triggered, read-only team status report for open issues and PRs.
- An optional, manually triggered GitHub Copilot cloud-agent dispatcher.

No API keys, paid API credentials, or external agent sessions are configured. Copilot dispatch stays inactive until a maintainer adds the required secret and manually runs the workflow.

## Intended loop
1. Product owner describes an outcome.
2. Coordinator turns it into a bounded GitHub issue with acceptance criteria.
3. One agent owns the task and works on its own branch.
4. A second agent reviews the diff; tests and CI provide deterministic checks.
5. Product owner decides whether to merge.

GitHub Copilot is the first automatable coding path. Google Antigravity is a cloud-agent path that can be started from a mobile browser. Other agents can use the same task contract later.

## Start here
- [Quick start](docs/quickstart.md)
- [Architecture](docs/architecture.md)
- [Agent protocol](docs/agent-protocol.md)
- [Team status report](docs/team-status.md)
- [Security and cost controls](docs/security-and-costs.md)
- [Roadmap](docs/roadmap.md)

This is an early foundation, not a finished autonomous multi-agent product. Do not commit credentials, automatically dispatch agents on issue events, or merge agent work without human review.
