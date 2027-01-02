# Provider-neutral orchestration (fail-closed first version)

## Status

The repository now has a dependency-free Python contract and deterministic coordinator core. It validates a single JSON intake, discovers provider capabilities, selects only verified automatic providers, normalizes lifecycle states/errors, prevents duplicate requests and concurrent writers within one coordinator process, limits explicit retries, and emits a prompt-free audit snapshot.

This is **not unattended orchestration**. There is no connected provider credential, GitHub issue writer, durable ledger, running Copilot adapter, or Antigravity launch API in this repository. The current built-in adapters therefore return `manual_required`; the coordinator does not claim that a task is running. The existing **Prepare agent task** workflow remains the validated Antigravity packet route.

## Normalized intake

`scripts/agent_coordinator.py` accepts exactly these JSON fields:

```json
{
  "request_id": "issue-123",
  "repository": "alokkumar192008/AI-Dev-Team",
  "idea": "Add a focused regression test for task validation.",
  "allowed_paths": ["tests/test_task_packet.py"],
  "acceptance_criteria": ["The malformed task is rejected."],
  "out_of_scope": ["Do not change provider credentials or billing."],
  "risk": "low",
  "no_spend": true
}
```

The repository must be in `ALLOWED_REPOSITORIES` (currently only this repository). Intake rejects high risk, missing scope/criteria, unsafe paths, extra fields, and common credential patterns. A rejected prompt is not included in errors or audit records.

For a local dry run, pipe this JSON into `python3 scripts/agent_coordinator.py`. The output is a `TaskRecord.audit_record()` snapshot. It contains a task fingerprint, state history, provider evidence, and writer-lock status, but omits the prompt. It is **not** automatically written to GitHub or retained after the process exits; an operator may add the JSON snapshot to the task issue as a comment. Cross-process idempotency and locking are not claimed.

## Adapter contract and gating

Provider adapters implement:

- `capabilities(task)`: provider identity, availability (`available`, `unavailable`, `quota_exhausted`, or `unknown`), verified status, automatic-dispatch support, manual-only status, idempotency support, and evidence.
- `dispatch(task, idempotency_key)`: returns a provider task ID and evidence.
- `status(provider_task_id)`: returns a normalized lifecycle state.
- `cancel(provider_task_id)`: reports whether cancellation succeeded.
- `result(provider_task_id)`: returns hand-off fields, including an optional PR URL.

Automatic dispatch requires all of `availability=available`, `verified=true`, and `dispatch_supported=true`, and forbids `manual_only=true`. If no provider passes, the coordinator emits `manual_required`. It does not auto-fallback after a provider dispatch attempt. Quota errors are terminal until a new explicit operator action. Retries are explicit, bounded, require a provider-confirmed no-start outcome and idempotent dispatch, and reuse the same request ID. Requests waiting on the writer slot remain queued and can be submitted again with the same request ID after that slot opens. An uncertain dispatch or invalid receipt holds the in-process writer lock until an operator calls `reconcile` with evidence that the provider did or did not start the task; the coordinator cannot verify that evidence itself.

States are `queued`, `dispatched`, `working`, `review`, `remediation`, `completed`, `blocked`, `manual_required`, and `cancelled`. Completion cannot be reported before `review`; invalid transitions, PR links outside the allowlisted repository, and results before review are rejected. The coordinator serializes active writers in its process. The Architect → Implementer → Reviewer/QA → remediation → PR hand-off remains the sequential role protocol in [Multi-agent workflow](multi-agent-workflow.md); automatic role-session creation and a cross-run lock are not implemented.

## Provider evidence and limits

The links below were reviewed on 2027-01-02.

- **Antigravity:** represented as available for manual use only. Its adapter cannot dispatch, poll, or report a running session. Use [the existing phone workflow](integrations/antigravity.md), which first prepares a validated packet and then requires a human to launch the Remote Agent.
- **Copilot Student:** GitHub's current plans documentation lists Copilot Student as including agents (excluding third-party agents), and the Copilot-on-GitHub documentation says Copilot in the cloud is available on all plans subject to repository and organization policies. This establishes plan-level feature availability, **not** this account's current entitlement, quota, repository enablement, or a tested dispatch.
- **Agent Tasks API restriction:** GitHub's endpoint reference says `POST /agents/repos/{owner}/{repo}/tasks` is public preview and is available **only to Copilot Business or Copilot Enterprise**. It requires repository `Agent tasks: read and write` permission and accepts fine-grained PATs or GitHub App user access tokens; GitHub App installation tokens are unsupported. This endpoint is not an option for a Copilot Student account.
- **Issue assignment is distinct:** GitHub separately documents REST/GraphQL issue assignment to `copilot-swe-agent`. The setup requires the agent to be enabled for the user/repository (the `suggestedActors` query should expose `copilot-swe-agent`). Fine-grained PAT examples require metadata read and actions, contents, issues, and pull-requests read/write permissions; classic PAT requires `repo`. The issue-assignment API does not document a Student-specific restriction on that page, but this project has not verified the account/repository path or an authorized credential for it. It will not ask for, store, or log a PAT/OAuth token.
- **Observed platform run:** GitHub recorded [run 53258383747](https://github.com/alokkumar192008/AI-Dev-Team/actions/runs/53258383747) as a `dynamic` **Running Copilot cloud agent** job, actor `Copilot`, associated with PR #9, and still in progress when checked on 2027-01-02. This is evidence that GitHub started a Copilot cloud-agent run for this task. It does not show which API/entry point initiated it, prove Student-plan or billing attribution, or demonstrate dispatch through this coordinator; this implementation did not start a separate live test.
- **Unverified boundary:** no authorized account/repository capability query or safe live issue assignment was performed. This environment has no approved user-to-server credential or connected issue-assignment action. The Copilot adapter is disabled and reports unknown/unverified rather than inferring access from the plan table.

## Operator flow and remaining human steps

1. Submit an idea through the existing Agent task issue template, with a bounded scope, low/medium risk, acceptance criteria, and file ownership.
2. Run **Actions → Prepare agent task** to validate the issue and produce a copyable packet.
3. For Antigravity, launch the session manually in the mobile browser and paste the packet. Do not report the coordinator's `manual_required` record as a dispatch.
4. Use the role sequence in the runbook; post the audit snapshot, review evidence, QA evidence, and PR link to the GitHub issue/PR so GitHub remains the human-visible record.
5. The product owner reviews and decides whether to merge. No deployment, publication, or auto-merge is performed.

There is no account setup, credential, or repository permission change requested by this implementation. A future automated Copilot adapter requires explicit product-owner approval of the authentication method and permission scope, verification of the account/repository feature gate, a supported token flow, persistent GitHub audit/locking, and a safe test within included allowance. Do not enable paid features or overages to satisfy these conditions.

## Official references

- [Copilot plans](https://docs.github.com/en/copilot/get-started/plans)
- [Copilot on GitHub.com and GitHub Mobile](https://docs.github.com/en/copilot/concepts/copilot-surfaces/copilot-on-github)
- [Using Copilot cloud agent via the API](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/cloud-agent/use-cloud-agent-via-the-api)
- [REST API endpoints for agent tasks](https://docs.github.com/en/rest/agent-tasks/agent-tasks)
