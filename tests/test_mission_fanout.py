import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import mission_fanout


def plan():
    return {"mission_id": "demo", "tasks": [
        {"task_id": "design", "title": "Design task", "issue_body": "Read-only design packet"},
        {"task_id": "build", "title": "Build task", "issue_body": "Implementation packet"},
    ]}


class MissionFanoutTests(unittest.TestCase):
    def test_validation_adds_stable_markers_and_preserves_order(self):
        mission_id, tasks = mission_fanout.validate_plan(plan(), "owner/project")
        self.assertEqual(mission_id, "demo")
        self.assertEqual([x["task_id"] for x in tasks], ["design", "build"])
        self.assertIn("<!-- ai-dev-team:mission=demo;task=design;fingerprint=", tasks[0]["body"])

    def test_rejects_invalid_target_and_duplicate_task_ids(self):
        with self.assertRaises(ValueError):
            mission_fanout.validate_plan(plan(), "owner/../repo")
        bad = plan()
        bad["tasks"].append(dict(bad["tasks"][0]))
        with self.assertRaises(ValueError):
            mission_fanout.validate_plan(bad, "owner/repo")

    @patch("mission_fanout.existing_mission_issues", return_value={})
    def test_dry_run_never_creates_issues(self, existing):
        _, tasks = mission_fanout.validate_plan(plan(), "owner/repo")
        result = mission_fanout.fanout("owner/repo", tasks, "demo", "token", False)
        self.assertEqual([x["status"] for x in result["tasks"]], ["dry_run", "dry_run"])
        self.assertIn("Read-only design packet", result["tasks"][0]["body"])
        existing.assert_called_once()

    @patch("mission_fanout.existing_mission_issues", return_value={"design": {"issue": {"number": 7, "html_url": "https://github.com/o/r/issues/7"}, "fingerprint": "placeholder"}})
    @patch("mission_fanout._request")
    def test_approved_fanout_skips_existing_and_creates_missing(self, request, existing):
        request.return_value = {"number": 8, "html_url": "https://github.com/o/r/issues/8"}
        _, tasks = mission_fanout.validate_plan(plan(), "owner/repo")
        existing.return_value["design"]["fingerprint"] = tasks[0]["fingerprint"]
        result = mission_fanout.fanout("owner/repo", tasks, "demo", "token", True)
        self.assertEqual([x["status"] for x in result["tasks"]], ["already_exists", "created"])
        request.assert_called_once()
        self.assertEqual(request.call_args.args[1], "token")
        self.assertEqual(request.call_args.args[2], "POST")

    @patch("mission_fanout._request")
    def test_existing_issue_scan_rejects_duplicate_markers(self, request):
        marker = "<!-- ai-dev-team:mission=demo;task=design;fingerprint=" + "a" * 64 + " -->"
        request.return_value = [
            {"number": 1, "body": marker, "html_url": "https://github.com/o/r/issues/1"},
            {"number": 2, "body": marker, "html_url": "https://github.com/o/r/issues/2"},
        ]
        with self.assertRaisesRegex(RuntimeError, "Duplicate"):
            mission_fanout.existing_mission_issues("owner/repo", "demo", "token")

    def test_rejects_credential_patterns_before_issue_creation(self):
        bad = plan()
        bad["tasks"][0]["issue_body"] = "token ghp_" + "A" * 32
        with self.assertRaisesRegex(ValueError, "credential"):
            mission_fanout.validate_plan(bad, "owner/repo")

    @patch("mission_fanout.existing_mission_issues")
    @patch("mission_fanout._request")
    def test_retry_rejects_changed_task_content(self, request, existing):
        _, tasks = mission_fanout.validate_plan(plan(), "owner/repo")
        existing.return_value = {"design": {"issue": {"number": 7, "html_url": "https://github.com/o/r/issues/7"}, "fingerprint": "0" * 64}}
        with self.assertRaisesRegex(RuntimeError, "different content"):
            mission_fanout.fanout("owner/repo", tasks, "demo", "token", True)
        request.assert_not_called()

    def test_rejects_missing_or_malformed_plan(self):
        for value in (None, {}, {"mission_id": "../", "tasks": []}):
            with self.assertRaises(ValueError):
                mission_fanout.validate_plan(value, "owner/repo")


if __name__ == "__main__":
    unittest.main()
