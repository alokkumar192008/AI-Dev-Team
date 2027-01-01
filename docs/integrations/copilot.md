# GitHub Copilot integration

## Entry points
1. **GitHub UI:** start a Copilot cloud-agent session from the repository's Agents experience.
2. **Actions dispatcher:** run the manually triggered workflow after deliberately configuring the required secret.
3. **Agentic Workflows:** GitHub's gh-aw extension can run AI-powered repository workflows from Markdown definitions compiled into workflow lock files. It is a future option for controlled triage and review, not enabled by this foundation commit.

## Manual dispatcher setup
The workflow is stored at:

`.github/workflows/dispatch-copilot-task.yml`

To enable it:
1. Confirm that the GitHub account and repository are eligible for the Copilot Agent Tasks API and that usage is covered by the account plan.
2. Create a user-to-server token with minimum repository access and the Agent tasks read/write permission required by GitHub.
3. Add it as the Actions repository secret named `COPILOT_AGENT_TOKEN`.
4. Open Actions → Dispatch Copilot task → Run workflow.
5. Enter a scoped prompt and base branch. The workflow is manual-only and does not merge a pull request.

Never store the token in a file, issue, chat, workflow input, or commit. Revoke it if exposed.

## Availability and cost
GitHub documents the Agent Tasks API as public preview and subject to change. The API requires a user-to-server token; GitHub App installation tokens are not supported. Public GitHub documentation pages have described plan eligibility differently, so verify the current endpoint documentation before setup. Starting an agent task may consume a paid Copilot entitlement or account quota. This workflow does not run automatically.

## Official documentation
- [Using Copilot cloud agent via the API](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/cloud-agent/use-cloud-agent-via-the-api)
- [REST API endpoints for agent tasks](https://docs.github.com/en/rest/agent-tasks/agent-tasks)
- [Using GitHub Copilot with GitHub Agentic Workflows](https://github.github.com/gh-aw/engines/copilot/)
