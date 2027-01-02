"""Tests for the read-only mission status board."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from mission_status import dependency_gate, find_active_write_conflicts, parse_mission_task, render_report


def issue(
    number=10,
    mission="demo-mission",
    task="build-ui",
    branch=None,
    state="open",
    labels=None,
    role="implementer",
    paths=None,
    depends_on=None,
):
    paths = paths if paths is not None else ["src/ui.py"]
    depends_on = depends_on if depends_on is not None else []
    dependency_text = ", ".join(depends_on) or "None"
    if branch is None:
        branch = "none (read-only role)" if role in {"architect", "reviewer", "qa"} else f"agent/{mission}/{task}-{role}"
    scope_heading = "## Scope (read-only)" if role in {"architect", "reviewer", "qa"} else "## Owned files (write scope)"
    body = "\n".join([
        "# Build UI", "", "## Mission", f"- Mission ID: {mission}", "",
        "## Assignment", f"- Task ID: {mission}-{task}", "- Agent: UI Worker",
        "- Provider: antigravity", f"- Role: {role}",
        f"- Depends on: {dependency_text}", f"- Branch: {branch}",
        "", scope_heading, *[f"- {path}" for path in paths],
        "", "## Instructions", "Do not disclose this private instruction text.",
    ])
    return {
        "number": number,
        "title": "Build UI",
        "body": body,
        "state": state,
        "html_url": f"https://github.com/example/repo/issues/{number}",
        "labels": labels or [],
        "assignees": [],
        "updated_at": "2027-01-02T00:00:00Z",
    }


class MissionStatusTests(unittest.TestCase):
    def test_extracts_only_valid_mission_metadata(self):
        parsed = parse_mission_task(issue())
        self.assertEqual(parsed["mission_id"], "demo-mission")
        self.assertEqual(parsed["task_id"], "build-ui")
        self.assertEqual(parsed["branch"], "agent/demo-mission/build-ui-implementer")

    def test_ignores_non_mission_and_malformed_packets(self):
        ordinary = {"number": 1, "body": "An ordinary issue body"}
        malformed = issue()
        malformed["body"] = malformed["body"].replace(
            "- Provider: antigravity", "- Provider: invalid/provider"
        )
        self.assertIsNone(parse_mission_task(ordinary))
        self.assertIsNone(parse_mission_task(malformed))

    def test_rejects_unsafe_or_mismatched_branch_and_dependency_metadata(self):
        unsafe = issue(branch="https://evil.example")
        mismatched = issue(branch="agent/other/build-ui-implementer")
        dependencies = issue()
        dependencies["body"] = dependencies["body"].replace(
            "- Depends on: None", "- Depends on: ../outside"
        )
        self.assertIsNone(parse_mission_task(unsafe))
        self.assertIsNone(parse_mission_task(mismatched))
        self.assertIsNone(parse_mission_task(dependencies))

    def test_groups_tasks_and_links_pull_by_exact_branch(self):
        pull = {
            "number": 22,
            "title": "Implement UI",
            "state": "open",
            "draft": True,
            "merged": False,
            "html_url": "https://github.com/example/repo/pull/22",
            "head": {"ref": "agent/demo-mission/build-ui-implementer"},
            "updated_at": "2027-01-02T01:00:00Z",
        }
        report = render_report("example/repo", [issue()], [pull])
        self.assertIn("Mission `demo-mission`", report)
        self.assertIn(r"PR \#22 draft", report)
        self.assertIn("[#22](https://github.com/example/repo/pull/22)", report)
        self.assertNotIn("Do not disclose this private instruction text", report)

    def test_blocked_issue_label_remains_visible_when_pr_is_open(self):
        pull = {
            "number": 24,
            "state": "open",
            "draft": False,
            "merged": False,
            "html_url": "https://github.com/example/repo/pull/24",
            "head": {"ref": "agent/demo-mission/build-ui-implementer"},
        }
        report = render_report(
            "example/repo",
            [issue(labels=[{"name": "status:blocked"}])],
            [pull],
        )
        self.assertIn(r"status label: blocked", report)

    def test_explicit_status_label_takes_precedence_before_pr_creation(self):
        report = render_report(
            "example/repo",
            [issue(labels=[{"name": "status:in-progress"}])],
            [],
        )
        self.assertIn(r"in\\-progress", report)
        self.assertNotIn("planned / no PR", report)

    def test_merged_pr_and_open_issue_mismatch_is_explicit(self):
        pull = {
            "number": 23,
            "state": "closed",
            "draft": False,
            "merged_at": "2027-01-02T01:00:00Z",
            "html_url": "https://github.com/example/repo/pull/23",
            "head": {"ref": "agent/demo-mission/build-ui-implementer"},
        }
        report = render_report("example/repo", [issue(state="open")], [pull])
        self.assertIn(r"PR \#23 merged; issue open", report)

    def test_closed_task_without_pr_is_not_claimed_as_merged(self):
        report = render_report("example/repo", [issue(state="closed")], [])
        self.assertIn(r"closed \(no linked PR\)", report)
        self.assertNotIn("Merged PRs: **1**", report)

    def test_untracked_issues_and_unmatched_branches_are_not_claimed_as_mission_tasks(self):
        report = render_report("example/repo", [issue(), {"number": 2, "body": "unrelated"}], [])
        self.assertIn("Mission task issues found: **1**", report)
        self.assertIn("planned / no PR", report)

    def test_active_cross_mission_writer_path_conflicts_are_detected(self):
        first = parse_mission_task(issue(
            mission="mission-one", task="writer-a", paths=["src/shared"]
        ))
        second = parse_mission_task(issue(
            number=11, mission="mission-two", task="writer-b",
            paths=["SRC/shared/private.py"]
        ))
        self.assertEqual(len(find_active_write_conflicts([first, second])), 1)
        report = render_report("example/repo", [
            issue(mission="mission-one", task="writer-a", paths=["src/shared"]),
            issue(number=11, mission="mission-two", task="writer-b",
                  paths=["SRC/shared/private.py"]),
        ], [])
        self.assertIn("Active cross-mission write-scope conflicts: **1**", report)
        self.assertIn(r"SRC/shared/private\.py", report)

    def test_closed_tasks_and_read_only_reviewers_do_not_hold_write_locks(self):
        writer = parse_mission_task(issue(mission="mission-one", task="writer-a"))
        closed = parse_mission_task(issue(
            number=11, mission="mission-two", task="writer-b",
            state="closed", paths=["src/ui.py"]
        ))
        reviewer = parse_mission_task(issue(
            number=12, mission="mission-three", task="review",
            role="reviewer", paths=["src/ui.py"]
        ))
        self.assertEqual(find_active_write_conflicts([writer, closed]), [])
        self.assertEqual(find_active_write_conflicts([writer, reviewer]), [])

    def test_architect_is_read_only_and_does_not_hold_write_ownership(self):
        writer = parse_mission_task(issue(mission="mission-one", task="writer"))
        architect = parse_mission_task(issue(
            number=12, mission="mission-two", task="design",
            role="architect", paths=["src/ui.py"]
        ))
        self.assertIsNotNone(architect)
        self.assertIsNone(architect["branch"])
        self.assertEqual(find_active_write_conflicts([writer, architect]), [])

    def test_writer_dependency_waits_for_merged_upstream_pr(self):
        upstream = parse_mission_task(issue(task="base"))
        downstream = parse_mission_task(issue(
            number=11, task="next", depends_on=["base"]
        ))
        tasks = {"base": upstream, "next": downstream}
        self.assertEqual(
            dependency_gate(downstream, tasks, {}),
            "blocked: base (no PR)",
        )
        draft = {
            "number": 30, "state": "open", "draft": True, "merged_at": None,
            "head": {"ref": "agent/demo-mission/base-implementer"},
        }
        self.assertEqual(
            dependency_gate(downstream, tasks, {upstream["branch"]: [draft]}),
            "blocked: base (PR is draft)",
        )
        merged = {
            "number": 30, "state": "closed", "draft": False,
            "merged_at": "2027-01-02T01:00:00Z",
            "head": {"ref": "agent/demo-mission/base-implementer"},
        }
        self.assertEqual(
            dependency_gate(downstream, tasks, {upstream["branch"]: [merged]}),
            "ready",
        )

    def test_read_only_reviewer_can_start_when_upstream_pr_is_ready_for_review(self):
        upstream = parse_mission_task(issue(task="base"))
        reviewer = parse_mission_task(issue(
            number=11, task="review", role="reviewer", depends_on=["base"]
        ))
        tasks = {"base": upstream, "review": reviewer}
        draft = {
            "number": 30, "state": "open", "draft": True,
            "head": {"ref": "agent/demo-mission/base-implementer"},
        }
        ready = {
            "number": 31, "state": "open", "draft": False,
            "head": {"ref": "agent/demo-mission/base-implementer"},
        }
        self.assertEqual(
            dependency_gate(reviewer, tasks, {upstream["branch"]: [draft]}),
            "blocked: base (PR is draft)",
        )
        self.assertEqual(
            dependency_gate(reviewer, tasks, {upstream["branch"]: [ready]}),
            "ready",
        )

    def test_dependency_on_closed_read_only_architect_is_ready(self):
        architect = parse_mission_task(issue(
            mission="demo-mission", task="design", role="architect", state="closed"
        ))
        writer = parse_mission_task(issue(
            number=11, mission="demo-mission", task="implementation",
            depends_on=["design"]
        ))
        tasks = {"design": architect, "implementation": writer}
        self.assertEqual(dependency_gate(writer, tasks, {}), "ready")

    def test_markdown_is_escaped_and_invalid_urls_are_not_linked(self):
        hostile = issue()
        hostile["title"] = "[click](javascript:alert(1))"
        hostile["html_url"] = "javascript:alert(1)"
        report = render_report("example/repo", [hostile], [])
        self.assertIn(r"\[click\]\(javascript:alert\(1\)\)", report)
        self.assertIn("| #10 |", report)


if __name__ == "__main__":
    unittest.main()
