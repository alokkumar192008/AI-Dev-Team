# GitHub Copilot integration

## Current status: capability-gated, not connected

Copilot is not part of the demonstrated execution path. The coordinator's `CopilotUnconfiguredAdapter` reports availability as unknown and dispatch as unverified, so it cannot start or claim a cloud-agent task.

GitHub's current plan documentation lists **Agents** as included with Copilot Student (excluding third-party agents). Copilot-on-GitHub documentation says Copilot in the cloud is available on all plans, subject to account, repository, and organization policies. This is evidence of plan-level availability, not proof that a particular account has active Student status, remaining included allowance, or that this repository has enabled cloud agent.

## Supported dispatch mechanisms

These official references were reviewed on 2027-01-02.

GitHub documents two distinct options:

1. **Issue assignment:** REST/GraphQL issue APIs can assign an issue to `copilot-swe-agent` and accept assignment options such as target repository, base branch, custom instructions, agent, and model. The docs require verifying the repository's `suggestedActors` includes `copilot-swe-agent`. The REST examples use user authentication. Fine-grained PAT examples list metadata read plus actions, contents, issues, and pull requests read/write; classic PAT requires `repo`.
2. **Agent Tasks API:** `POST /agents/repos/{owner}/{repo}/tasks` starts a task from a prompt and is explicitly public preview. GitHub's endpoint reference restricts starting tasks to **Copilot Business or Copilot Enterprise** and requires repository `Agent tasks: read and write` permission. It accepts fine-grained PATs or GitHub App user access tokens; GitHub App installation tokens are unsupported. This endpoint is not available to Copilot Student.

Issue assignment is not the Agent Tasks API and should not be described as proof that the separate endpoint is available to the account. The API documentation does not provide account-level verification for this repository or guarantee a specific free quota.

## Why automatic dispatch is disabled here

The Student plan's inclusion of agents does not override the Agent Tasks API's Business/Enterprise restriction. Issue assignment is a separate possible path, but the repository has not queried the owner's account entitlement or the repository's `suggestedActors`, and no safe bounded live assignment has been attempted. This agent environment has no approved user-to-server authentication path for that API. No token may be requested in chat, stored in source, or printed to logs. Therefore there is no verified unattended path in this implementation; the issue-assignment possibility remains unverified, not a claim that Copilot Student is wholly ineligible.

GitHub did record [a dynamic Copilot cloud-agent run for PR #9](https://github.com/alokkumar192008/AI-Dev-Team/actions/runs/53258383747) while this task was underway. That demonstrates an agent run initiated by GitHub's platform for this task, but the run metadata does not reveal the API entry point or plan/billing attribution. It was not dispatched by `agent_coordinator.py` and is not a Student-specific entitlement test.

Until a product owner approves a secure token and permission design, do not add credentials or request broader workflow permissions. Do not upgrade, activate paid overages, or use third-party agents. If GitHub already exposes an eligible Copilot agent in the user's UI, it may be launched manually within the included allowance using the existing task packet and branch/PR rules.

## Official documentation

- [GitHub Copilot plans](https://docs.github.com/en/copilot/get-started/plans)
- [Copilot on GitHub.com and GitHub Mobile](https://docs.github.com/en/copilot/concepts/copilot-surfaces/copilot-on-github)
- [Using Copilot cloud agent via the API](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/cloud-agent/use-cloud-agent-via-the-api)
- [REST API endpoints for agent tasks](https://docs.github.com/en/rest/agent-tasks/agent-tasks)
