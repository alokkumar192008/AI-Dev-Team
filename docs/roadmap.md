# Roadmap

## Foundation — v0.1 (this branch)
- [x] Repository-level agent rules and roles.
- [x] Common task and review protocol.
- [x] Mobile-first task template.
- [x] Deterministic CI validation workflow added.
- [x] Manual-only Copilot task dispatcher added.
- [x] Antigravity hand-off path documented.
- [x] GitHub Actions validation passed on the foundation PR.

## v0.2 — Prove the real agent loop
- Test one low-risk Copilot task, only if the account already has an eligible entitlement.
- Test one Antigravity Remote Agent task from the phone browser.
- Compare quality, latency, context retention, usability, and cost/quotas.
- Record evidence and failure modes before automating more.

## v0.3 — Coordinator and queue improvements
- [x] Add a manual, read-only status report for open issues and pull requests.
- [ ] Add structured task-state validation and duplicate/conflict detection.
- [ ] Evaluate GitHub Agentic Workflows for low-risk triage or reporting.
- [ ] Keep all agent starts explicit until usage and cost are understood.

## v0.4 — Additional agents
- Add only agents that can produce isolated, reviewable work.
- Standardize adapters around task packets, branch/PR output, and validation reports.
- Consider a lightweight mobile dashboard only if GitHub's issue/PR views are insufficient.

## Not in scope yet
- Autonomous merging.
- Unattended background agents with unrestricted write access.
- A persistent self-hosted orchestrator server.
- Paid API subscriptions or cloud infrastructure.
