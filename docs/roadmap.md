# Roadmap

## Foundation — v0.1
- [x] Repository-level agent rules and specialist roles.
- [x] Common task and review protocol.
- [x] Mobile-first task template.
- [x] Deterministic CI validation workflow.
- [x] Antigravity hand-off path documented.
- [x] GitHub Actions validation passed.
- [x] Removed the unused token-based Copilot API dispatcher from the free-first setup.

## Free agent loop — v0.2
- [x] Make Google Antigravity Remote Agents Free the documented default coding path.
- [x] Add issue validation and a manual task-packet preparation workflow.
- [x] Keep the packet workflow read-only and free of API keys and agent dispatch.
- [x] Add tests for task validation, secret-pattern rejection, risk gating, and packet creation.
- [ ] Run the first real Antigravity Remote Agent pilot and record its PR, CI result, quality, and quota experience.
- [ ] Add an independent second-agent review after the primary-agent path is proven.

## Coordinator — v0.3
- [x] Add a manual, read-only status report for open issues and pull requests.
- [x] Add a dependency-aware mission planner for up to 12 provider-neutral tasks.
- [x] Reject missing/cyclic dependencies, unsafe paths, credential patterns, and overlapping writer ownership.
- [x] Generate per-agent issue bodies, task IDs, branch names, and read-only Architect/Reviewer/QA assignments.
- [x] Use GitHub task issues as the durable mission record and add a read-only mission/PR status board.
- [x] Detect active writer-path overlaps across separate missions using open task issue metadata.
- [x] Add approval-gated, idempotent mission issue fan-out with dry-run default and safe retry.
- [x] Evaluate dependency readiness in the read-only mission status board (writer merge gates; read-only review gates).
- [ ] Connect verified provider hand-off/dispatch adapters and status updates where supported.

## Additional agents — v0.4
- Add only agents that can produce isolated, reviewable work and have a genuine free entitlement.
- Standardize adapters around task packets, branch/PR output, and validation reports.
- Consider a lightweight mobile dashboard only if GitHub's issue/PR views are insufficient.

## Not in scope
- Autonomous or unattended agent launches.
- Autonomous merging.
- Paid API subscriptions, purchased AI credits, or paid cloud infrastructure.
- A persistent self-hosted orchestrator server.
- Sending private FitStep project material to this public repository.
