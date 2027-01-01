"""Unit tests for the dependency-free team status report."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from team_status import markdown_cell, next_link, parse_issue_fields, render_report, task_agent, task_state


class TeamStatusTests(unittest.TestCase):
    def test_parse_issue_form_fields(self):
        body = """### Goal

Build a report.

### Primary agent

Google Antigravity

### Scope

Only docs and scripts.
"""
        fields = parse_issue_fields(body)
        self.assertEqual(fields["primary agent"], "Google Antigravity")
        self.assertEqual(fields["scope"], "Only docs and scripts.")

    def test_agent_label_overrides_issue_form(self):
        issue = {
            "body": "### Primary agent\n\nGitHub Copilot",
            "labels": [{"name": "agent:antigravity"}],
        }
        self.assertEqual(task_agent(issue), "antigravity")

    def test_conflicting_status_labels_are_reported(self):
        issue = {
            "labels": [{"name": "status:ready"}, {"name": "status:blocked"}],
            "assignees": [],
        }
        self.assertEqual(task_state(issue), "conflicting status labels")

    def test_unlabelled_issue_is_not_claimed_as_running(self):
        issue = {"labels": [], "assignees": []}
        self.assertEqual(task_state(issue), "ready / unassigned")

    def test_markdown_cells_are_single_line_and_escaped(self):
        self.assertEqual(markdown_cell("first | second\nthird"), "first \\| second third")

    def test_markdown_cells_escape_links_and_formatting(self):
        self.assertEqual(
            markdown_cell("[external](javascript:alert(1))"),
            r"\\[external\\]\\(javascript:alert\\(1\\)\\)",
        )

    def test_next_link_extracts_only_the_next_page(self):
        header = '<https://api.github.com/repos/a/b/issues?page=2>; rel="next", <https://api.github.com/repos/a/b/issues?page=9>; rel="last"'
        self.assertEqual(next_link(header), "https://api.github.com/repos/a/b/issues?page=2")
        self.assertIsNone(next_link(None))

    def test_report_separates_tasks_and_pull_requests(self):
        issues = [
            {
                "number": 7,
                "title": "Write tests",
                "html_url": "https://github.com/example/repo/issues/7",
                "body": "### Primary agent\n\nChatGPT coordinator",
                "labels": [],
                "assignees": [],
                "created_at": "2027-01-01T00:00:00Z",
                "updated_at": "2027-01-01T00:00:00Z",
            },
            {
                "number": 8,
                "title": "Change in progress",
                "pull_request": {"url": "https://api.github.com/example"},
            },
        ]
        pulls = [{
            "number": 9,
            "title": "Implement status report",
            "html_url": "https://github.com/example/repo/pull/9",
            "draft": True,
            "head": {"ref": "feature/status-report"},
            "updated_at": "2027-01-02T00:00:00Z",
        }]
        report = render_report("example/repo", issues, pulls)
        self.assertIn("Open task issues: **1**", report)
        self.assertIn("Open pull requests: **1**", report)
        self.assertIn("ChatGPT coordinator", report)
        self.assertIn("draft", report)
        self.assertNotIn("Change in progress", report)
        self.assertIn("not started by this report", report)


if __name__ == "__main__":
    unittest.main()
