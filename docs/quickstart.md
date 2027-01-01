# Quick start

This repository is designed to be operated from GitHub Mobile or a mobile browser.

## 1. Create a task
Open Issues and create an issue using the **Agent task** template. Select one primary agent. Include the desired result, scope, exclusions, acceptance criteria, and validation checks.

## 2. Choose an execution path

### GitHub Copilot
Start a Copilot agent session from the repository's Agents experience. Select this repository and give it the bounded task. Ask it to follow AGENTS.md, use the relevant agent profile, create a new branch, and open a pull request.

The optional Actions dispatcher requires a qualifying Copilot account and a user-to-server token. It is manual-only; see [Copilot integration](integrations/copilot.md).

### Google Antigravity
Open https://antigravity.google in a browser, sign in, connect this GitHub repository, and start a Remote Agent session with the task prompt. Remote Agents execute in Google's managed cloud environment and can continue after the browser is closed. See [Antigravity integration](integrations/antigravity.md).

## 3. Track the team
Open **Actions → Generate team status → Run workflow** to create a read-only snapshot of open task issues and pull requests. Read it in the workflow summary or download the Markdown artifact. This does not start agents or change GitHub data. See [Team status report](team-status.md).

## 4. Review before merge
Inspect the pull request summary, changed files, test evidence, and CI result. Have a separate reviewer check correctness, security, regressions, and scope. The product owner makes the merge decision.

No local shell is required for normal task intake, agent launch, status reporting, or pull-request review.
