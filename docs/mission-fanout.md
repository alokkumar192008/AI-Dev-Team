# Approved mission issue fan-out

The fan-out command publishes issue-ready packets from a mission plan into an explicitly selected target repository.

## Safety model

- Dry-run is the default. It checks existing issues and prints which task issues would be created.
- Actual creation requires the explicit `--approve` flag.
- The target repository is mandatory; the plan's source repository field is not silently trusted as the write target.
- A stable HTML marker containing mission ID, task ID, and a content fingerprint is added to each issue. Re-runs skip matching tasks; if the same task ID is reused with changed content, the command stops for manual review instead of silently accepting stale instructions.
- The command creates issues sequentially. If interrupted, rerun the same command; existing markers are reconciled and missing tasks can be created.
- If duplicate markers already exist, or the scan exceeds its safety page limit, the command stops for manual resolution.
- It never launches agents, assigns unsupported provider actors, creates branches, merges, or deploys.

## Run

Generate a plan locally using `scripts/mission_planner.py`, then:

    export GITHUB_TOKEN=...
    python3 scripts/mission_fanout.py --repository owner/target-project < mission-plan.json

This is dry-run only. To publish missing task issues, repeat with explicit approval:

    python3 scripts/mission_fanout.py --repository owner/target-project --approve < mission-plan.json

The token needs Issues: read access for dry-run checks, and Issues: write access when using `--approve`. Do not put tokens or private mission plans in this public repository, source control, workflow logs, or artifacts. Prefer a fine-grained token scoped only to the intended target repository and revoke it when no longer needed.

## Output

The command emits JSON with each task marked `dry_run`, `already_exists`, or `created`. Dry-run output includes the complete proposed issue title and body for review. Keep this output locally if the mission is private. A partial failure can be retried safely because issue markers are deterministic.

## Limits

This is manager-approved GitHub issue creation, not provider dispatch. Antigravity still requires a manual launch; other provider adapters remain capability-gated.
