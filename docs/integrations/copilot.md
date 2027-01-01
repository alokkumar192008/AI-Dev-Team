# GitHub Copilot integration

## Entry points

### GitHub Mobile / web (recommended first path)

GitHub Copilot cloud agent can be started directly from GitHub Mobile or the GitHub website:

1. Open an issue in this repository, or start a new Copilot session.
2. Choose this repository and the task's base branch.
3. Give Copilot the bounded task packet and ask it to follow `AGENTS.md`.
4. Ask it to create a task-specific branch and open a pull request.
5. Review the pull request and CI result before any merge.

GitHub documents Copilot cloud agent as available on paid Copilot plans, subject to repository and organization enablement. This UI path does not require the Actions API token described below. Starting a task consumes the applicable Copilot entitlement or quota.

### Actions dispatcher (optional advanced path)

The repository also contains a manual-only API dispatcher:

`.github/workflows/dispatch-copilot-task.yml`

**Important:** GitHub's current *Start a task* REST endpoint documentation specifies Copilot Business or Copilot Enterprise for this API. This is stricter than the GitHub Mobile/web cloud-agent UI eligibility. Do not configure the dispatcher unless the account has an eligible Business or Enterprise subscription and the current endpoint documentation still confirms access.

To enable it:

1. Confirm API eligibility and the account's usage/limits.
2. Create a fine-grained personal access token or GitHub App user access token with the repository's **Agent tasks: read and write** permission.
3. Do not use a GitHub App installation access token; GitHub does not support it for this endpoint.
4. Add the user token as an Actions repository secret named `COPILOT_AGENT_TOKEN`.
5. Open Actions → Dispatch Copilot task → Run workflow.
6. Enter a bounded prompt and base branch. The workflow does not merge a pull request.

The endpoint is a public preview and can change. The workflow currently uses API version `2026-03-10`. Check the official endpoint documentation before enabling it.

Never store a token in a file, issue, chat, workflow input, or commit. Revoke it if exposed.

## Agentic Workflows (future option)

GitHub's `gh-aw` extension can run AI-powered repository workflows from Markdown definitions compiled into workflow lock files. It is not enabled by this foundation.

## Official documentation

- [Using Copilot in the cloud on GitHub Mobile](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/cloud-agent/use-cloud-agent-on-mobile)
- [Using Copilot in the cloud on GitHub](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/cloud-agent/use-cloud-agent-on-github)
- [REST API endpoints for agent tasks](https://docs.github.com/en/rest/agent-tasks/agent-tasks?apiVersion=2026-03-10)
- [Using GitHub Copilot with GitHub Agentic Workflows](https://github.github.com/gh-aw/engines/copilot/)
