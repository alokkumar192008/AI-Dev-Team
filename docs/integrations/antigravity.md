# Google Antigravity integration

## Current path

Use Antigravity Remote Agents as a second cloud execution environment:

1. Open https://antigravity.google in a mobile browser.
2. Sign in with the personal Google account that should own the session.
3. Connect this GitHub repository through Antigravity's project/source-control flow.
4. Start a Remote Agent session and provide the task packet below.
5. Ask the agent to create a task-specific branch and pull request; do not let it push to the default branch.
6. Review the result in GitHub, not only in the agent's summary.

Remote Agents run in an isolated, Google-managed cloud environment and can continue while the browser is closed or the user switches devices. Google's current documentation supports starting sessions from any modern mobile browser; personal Google Accounts, including Free accounts, are supported. GitHub repository connections for Remote Agents are currently documented for personal Google Accounts.

The Antigravity Mobile app is a separate option, but currently requires Android 14+; the web browser is the route for older Android devices. Account quotas and model access vary by plan. Do not upgrade or buy credits just to start this project.

## Standard hand-off prompt

You are working as one agent in the AI-Dev-Team system.

1. Read AGENTS.md and the linked task issue before editing.
2. Follow the issue's goal, scope, exclusions, and acceptance criteria exactly.
3. Check recent commits and open pull requests for conflicting work.
4. Work on a new task-specific branch; never commit directly to the default branch.
5. Keep the diff focused. Do not add credentials, publish anything, deploy, or enable paid services.
6. Run the validation requested by the issue. Never claim a check passed unless you ran it.
7. Open a pull request with a concise summary, exact files changed, test evidence, and known limitations.
8. Stop for a human decision before expanding scope or taking an irreversible action.

Task issue: [PASTE ISSUE LINK]

## Official documentation

- [Remote Agents](https://antigravity.google/docs/remote-agents/)
- [Getting started](https://antigravity.google/docs/getting-started/)
- [Antigravity Mobile](https://antigravity.google/docs/mobile/overview/)
