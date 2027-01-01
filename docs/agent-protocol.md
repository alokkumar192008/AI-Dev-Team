# Agent protocol

This is the common contract for every coding agent, regardless of vendor.

## Task packet
Every task should include:
- **Goal:** observable outcome, not an implementation guess.
- **Context:** relevant files, issue links, and accepted decisions.
- **Scope:** files or modules allowed to change.
- **Out of scope:** explicit exclusions.
- **Acceptance criteria:** observable conditions that determine completion.
- **Validation:** exact tests, checks, or manual verification expected.
- **Owner:** one primary agent; reviewers are separate.
- **Risk:** data, security, compatibility, or external-service impact.

Use the Agent task issue template instead of inventing a new format.

## Branch and change rules
1. Start from the stated base branch.
2. Create a task-specific branch.
3. Do not edit the default branch directly.
4. Keep the pull request limited to the task.
5. Do not rewrite or force-push shared branches.
6. Do not edit files owned by another active task unless the coordinator resolves the conflict.
7. Do not merge your own pull request.

## Required hand-off report
Report the implementation summary, exact files changed, commands run with outcomes, tests not run and why, risks and assumptions, pull request link, and follow-up tasks.

## Reviewer checklist
Independently inspect acceptance criteria, correctness, edge cases, security, privacy, permissions, regressions, scope, test quality, dependencies, compatibility, and documentation. Verify test claims using CI output or reproducible commands. Do not approve based only on the implementer's summary.

## Agent disagreement
Preserve both arguments and evidence in the issue or PR. The coordinator resolves disagreements against the product goal and accepted decisions. Do not silently overwrite another agent's work.
