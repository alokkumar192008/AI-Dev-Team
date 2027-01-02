# Mission status board

The **Generate team status** workflow now produces two read-only reports: the existing task/PR snapshot and a mission-grouped board.

## What it tracks

- Mission ID and task ID from the issue-ready packets emitted by `scripts/mission_planner.py`.
- Agent name, provider, role, dependencies, and the exact task branch.
- The GitHub task issue state and optional `status:` labels.
- Matching pull requests by exact source-branch name, including draft, open, closed, and merged states.
- A dependency gate for every task: downstream writers wait for merged upstream writer PRs; read-only tasks can begin when an upstream writer PR is ready for review.
- Whether a PR has merged while its task issue remains open.
- Active writer path ownership across every open mission, with exact, case-insensitive, and parent/child overlaps flagged.

GitHub task issues are the durable ledger. There is no separate database, local state file, paid service, or credential requirement beyond the workflow-provided read-only GitHub token.

## Run it from a phone

1. Open the repository in GitHub Mobile or a browser.
2. Open **Actions** and choose **Generate team status**.
3. Tap **Run workflow**.
4. Open the completed run. Both reports appear in the run summary, with a combined Markdown artifact.

## Safety and limitations

- Read-only: the report does not create or edit issues, labels, branches, PRs, or repository settings.
- It never reproduces issue bodies; it extracts only the narrow mission metadata contract.
- A matching PR is established by the exact branch name emitted by the planner, not by fuzzy title matching.
- An issue with no matching PR is not assumed to be running or complete.
- Open writer issues retain their declared paths as active ownership until closed; Architect, Reviewer, and QA are read-only and do not hold write ownership.
- This is conflict detection, not an atomic lock or a repository permission barrier. The manager must resolve any reported overlap before starting another writer.
- A merged PR with an open issue is explicitly shown as a mismatch; the report does not close the issue.
- A green workflow means the report ran, not that the tasks passed review.
- This report does not dispatch agents, confirm provider sessions, merge, or deploy.
