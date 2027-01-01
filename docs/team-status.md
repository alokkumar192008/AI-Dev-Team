# Team status report

The **Generate team status** GitHub Actions workflow creates a current, read-only snapshot of open task issues and pull requests.

## Run it from a phone

1. Open the repository in GitHub Mobile or a browser.
2. Open **Actions**.
3. Select **Generate team status**.
4. Tap **Run workflow** and confirm.
5. Open the completed run. The report appears in the run summary; a Markdown file is also available as an artifact for 14 days.

The workflow is manual-only. It does not run an agent, add labels, assign issues, create branches, or modify GitHub data.

## Prepare a task for an agent

Use **Actions → Prepare agent task → Run workflow** and enter the open task issue number. The workflow validates required form fields, rejects high-risk tasks pending product-owner approval, rejects common credential patterns, and creates a copyable packet in the run summary plus a Markdown artifact for 7 days.

The packet workflow uses only the workflow-provided GitHub token with read-only repository permissions. It does not launch an agent or write to GitHub. The owner manually starts the Antigravity Remote Agent from a mobile browser.

## How the report reads task ownership

The report reads the **Primary agent** answer from the Agent task issue form. An optional label starting with agent: takes precedence, for example:

- agent:copilot
- agent:antigravity
- agent:coordinator
- agent:other

Optional status: labels can record the queue state, for example status:ready, status:in-progress, status:blocked, or status:review. A status label takes precedence over automatic fallback. Without one, the report displays **assigned (status not labelled)** or **ready / unassigned**.

The report flags issues with no selected agent and shows open pull requests separately, including draft status and source branch. It deliberately does not reproduce issue bodies or private credentials.

## Limits

- The report is metadata, not proof that an agent is currently running.
- Preparing a packet does not mean an agent has started.
- An open issue does not prove that any agent is working on it.
- Closed issues and pull requests are not included.
- A green report workflow means the snapshot was generated successfully; it does not mean the underlying tasks passed review.
- The status workflow token has read-only contents, issues, and pull-requests permissions.

See [GitHub's manual workflow instructions](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow).
