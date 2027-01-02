# Quick start

This repository is designed to be operated from GitHub Mobile or a mobile browser. No local shell, laptop, API key, or paid subscription is required for the default path.

## 1. Create a task
Open Issues and create an issue using the **Agent task** template. Select **Google Antigravity** as the primary agent. Fill in the goal, scope, exclusions, acceptance criteria, validation, and risk. Keep the first task Low risk and small enough to review.

## 2. Prepare the packet
1. Open **Actions**.
2. Select **Prepare agent task**.
3. Tap **Run workflow**.
4. Enter the task issue number and leave the base branch as **main**.
5. Open the completed run and copy the **Validated agent task packet** from the run summary. A Markdown artifact is also available for 7 days.

This workflow only reads the issue and prepares a prompt. It does not launch an agent or change repository data. Invalid, closed, high-risk, malformed mission packets, or credential-containing issues are rejected. It supports both the standard Agent task form and mission-planner task packets. Run the workflow in the repository that contains the task issue.

## 3. Launch the free cloud agent
1. Open https://antigravity.google in a mobile browser and sign in with a personal Google Account.
2. Create a Remote project and attach this GitHub repository.
3. Paste the packet into the agent conversation.
4. Let the agent work only on a task-specific branch and open a pull request.

Use only the baseline Free quota. Do not add an API key, enable paid credit overages, buy credits, or upgrade. If the quota is exhausted, stop and wait for refresh.

## 4. Track and review
Open **Actions → Generate team status → Run workflow** to create a read-only snapshot of open issues and pull requests. The report appears in the workflow summary and as an artifact.

Inspect the agent's pull request, changed files, test evidence, and CI result. Have a separate reviewer check correctness, security, regressions, and scope. The product owner makes the merge decision.

## What is not automatic
The packet builder does not create the Antigravity session. Google does not expose a supported public Remote Agent session-creation path in this repository, and the Free plan does not include scheduled Cloud Automations. You must start the remote agent manually. Issue events never trigger inference.
