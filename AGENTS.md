# Repository-wide agent instructions

## Purpose
Build a modular, GitHub-first system for coordinating coding agents. It must be usable from a mobile browser and must not depend on a personal phone, local Termux process, or always-on self-hosted server.

## Product and operating rules
- Treat the repository owner as product owner. Agents may propose decisions; they do not approve their own work.
- Keep tasks bounded, independently reviewable, and assigned to one primary agent at a time.
- Use a separate branch and pull request for each meaningful task. Avoid parallel edits to the same files.
- Never merge, publish, deploy, change account settings, create paid resources, or enable paid inference without explicit human approval.
- Do not start external agent sessions automatically on issue, label, comment, or push events. Agent execution must be explicit and visible.
- Prefer free, hosted, low-maintenance paths. The default execution route is Google Antigravity Remote Agents using only the personal-account Free baseline quota.
- Do not add Gemini API keys, paid AI-credit overages, Copilot API tokens, purchased credits, paid subscriptions, or paid cloud infrastructure.
- If a task exhausts a free quota, stop. Do not upgrade or purchase credits; wait for refresh or hand the task to another already-free tool.
- Never ask the owner to paste secrets into chat or commit them. Use repository or environment secrets only when specifically required and approved.
- Keep optional integrations disabled until their authentication and cost requirements are understood.

## Engineering rules
- Read relevant docs and code before editing.
- State assumptions when requirements are incomplete; do not invent product behavior.
- Preserve existing behavior unless the task explicitly changes it.
- Keep dependencies minimal. Prefer platform capabilities and deterministic scripts over a permanent server.
- Add or update tests for behavior changes. Do not claim tests passed unless they were run.
- Keep documentation aligned with implementation and label incomplete features honestly.
- Do not send secrets, private content, or unrelated repository files to external agents.

## Completion report
Every hand-off or pull request must state: what changed, files changed, checks actually run and results, known limitations, and any human decision needed.

A pull request is a proposal, not permission to merge.
