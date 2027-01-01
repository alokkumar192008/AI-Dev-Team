# Team status report

The **Generate team status** GitHub Actions workflow creates a current, read-only snapshot of open issues and pull requests.

## Run it from a phone

**The workflow must first be present on the repository's default branch.** It is currently part of the open draft PR, so it will become manually runnable after PR #1 is merged into `main`.

After that:

1. Open the repository in GitHub Mobile or a browser.
2. Open **Actions**.
3. Select **Generate team status**.
4. Tap **Run workflow** and confirm.
5. Open the completed run. The report appears in the run summary; a Markdown file is also available as an artifact for 14 days.

The workflow is manual-only. It does not run an agent, add labels, assign issues, create branches, or modify repository data.

## How the report reads task ownership

The report reads the **Primary agent** answer from the Agent task issue form. An optional label starting with `agent:` takes precedence, for example:

- `agent:copilot`
- `agent:antigravity`
- `agent:coordinator`
- `agent:other`

Optional `status:` labels can record the queue state, for example `status:ready`, `status:in-progress`, `status:blocked`, or `status:review`. A status label takes precedence over automatic fallback. Without one, the report displays **assigned (status not labelled)** or **ready / unassigned**.

The report flags issues with no selected agent and shows open pull requests separately, including draft status and source branch. It deliberately does not reproduce issue bodies or private credentials.

## Limits

- It reports GitHub metadata, not live agent process state.
- An open issue does not prove that any agent is working on it.
- Closed issues and pull requests are not included.
- A green report workflow means the snapshot was generated successfully; it does not mean the underlying tasks passed review.
- The workflow token has read-only `contents`, `issues`, and `pull-requests` permissions.

See [GitHub's manual workflow instructions](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow).
