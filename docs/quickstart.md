# Quick start

This repository is designed to be operated from GitHub Mobile or a mobile browser.

## 1. Create a task
Open Issues and create an issue using the **Agent task** template. Select one primary agent. Include the desired result, scope, exclusions, acceptance criteria, and validation checks.

## 2. Choose an execution path

### GitHub Copilot
Start a cloud-agent session from GitHub Mobile or the repository's Agents experience. Select this repository and the task's base branch. Ask Copilot to follow AGENTS.md, use the relevant agent profile, create a new branch, and open a pull request.

Copilot cloud agent requires a paid Copilot plan and may be subject to repository or organization enablement. The optional Actions REST API dispatcher is restricted to Copilot Business or Enterprise and requires a user token; it is not needed for the GitHub Mobile/web path. See [Copilot integration](integrations/copilot.md).

### Google Antigravity
Open https://antigravity.google in a modern mobile browser, sign in with a personal Google Account, connect this GitHub repository, and start a Remote Agent session with the task packet. Remote Agents run in Google's managed cloud. The browser path does not require a local machine or native app installation. See [Antigravity integration](integrations/antigravity.md).

## 3. Track the team
**After PR #1 has been merged into the default branch**, open **Actions → Generate team status → Run workflow** to create a read-only snapshot of open task issues and pull requests. Read it in the workflow summary or download the Markdown artifact. It does not start agents or change GitHub data. See [Team status report](team-status.md).

## 4. Review before merge
Inspect the pull request summary, changed files, test evidence, and CI result. Have a separate reviewer check correctness, security, regressions, and scope. The product owner makes the merge decision.

No local shell is required for normal task intake, agent launch, status reporting, or pull-request review.
