import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from mission_task_packet import build_mission_task_packet
from prepare_agent_task import build_packet
from mission_planner import build_mission_plan


def mission_issue(role="implementer", state="open"):
    read_only = role in {"architect", "reviewer", "qa"}
    branch = "none (read-only role)" if read_only else f"agent/demo/build-{role}"
    scope = "## Scope (read-only)" if read_only else "## Owned files (write scope)"
    readonly_instruction = "- Architect, Reviewer, and QA tasks are read-only; do not edit, push, or create a branch." if read_only else "- Work only in the assigned paths; use the task-specific branch and open a PR."
    body = "\n".join([
        "# Build task", "", "## Mission", "- Mission ID: demo", "- Goal: Build a small feature.", "- Repository: owner/repo", "",
        "## Assignment", "- Task ID: demo-build", "- Agent: Test Agent", "- Provider: antigravity",
        f"- Role: {role}", "- Risk: low", "- Depends on: None", f"- Branch: {branch}", "",
        scope, "- src/main.py", "", "## Acceptance criteria", "- [ ] Feature works.", "",
        "## Out of scope", "- No deployment.", "", "## Instructions", "Implement only the requested feature.", "",
        "## Required hand-off", readonly_instruction,
    ])
    return {"number": 42, "title": "[demo/build] Build task", "body": body, "state": state}


class MissionTaskPacketTests(unittest.TestCase):
    def test_legacy_agent_task_format_still_uses_original_builder(self):
        issue = {
            "number": 12,
            "title": "[task] Add a small regression test",
            "state": "OPEN",
            "body": "\n".join([
                "### Goal", "", "Add a regression test.",
                "", "### Primary agent", "", "Google Antigravity",
                "", "### Scope", "", "Only tests/test_task_packet.py.",
                "", "### Out of scope", "", "Do not change runtime code.",
                "", "### Acceptance criteria", "", "- [ ] Add the regression test.",
                "", "### Validation", "", "Run python3 -m unittest discover -s tests -v.",
                "", "### Risk", "", "Low",
            ]),
        }
        packet = build_packet(issue, "owner/repo")
        self.assertIn("Agent task packet — #12", packet)
        self.assertIn("Allowed scope", packet)

    def test_real_mission_planner_output_passes_prepare_workflow(self):
        plan = build_mission_plan({
            "mission_id": "smoke-test",
            "repository": "owner/repo",
            "goal": "Build a small feature.",
            "no_spend": True,
            "tasks": [{
                "task_id": "build",
                "title": "Build the feature",
                "provider": "antigravity",
                "agent_name": "Worker",
                "role": "implementer",
                "depends_on": [],
                "allowed_paths": ["src/main.py"],
                "acceptance_criteria": ["The feature works."],
                "out_of_scope": ["Do not deploy."],
                "instructions": "Implement the feature and test it.",
                "risk": "low",
            }],
        })
        task = plan["tasks"][0]
        issue = {"number": 77, "title": task["title"], "body": task["issue_body"], "state": "open"}
        packet = build_packet(issue, "owner/repo")
        self.assertIn("Mission ID: smoke-test", packet)
        self.assertIn("Task branch: agent/smoke-test/build-implementer", packet)
        self.assertIn("Implement the feature and test it.", packet)

    def test_writer_packet_preserves_mission_and_branch_contract(self):
        packet = build_packet(mission_issue(), "owner/repo")
        self.assertIn("Mission ID: demo", packet)
        self.assertIn("Task ID: build", packet)
        self.assertIn("Task branch: agent/demo/build-implementer", packet)
        self.assertIn("use exactly this branch", packet)
        self.assertIn("Acceptance criteria", packet)

    def test_read_only_packet_forbids_all_writes(self):
        packet = build_packet(mission_issue("reviewer"), "owner/repo")
        self.assertIn("Task branch: none (read-only)", packet)
        self.assertIn("READ-ONLY assignment", packet)
        self.assertIn("do not edit files, create branches, commit, push", packet)

    def test_rejects_closed_issue_pull_request_and_malformed_metadata(self):
        with self.assertRaisesRegex(ValueError, "must be open"):
            build_mission_task_packet(mission_issue(state="closed"), "owner/repo")
        pr = mission_issue()
        pr["pull_request"] = {"url": "https://api.github.com/pulls/1"}
        with self.assertRaisesRegex(ValueError, "pull request"):
            build_mission_task_packet(pr, "owner/repo")
        bad = mission_issue()
        bad["body"] = bad["body"].replace("agent/demo/build-implementer", "https://evil.example")
        with self.assertRaisesRegex(ValueError, "metadata"):
            build_mission_task_packet(bad, "owner/repo")

    def test_rejects_high_risk_and_missing_acceptance_criteria(self):
        high = mission_issue()
        high["body"] = high["body"].replace("- Risk: low", "- Risk: high")
        with self.assertRaisesRegex(ValueError, "risk"):
            build_mission_task_packet(high, "owner/repo")
        missing = mission_issue()
        missing["body"] = missing["body"].replace("## Acceptance criteria\n- [ ] Feature works.\n", "")
        with self.assertRaisesRegex(ValueError, "Acceptance criteria"):
            build_mission_task_packet(missing, "owner/repo")

    def test_rejects_repository_mismatch(self):
        with self.assertRaisesRegex(ValueError, "does not match"):
            build_mission_task_packet(mission_issue(), "another/repo")

    def test_malformed_mission_issue_cannot_fall_back_to_legacy_form(self):
        bad = mission_issue()
        bad["body"] = bad["body"].replace("agent/demo/build-implementer", "bad branch") + "\\n\\n### Goal\\n\\nPretend this is a standard task.\\n"
        with self.assertRaisesRegex(ValueError, "mission-task metadata"):
            build_packet(bad, "owner/repo")

    def test_rejects_credentials_and_invalid_repository(self):
        bad = mission_issue()
        bad["body"] += "\ncredential ghp_" + "A" * 32
        with self.assertRaisesRegex(ValueError, "credential"):
            build_mission_task_packet(bad, "owner/repo")
        with self.assertRaisesRegex(ValueError, "owner/name"):
            build_mission_task_packet(mission_issue(), "owner/../repo")


if __name__ == "__main__":
    unittest.main()
