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
                '"on": workflow_dispatch\n'
                "permissions: {contents: read, issues: read, pull-requests: read}\n"
                "jobs:\n  report:\n    runs-on: ubuntu-latest\n",
            ),
            (
                "team-status.yml",
                "'on': workflow_dispatch\n"
                "permissions: {contents: read, issues: read, pull-requests: read}\n"
                "jobs:\n  report:\n    runs-on: ubuntu-latest\n",
            ),
            (
                "team-status.yml",
                "!!str on: workflow_dispatch\n"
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
            ("quoted on with push", '"on":\n  push:\n'),
            ("double-quoted true", '"true": workflow_dispatch\n'),
            ("single-quoted true", "'true': workflow_dispatch\n"),
            ("unquoted true", "true: workflow_dispatch\n"),
            ("unquoted yes", "yes: workflow_dispatch\n"),
            ("uppercase ON", "ON: workflow_dispatch\n"),
            ("mixed-case On", "On: workflow_dispatch\n"),
            ("explicit bool on", "!!bool on: workflow_dispatch\n"),
            ("explicit bool quoted on", '!!bool "on": workflow_dispatch\n'),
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

    def test_rejects_duplicate_trigger_keys(self):
        base_perms = "permissions: {contents: read, issues: read, pull-requests: read}\n"
        cases = (
            ("duplicate on", "on:\n  workflow_dispatch:\non:\n  push:\n"),
            ("on and quoted on", 'on:\n  workflow_dispatch:\n"on":\n  workflow_dispatch:\n'),
            ("on and single-quoted on", "on:\n  workflow_dispatch:\n'on':\n  workflow_dispatch:\n"),
            ("on and ON", "on:\n  workflow_dispatch:\nON:\n  workflow_dispatch:\n"),
            ("on and yes", "on:\n  workflow_dispatch:\nyes:\n  push:\n"),
            ("on and true", "on:\n  workflow_dispatch:\ntrue:\n  push:\n"),
            ("quoted on and true", '"on":\n  workflow_dispatch:\ntrue:\n  workflow_dispatch:\n'),
            ("on and !!str on", "on:\n  workflow_dispatch:\n!!str on:\n  workflow_dispatch:\n"),
            ("duplicate workflow_dispatch", "on:\n  workflow_dispatch:\n  workflow_dispatch:\n"),
            (
                "unquoted and quoted workflow_dispatch",
                'on:\n  workflow_dispatch:\n  "workflow_dispatch":\n',
            ),
            (
                "flow mapping duplicate trigger",
                'on: {workflow_dispatch: null, "workflow_dispatch": null}\n',
            ),
            (
                "duplicate nested input key",
                "on:\n  workflow_dispatch:\n    inputs:\n      issue_number:\n        type: string\n"
                '      "issue_number":\n        type: string\n',
            ),
        )
        for label, trigger_block in cases:
            with self.subTest(case=label):
                errors = validate_repo.validate_workflow_text(
                    "team-status.yml", trigger_block + base_perms
                )
                self.assertTrue(errors, f"Expected errors for {label}")
                self.assertTrue(
                    any("duplicate" in err.lower() or "ambiguous" in err.lower() for err in errors),
                    f"Expected duplicate-key error for {label}, got: {errors}",
                )

    def test_rejects_duplicate_permissions_keys(self):
        header = "on:\n  workflow_dispatch:\n"
        cases = (
            (
                "duplicate top-level permissions block",
                "permissions: {contents: write}\n"
                "permissions: {contents: read, issues: read, pull-requests: read}\n",
            ),
            (
                "unquoted and quoted permissions block",
                '"permissions": {contents: write}\n'
                "permissions: {contents: read, issues: read, pull-requests: read}\n",
            ),
            (
                "duplicate contents scope",
                "permissions:\n  contents: write\n  contents: read\n  issues: read\n  pull-requests: read\n",
            ),
            (
                "unquoted and quoted scope",
                'permissions:\n  contents: write\n  "contents": read\n  issues: read\n  pull-requests: read\n',
            ),
            (
                "single-quoted duplicate scope",
                "permissions:\n  contents: read\n  'contents': read\n  issues: read\n  pull-requests: read\n",
            ),
            (
                "case-insensitive duplicate scope",
                "permissions:\n  contents: read\n  Contents: read\n  issues: read\n  pull-requests: read\n",
            ),
            (
                "flow mapping duplicate scope",
                'permissions: {contents: write, "contents": read, issues: read, pull-requests: read}\n',
            ),
            (
                "job-level duplicate permissions block",
                "permissions: {contents: read, issues: read, pull-requests: read}\n"
                "jobs:\n  report:\n    permissions: {contents: write}\n    permissions: {contents: read}\n",
            ),
            (
                "job-level duplicate scope",
                "permissions: {contents: read, issues: read, pull-requests: read}\n"
                'jobs:\n  report:\n    permissions:\n      contents: write\n      "contents": read\n',
            ),
            (
                "job-level case-insensitive duplicate scope",
                "permissions: {contents: read, issues: read, pull-requests: read}\n"
                "jobs:\n  report:\n    permissions:\n      contents: read\n      Contents: read\n",
            ),
        )
        for label, perms_block in cases:
            with self.subTest(case=label):
                errors = validate_repo.validate_workflow_text(
                    "team-status.yml", header + perms_block
                )
                self.assertTrue(errors, f"Expected errors for {label}")
                self.assertTrue(
                    any("duplicate" in err.lower() for err in errors),
                    f"Expected duplicate-key error for {label}, got: {errors}",
                )

    def test_rejects_duplicate_job_and_nested_keys(self):
        base = (
            "on:\n  workflow_dispatch:\n"
            "permissions: {contents: read, issues: read, pull-requests: read}\n"
        )
        cases = (
            (
                "duplicate jobs block",
                "jobs:\n  evil:\n    runs-on: ubuntu-latest\n"
                "jobs:\n  report:\n    runs-on: ubuntu-latest\n",
            ),
            (
                "unquoted and quoted jobs block",
                '"jobs":\n  evil:\n    runs-on: ubuntu-latest\n'
                "jobs:\n  report:\n    runs-on: ubuntu-latest\n",
            ),
            (
                "duplicate job id",
                "jobs:\n  report:\n    runs-on: ubuntu-latest\n"
                "  report:\n    runs-on: ubuntu-latest\n",
            ),
            (
                "unquoted and quoted job id",
                "jobs:\n  report:\n    runs-on: ubuntu-latest\n"
                '  "report":\n    runs-on: ubuntu-latest\n',
            ),
            (
                "case-insensitive duplicate job id",
                "jobs:\n  report:\n    runs-on: ubuntu-latest\n"
                "  Report:\n    runs-on: ubuntu-latest\n",
            ),
            (
                "duplicate key inside job",
                "jobs:\n  report:\n    runs-on: ubuntu-latest\n    \"runs-on\": ubuntu-latest\n",
            ),
            (
                "duplicate key inside step with mapping",
                "jobs:\n  report:\n    runs-on: ubuntu-latest\n    steps:\n"
                "      - uses: actions/checkout@v4\n"
                "        with:\n          persist-credentials: false\n"
                '          "persist-credentials": true\n',
            ),
            (
                "int and quoted int key collision",
                "jobs:\n  report:\n    runs-on: ubuntu-latest\n    env:\n      1: a\n      \"1\": b\n",
            ),
        )
        for label, jobs_block in cases:
            with self.subTest(case=label):
                errors = validate_repo.validate_workflow_text("team-status.yml", base + jobs_block)
                self.assertTrue(errors, f"Expected errors for {label}")
                self.assertTrue(
                    any("duplicate" in err.lower() for err in errors),
                    f"Expected duplicate-key error for {label}, got: {errors}",
                )

    def test_rejects_multi_doc_aliases_merge_and_non_scalar_keys(self):
        base = (
            "on:\n  workflow_dispatch:\n"
            "permissions: {contents: read, issues: read, pull-requests: read}\n"
        )
        cases = (
            ("multi-document yaml", base + "---\n" + base, "multi-document"),
            ("yaml alias", base + "defaults: &d\n  run:\n    shell: bash\njobs:\n  report: *d\n", "alias"),
            (
                "yaml merge key",
                base + "jobs:\n  report:\n    <<: {}\n    runs-on: ubuntu-latest\n",
                "merge",
            ),
            (
                "non-scalar key",
                base + "jobs:\n  ? [a, b]\n  : runs-on: ubuntu-latest\n",
                "non-scalar",
            ),
        )
        for label, text, expected in cases:
            with self.subTest(case=label):
                errors = validate_repo.validate_workflow_text("team-status.yml", text)
                self.assertTrue(
                    any(expected in err.lower() for err in errors),
                    f"Expected '{expected}' error for {label}, got: {errors}",
                )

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
