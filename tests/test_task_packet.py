"""Tests for task validation and safe agent hand-off packet generation."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from task_packet import build_task_packet, parse_issue_fields, validate_issue


def valid_issue():
    return {
        "number": 12,
        "title": "[task] Add a small regression test",
        "state": "open",
        "body": """### Goal

Add a regression test for the packet builder.

### Primary agent

Google Antigravity

### Context and references

Read the task packet code first.

### Scope

Only tests/test_task_packet.py.

### Out of scope

Do not change runtime code.

### Acceptance criteria

- [ ] Add a test for invalid branch names.
- [ ] Keep all existing tests passing.

### Validation

Run python3 -m unittest discover -s tests -v.

### Risk

Low
""",
    }


class TaskPacketTests(unittest.TestCase):
    def test_parse_issue_fields(self):
        fields = parse_issue_fields(valid_issue()["body"])
        self.assertEqual(fields["primary agent"], "Google Antigravity")
        self.assertIn("invalid branch names", fields["acceptance criteria"])

    def test_valid_issue_produces_packet(self):
        packet = build_task_packet(valid_issue(), "owner/repo")
        self.assertIn("Agent task packet — #12", packet)
        self.assertIn("Allowed scope", packet)
        self.assertIn("Do not merge it", packet)
        self.assertIn("Task source: https://github.com/owner/repo/issues/12", packet)

    def test_missing_required_field_is_rejected(self):
        issue = valid_issue()
        issue["body"] = issue["body"].replace(
            "### Validation\n\nRun python3 -m unittest discover -s tests -v.\n\n", ""
        )
        errors = validate_issue(issue)
        self.assertTrue(any("validation" in error.lower() for error in errors))

    def test_invalid_agent_is_rejected(self):
        issue = valid_issue()
        issue["body"] = issue["body"].replace("Google Antigravity", "Unknown Agent")
        errors = validate_issue(issue)
        self.assertTrue(any("primary agent" in error.lower() for error in errors))

    def test_high_risk_requires_human_approval(self):
        issue = valid_issue()
        issue["body"] = issue["body"].replace(
            "### Risk\n\nLow", "### Risk\n\nHigh / needs product-owner approval"
        )
        errors = validate_issue(issue)
        self.assertTrue(any("product-owner approval" in error.lower() for error in errors))

    def test_secret_like_token_blocks_packet(self):
        issue = valid_issue()
        issue["body"] += "\n\nExample token: " + "ghp_" + "ABCDEFGHIJKLMNOPQRSTUVWXYZ123456"
        errors = validate_issue(issue)
        self.assertTrue(any("credential" in error.lower() for error in errors))

    def test_closed_issue_is_rejected(self):
        issue = valid_issue()
        issue["state"] = "closed"
        self.assertTrue(any("must be open" in error for error in validate_issue(issue)))

    def test_invalid_base_ref_is_rejected(self):
        with self.assertRaises(ValueError):
            build_task_packet(valid_issue(), "owner/repo", "../main")

    def test_repo_must_be_owner_name(self):
        with self.assertRaises(ValueError):
            build_task_packet(valid_issue(), "not-a-repository")

    def test_missing_issue_number_is_rejected(self):
        issue = valid_issue()
        issue.pop("number")
        errors = validate_issue(issue)
        self.assertTrue(any("valid issue number" in error for error in errors))

    def test_open_state_is_case_insensitive(self):
        for state in ("open", "OPEN", "Open", " open "):
            with self.subTest(state=state):
                issue = valid_issue()
                issue["state"] = state
                self.assertEqual(validate_issue(issue), [])
                packet = build_task_packet(issue, "owner/repo")
                self.assertIn("Agent task packet — #12", packet)

    def test_missing_or_invalid_state_is_rejected(self):
        missing = valid_issue()
        missing.pop("state")
        self.assertTrue(any("must be open" in error for error in validate_issue(missing)))

        for bad_state in (None, "", "   ", "CLOSED", "pending", 123, True, ["open"]):
            with self.subTest(state=bad_state):
                issue = valid_issue()
                issue["state"] = bad_state
                errors = validate_issue(issue)
                self.assertTrue(any("must be open" in error for error in errors))

    def test_non_dict_issue_is_rejected(self):
        for bad_issue in (None, [], "not-an-object", 42):
            with self.subTest(issue=bad_issue):
                errors = validate_issue(bad_issue)
                self.assertEqual(errors, ["The task issue must be a JSON object."])
                with self.assertRaises(ValueError):
                    build_task_packet(bad_issue, "owner/repo")

    def test_boolean_and_non_positive_issue_numbers_are_rejected(self):
        for bad_number in (True, False, 0, -3, "12"):
            with self.subTest(number=bad_number):
                issue = valid_issue()
                issue["number"] = bad_number
                errors = validate_issue(issue)
                self.assertTrue(any("valid issue number" in error for error in errors))

    def test_pull_request_item_is_rejected(self):
        issue = valid_issue()
        issue["pull_request"] = {"url": "https://api.github.com/repos/owner/repo/pulls/12"}
        errors = validate_issue(issue)
        self.assertTrue(any("pull request" in error.lower() for error in errors))

    def test_invalid_risk_is_rejected(self):
        issue = valid_issue()
        issue["body"] = issue["body"].replace("### Risk\n\nLow", "### Risk\n\nExtreme")
        errors = validate_issue(issue)
        self.assertTrue(any("risk must be" in error.lower() for error in errors))

    def test_secret_like_token_in_title_blocks_packet(self):
        issue = valid_issue()
        issue["title"] += " " + "ghp_" + "ABCDEFGHIJKLMNOPQRSTUVWXYZ123456"
        errors = validate_issue(issue)
        self.assertTrue(any("credential" in error.lower() for error in errors))

    def test_overly_long_body_is_rejected(self):
        issue = valid_issue()
        issue["body"] += "\n" + ("x" * 20001)
        errors = validate_issue(issue)
        self.assertTrue(any("too long" in error.lower() for error in errors))


if __name__ == "__main__":
    unittest.main()
