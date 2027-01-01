# GitHub Copilot integration

## Current status: optional only

This project does not depend on Copilot. The free-first coding path is Google Antigravity Remote Agents on a personal Google Account Free plan.

GitHub's current Copilot plan documentation lists Copilot Free as providing limited agent access and an allowance of GitHub AI Credits. The newer Copilot cloud experience is also subject to plan, rollout, repository, and account policies. Do not assume that a Copilot Free account can run the required cloud coding workflow. Do not upgrade to test this project.

If Copilot already exposes an eligible free coding-agent experience on the owner's account, it may be used manually with the same issue packet and branch/PR rules. Stop when its included allowance is exhausted.

## Actions API dispatcher: intentionally disabled

The repository includes a manual-only API dispatcher at:

.github/workflows/dispatch-copilot-task.yml

GitHub's current **Start a task** REST endpoint documentation specifies Copilot Business or Copilot Enterprise for this API. This is not the free path. It also requires a fine-grained personal access token or GitHub App user access token with Agent tasks: read and write permission.

Do not configure this dispatcher for the free-first setup. Do not create a token, add a secret, or run the workflow. It remains inert.

## Official documentation

- [GitHub Copilot plans](https://docs.github.com/en/copilot/get-started/plans)
- [Copilot on GitHub.com and GitHub Mobile](https://docs.github.com/en/copilot/concepts/copilot-surfaces/copilot-on-github)
- [REST API endpoints for agent tasks](https://docs.github.com/en/rest/agent-tasks/agent-tasks?apiVersion=2026-03-10)
