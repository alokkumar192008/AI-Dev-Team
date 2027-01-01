"""Unit tests for Ruby YAML.safe_load workflow validation in validate_repo."""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import validate_repo


class ValidateWorkflowTests(unittest.TestCase):
    def test_real_workflows_pass(self):
        for name in ("team-status.yml", "prepare-agent-task.yml"):
            with self.subTest(workflow=name):
                text = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
                self.assertEqual(validate_repo.validate_workflow_text(name, text), [])

    def test_valid_workflow_dispatch_forms_and_flow_permissions_pass(self):
        cases = (
            (
                "team-status.yml",
                "on: workflow_dispatch\n"
                "permissions: {contents: read, issues: read, pull-requests: read}\n"
                "jobs:\n  report:\n    runs-on: ubuntu-latest\n",
            ),
            (
                "team-status.yml",
                "on: [workflow_dispatch]\n"
                "permissions:\n  contents: read\n  issues: read\n  pull-requests: read\n  actions: none\n"
                "jobs:\n  report:\n    permissions: {contents: read, issues: none}\n",
            ),
            (
                "prepare-agent-task.yml",
                "on:\n  workflow_dispatch:\n    inputs:\n      issues:\n        type: string\n"
                "permissions: {contents: read, issues: read}\n",
            ),
        )
        for name, text in cases:
            with self.subTest(name=name, text=text):
                self.assertEqual(validate_repo.validate_workflow_text(name, text), [])

    def test_rejects_automatic_and_ambiguous_triggers(self):
        base_perms = "permissions: {contents: read, issues: read, pull-requests: read}\n"
        bad_triggers = (
            ("indented push", "on:\n  workflow_dispatch:\n  push:\n"),
            ("quoted push", 'on:\n  workflow_dispatch:\n  "push":\n'),
            ("quoted on", '"on":\n  push:\n'),
            ("issue_comment", "on:\n  issue_comment:\n"),
            ("workflow_run", "on:\n  workflow_run:\n"),
            ("flow mapping with push", "on: {workflow_dispatch: {}, push: {}}\n"),
            ("inline list with push", "on: [workflow_dispatch, push]\n"),
            ("empty list", "on: []\n"),
            ("non-string list item", "on: [123]\n"),
            ("ambiguous on and quoted on", 'on:\n  workflow_dispatch:\n"on":\n  push:\n'),
            ("missing on", ""),
            ("invalid workflow_dispatch value", "on:\n  workflow_dispatch: true\n"),
        )
        for label, trigger_block in bad_triggers:
            with self.subTest(case=label):
                errors = validate_repo.validate_workflow_text(
                    "team-status.yml", trigger_block + base_perms
                )
                self.assertTrue(errors, f"Expected errors for {label}")

    def test_rejects_disallowed_top_level_and_job_level_permissions(self):
        header = "on:\n  workflow_dispatch:\n"
        bad_perms = (
            ("quoted actions write", 'permissions:\n  contents: read\n  issues: read\n  pull-requests: read\n  "actions": write\n'),
            ("quoted write value", 'permissions:\n  contents: read\n  issues: read\n  pull-requests: read\n  actions: "write"\n'),
            ("write-all", "permissions: write-all\n"),
            ("read-all", "permissions: read-all\n"),
            ("flow mapping write", "permissions: {contents: write, issues: read, pull-requests: read}\n"),
            ("missing required scope", "permissions: {contents: read, issues: read}\n"),
            ("boolean permission value", "permissions: {contents: read, issues: read, pull-requests: read, actions: true}\n"),
            (
                "job-level write",
                "permissions: {contents: read, issues: read, pull-requests: read}\n"
                "jobs:\n  report:\n    permissions: {contents: write}\n",
            ),
            (
                "job-level write-all",
                "permissions: {contents: read, issues: read, pull-requests: read}\n"
                "jobs:\n  report:\n    permissions: write-all\n",
            ),
        )
        for label, perms_block in bad_perms:
            with self.subTest(case=label):
                errors = validate_repo.validate_workflow_text(
                    "team-status.yml", header + perms_block
                )
                self.assertTrue(errors, f"Expected errors for {label}")

    def test_fails_closed_on_invalid_yaml_and_missing_ruby(self):
        bad_yaml_errors = validate_repo.validate_workflow_text(
            "team-status.yml", "on: [workflow_dispatch\n"
        )
        self.assertTrue(any("invalid yaml" in err.lower() for err in bad_yaml_errors))

        with patch.object(validate_repo.subprocess, "run", side_effect=FileNotFoundError):
            missing_ruby_errors = validate_repo.validate_workflow_text(
                "team-status.yml", "on: workflow_dispatch\n"
            )
        self.assertTrue(any("ruby" in err.lower() for err in missing_ruby_errors))


if __name__ == "__main__":
    unittest.main()
