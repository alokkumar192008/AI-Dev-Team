# Multi-agent mission planning

The mission planner converts one project goal into a bounded set of independent agent assignments. It is provider-neutral: provider and agent_name describe the intended worker, but the planner does not call any provider.

## What it validates

- One mission contains 1–12 tasks with unique task IDs.
- Each task names one provider, agent, role, risk, write scope, acceptance criteria, exclusions, and instructions.
- Dependencies must exist and form an acyclic graph. Output includes a stable topological task order.
- Writing tasks cannot own the same path or overlapping parent/child paths. Architect, Reviewer, and QA are read-only and may inspect implementation paths without owning them.
- Unsafe paths and common credential patterns are rejected. Errors do not echo detected credentials.
- Writing tasks receive unique branch names. Architect, Reviewer, and QA receive no branch.
- Output includes a Markdown issue body for each task, ready for a GitHub issue or manual agent hand-off.

## Run locally

Keep the mission input in a local file that is not committed:

    python3 scripts/mission_planner.py < mission.json > mission-plan.json

Output is deterministic for the same input. It contains task_order, one object per task, a prompt-free SHA-256 fingerprint, a branch name where relevant, and a ready-to-copy issue_body.

The planner is a pure planning step. It does not create GitHub issues, assign agents, launch sessions, poll providers, create branches, open PRs, merge, or deploy. ChatGPT Manager or another authorized coordinator must review the plan and create each task issue through an approved GitHub path. A packet is not evidence that an agent started.

## Input format example

    {
      "mission_id": "ui-refresh",
      "repository": "owner/project",
      "goal": "Deliver the agreed UI refresh without changing the data model.",
      "no_spend": true,
      "tasks": [
        {
          "task_id": "design-audit",
          "title": "Audit current UI and propose a component plan",
          "provider": "chatgpt",
          "agent_name": "Architect",
          "role": "architect",
          "depends_on": [],
          "allowed_paths": ["docs/ui-plan.md"],
          "acceptance_criteria": ["Map existing screens to proposed components."],
          "out_of_scope": ["Do not modify application source code."],
          "instructions": "Inspect the current UI and write an implementation plan.",
          "risk": "low"
        },
        {
          "task_id": "component-build",
          "title": "Implement the approved UI components",
          "provider": "antigravity",
          "agent_name": "UI Implementer",
          "role": "implementer",
          "depends_on": ["design-audit"],
          "allowed_paths": ["src/components"],
          "acceptance_criteria": ["Implement and test the agreed components."],
          "out_of_scope": ["Do not change the database schema or business logic."],
          "instructions": "Implement only the approved component plan.",
          "risk": "low"
        },
        {
          "task_id": "independent-review",
          "title": "Review the UI implementation",
          "provider": "chatgpt",
          "agent_name": "Independent Reviewer",
          "role": "reviewer",
          "depends_on": ["component-build"],
          "allowed_paths": ["src/components"],
          "acceptance_criteria": ["Report concrete correctness and regression risks."],
          "out_of_scope": ["Do not edit files or approve your own work."],
          "instructions": "Review the implementation PR read-only.",
          "risk": "low"
        }
      ]
    }

The example uses placeholder paths and is not an instruction to modify a particular project. Replace the repository, agents, path ownership, and criteria before use.

## Dependency and ownership rules

- Independent tasks can be handed off in parallel only when their write scopes do not overlap.
- A writer with dependencies waits for upstream dependency PRs to be approved and merged into main.
- The mission board reports whether each task's dependency gate is open. Writers wait for dependency writer PRs to merge; read-only specialists can review an upstream non-draft PR; read-only upstream tasks must be closed before dependent writers proceed.
- Read-only Architect, Reviewer, and QA tasks may inspect the relevant dependency work without owning files or creating branches.
- Shared-file work belongs to one writer, not multiple agents.
Across different missions, the status board detects path overlaps from open writer issues. This is a coordination warning, not an atomic lock or permission barrier: the manager must resolve a reported conflict before starting another writer.
- The Product Owner chooses scope and makes every merge decision.

## Public-repository privacy

Do not put private source code, secrets, private project requirements, user data, or confidential task descriptions into issues, PRs, Actions logs, or artifacts in this public repository. The planner prints issue bodies to standard output; keep generated plan files local or in the intended project's appropriately permissioned workspace.

## Provider limits

A provider name in a plan is routing intent, not a verified connection. Antigravity requires a human to launch the Remote Agent manually. Copilot issue assignment remains separately capability-gated. The planner never infers entitlement, quota, repository permission, or dispatch support from a provider label.

## Tests

    python3 -m unittest discover -s tests -p 'test_mission_planner.py' -v
    python3 -m py_compile scripts/mission_planner.py
