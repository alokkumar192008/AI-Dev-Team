"""Unit tests for the dependency-free team status report."""

import http.client
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError, URLError
from urllib.request import Request

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import team_status
from team_status import (
    MAX_PAGES,
    _read_bounded,
    _safe_markdown_url,
    github_get_all,
    markdown_cell,
    next_link,
    parse_issue_fields,
    render_report,
    task_agent,
    task_state,
)

TEST_TOKEN = "sentinel-status-token-value"


def _mock_response(raw_bytes: bytes, link: str | None = None) -> MagicMock:
    response = MagicMock()
    response.__enter__.return_value = response
    response.__exit__.return_value = False
    response.read.side_effect = io.BytesIO(raw_bytes).read
    headers = {}
    if link is not None:
        headers["Link"] = link
    response.headers = headers
    return response


def _mock_opener(side_effect=None, return_value=None) -> MagicMock:
    opener = MagicMock()
    if side_effect is not None:
        opener.open.side_effect = side_effect
    else:
        opener.open.return_value = return_value
    return opener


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
            r"\[external\]\(javascript:alert\(1\)\)",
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
        self.assertIn("[#7](https://github.com/example/repo/issues/7)", report)
        self.assertIn("[#9](https://github.com/example/repo/pull/9)", report)

    def test_safe_markdown_url_sanitizes_untrusted_html_urls(self):
        self.assertEqual(
            _safe_markdown_url("https://github.com/example/repo/issues/7"),
            "https://github.com/example/repo/issues/7",
        )
        bad_urls = (
            "",
            None,
            123,
            "javascript:alert(1)",
            "http://github.com/example/repo/issues/7",
            "https:///missing-host",
            "https://github.com/example/repo/issues/7) injected [x](https://evil.example",
            "https://github.com/example/repo/issues/7[x]",
            "https://github.com/example/repo/issues/7<tag>",
            "https://github.com/example/repo\\evil",
            "https://github.com/example/repo with space",
            "https://github.com/example/repo\nline",
            "https://github.com:invalid/path",
            "https://user@github.com/example/repo/issues/7",
            "https://user:pass@github.com/example/repo/issues/7",
            "https://@github.com/example/repo/issues/7",
            "https://github.com@evil.example/example/repo/issues/7",
            "data:text/html,<script>alert(1)</script>",
        )
        for bad_url in bad_urls:
            with self.subTest(html_url=bad_url):
                self.assertIsNone(_safe_markdown_url(bad_url))
                report = render_report(
                    "example/repo",
                    [{"number": 7, "title": "Issue", "html_url": bad_url}],
                    [{"number": 9, "title": "PR", "html_url": bad_url, "head": {"ref": "feat"}}],
                )
                self.assertIn("| #7 |", report)
                self.assertIn("| #9 |", report)
                self.assertNotIn("[#7](", report)
                self.assertNotIn("[#9](", report)


class TeamStatusFetchTests(unittest.TestCase):
    def test_github_get_all_single_page(self):
        page1 = [{"number": 1}]
        opener = _mock_opener(return_value=_mock_response(json.dumps(page1).encode("utf-8")))
        with patch.object(team_status, "build_opener", return_value=opener) as mock_build_opener:
            result = github_get_all("https://api.github.com", "/repos/a/b/issues", TEST_TOKEN)
        self.assertEqual(result, page1)
        self.assertEqual(opener.open.call_count, 1)
        self.assertIsInstance(mock_build_opener.call_args.args[0], team_status._SafeRedirectHandler)

    def test_github_get_all_follows_same_origin_https_pagination(self):
        page1 = [{"number": 1}]
        page2 = [{"number": 2}]
        link1 = '<https://api.github.com/repos/a/b/issues?per_page=100&page=2>; rel="next"'
        opener = _mock_opener(
            side_effect=[
                _mock_response(json.dumps(page1).encode("utf-8"), link=link1),
                _mock_response(json.dumps(page2).encode("utf-8")),
            ]
        )
        with patch.object(team_status, "build_opener", return_value=opener):
            result = github_get_all("https://api.github.com", "/repos/a/b/issues", TEST_TOKEN)
        self.assertEqual(result, [{"number": 1}, {"number": 2}])
        self.assertEqual(opener.open.call_count, 2)

    def test_github_get_all_rejects_invalid_api_url_without_calling_opener(self):
        bad_urls = (
            "",
            "http://api.github.com",
            "file:///etc/passwd",
            "https://user:pass@api.github.com",
            "https://user@api.github.com",
            "https://@api.github.com",
            "https://api.github.com?x=1",
            "https://api.github.com?",
            "https://api.github.com#frag",
            "https://api.github.com#",
            "https://api.github.com/has space",
            "https://api.github.com/\nnewline",
            "https://api.github.com\\evil",
            "https://api.github.com:invalid",
            "https://",
        )
        for bad_url in bad_urls:
            with self.subTest(api_url=bad_url):
                with patch.object(team_status, "build_opener") as mock_build_opener:
                    with self.assertRaises(RuntimeError) as ctx:
                        github_get_all(bad_url, "/repos/a/b/issues", TEST_TOKEN)
                mock_build_opener.assert_not_called()
                self.assertNotIn(TEST_TOKEN, str(ctx.exception))

    def test_github_get_all_rejects_unsafe_endpoints_without_calling_opener(self):
        bad_endpoints = (
            "",
            "https://evil.example/steal",
            "//evil.example/steal",
            "/repos/../evil",
            "/repos/%2e%2e/evil",
            "/repos/a/b\\issues",
            "/repos/a/b/issues#frag",
            "/repos/a/b/issues with space",
        )
        for endpoint in bad_endpoints:
            with self.subTest(endpoint=endpoint):
                with patch.object(team_status, "build_opener") as mock_build_opener:
                    with self.assertRaises(RuntimeError) as ctx:
                        github_get_all("https://api.github.com", endpoint, TEST_TOKEN)
                mock_build_opener.assert_not_called()
                self.assertNotIn(TEST_TOKEN, str(ctx.exception))

    def test_github_get_all_rejects_unsafe_next_link_without_fetching_it(self):
        bad_next_urls = (
            "https://evil.example/repos/a/b/issues?page=2",
            "http://api.github.com/repos/a/b/issues?page=2",
            "file:///etc/passwd",
            "https://api.github.com:8443/repos/a/b/issues?page=2",
            "https://api.github.com:invalid/repos/a/b/issues?page=2",
            "https://user:pass@api.github.com/repos/a/b/issues?page=2",
            "https://user@api.github.com/repos/a/b/issues?page=2",
            "https://@api.github.com/repos/a/b/issues?page=2",
            "https://api.github.com/repos/a/b/issues?page=2#frag",
            "https://api.github.com/repos/a/b/issues?page=2#",
            "https://api.github.com/repos/a/b/issues\\evil",
            "https://api.github.com/repos/a/b/issues with space",
            "https://api.github.com/repos/a/b/issues\n?page=2",
            "https://api.github.com/user/repos",
            "https://api.github.com/repos/a/b/issues/../pulls",
            "https://api.github.com/repos/a/b/issues/%2e%2e/pulls",
            "https://api.github.com/repos/a/b/issues2?page=2",
        )
        for bad_next in bad_next_urls:
            with self.subTest(next_url=bad_next):
                link = f'<{bad_next}>; rel="next"'
                opener = _mock_opener(return_value=_mock_response(b'[{"number": 1}]', link=link))
                with patch.object(team_status, "build_opener", return_value=opener):
                    with self.assertRaises(RuntimeError) as ctx:
                        github_get_all("https://api.github.com", "/repos/a/b/issues", TEST_TOKEN)
                self.assertEqual(opener.open.call_count, 1)
                self.assertNotIn(TEST_TOKEN, str(ctx.exception))

    def test_redirect_handler_allows_same_origin_https_within_hop_limit(self):
        handler = team_status._SafeRedirectHandler("api.github.com")
        req = Request("https://api.github.com/repos/a/b/issues")
        for hop in range(team_status.MAX_REDIRECTS):
            redirected = handler.redirect_request(
                req,
                io.BytesIO(b""),
                302,
                "Found",
                {},
                f"https://api.github.com/repos/a/b/issues?page={hop + 2}",
            )
            self.assertEqual(
                redirected.full_url,
                f"https://api.github.com/repos/a/b/issues?page={hop + 2}",
            )
        with self.assertRaises(HTTPError):
            handler.redirect_request(
                req,
                io.BytesIO(b""),
                302,
                "Found",
                {},
                "https://api.github.com/repos/a/b/issues?page=99",
            )

    def test_redirect_handler_rejects_unsafe_redirect_targets(self):
        req = Request("https://api.github.com/repos/a/b/issues")
        bad_targets = (
            "http://api.github.com/repos/a/b/issues?page=2",
            "https://evil.example/repos/a/b/issues?page=2",
            "https://api.github.com:8443/repos/a/b/issues?page=2",
            "https://user:pass@api.github.com/repos/a/b/issues?page=2",
            "https://@api.github.com/repos/a/b/issues?page=2",
            "https://api.github.com/repos/a/b/issues?page=2#frag",
            "https://api.github.com/repos\\evil",
            "https://api.github.com/with space",
            "https://api.github.com/\nnewline",
            "file:///etc/passwd",
        )
        for target in bad_targets:
            with self.subTest(target=target):
                handler = team_status._SafeRedirectHandler("api.github.com")
                with self.assertRaises(HTTPError):
                    handler.redirect_request(req, io.BytesIO(b""), 302, "Found", {}, target)

    def test_github_get_all_detects_self_loop_and_case_normalized_cycle(self):
        for next_url in (
            "https://api.github.com/repos/a/b/issues?per_page=100",
            "https://API.GITHUB.COM/repos/a/b/issues?per_page=100",
        ):
            with self.subTest(next_url=next_url):
                link = f'<{next_url}>; rel="next"'
                opener = _mock_opener(return_value=_mock_response(b'[{"number": 1}]', link=link))
                with patch.object(team_status, "build_opener", return_value=opener):
                    with self.assertRaises(RuntimeError) as ctx:
                        github_get_all("https://api.github.com", "/repos/a/b/issues", TEST_TOKEN)
                self.assertEqual(opener.open.call_count, 1)
                self.assertIn("repeated", str(ctx.exception).lower())

    def test_github_get_all_detects_multi_hop_pagination_cycle(self):
        url1 = "https://api.github.com/repos/a/b/issues?per_page=100"
        url2 = "https://api.github.com/repos/a/b/issues?per_page=100&page=2"
        opener = _mock_opener(
            side_effect=[
                _mock_response(b'[{"number": 1}]', link=f'<{url2}>; rel="next"'),
                _mock_response(b'[{"number": 2}]', link=f'<{url1}>; rel="next"'),
            ]
        )
        with patch.object(team_status, "build_opener", return_value=opener):
            with self.assertRaises(RuntimeError) as ctx:
                github_get_all("https://api.github.com", "/repos/a/b/issues", TEST_TOKEN)
        self.assertEqual(opener.open.call_count, 2)
        self.assertIn("repeated", str(ctx.exception).lower())

    def test_github_get_all_allows_exact_max_pages_and_blocks_excess(self):
        exact_responses = [
            _mock_response(
                json.dumps([{"number": i}]).encode("utf-8"),
                link=(
                    f'<https://api.github.com/repos/a/b/issues?per_page=100&page={i + 2}>; rel="next"'
                    if i < MAX_PAGES - 1
                    else None
                ),
            )
            for i in range(MAX_PAGES)
        ]
        opener = _mock_opener(side_effect=exact_responses)
        with patch.object(team_status, "build_opener", return_value=opener):
            items = github_get_all("https://api.github.com", "/repos/a/b/issues", TEST_TOKEN)
        self.assertEqual(len(items), MAX_PAGES)
        self.assertEqual(opener.open.call_count, MAX_PAGES)

        excess_responses = [
            _mock_response(
                b'[{"number": 1}]',
                link=f'<https://api.github.com/repos/a/b/issues?per_page=100&page={i + 2}>; rel="next"',
            )
            for i in range(MAX_PAGES + 2)
        ]
        opener = _mock_opener(side_effect=excess_responses)
        with patch.object(team_status, "build_opener", return_value=opener):
            with self.assertRaises(RuntimeError) as ctx:
                github_get_all("https://api.github.com", "/repos/a/b/issues", TEST_TOKEN)
        self.assertEqual(opener.open.call_count, MAX_PAGES)
        self.assertIn("page limit", str(ctx.exception).lower())

    def test_github_get_all_handles_http_error_without_leaking_token(self):
        error = HTTPError(
            "https://api.github.com/repos/a/b/issues",
            403,
            f"Forbidden {TEST_TOKEN}",
            hdrs=None,
            fp=io.BytesIO(TEST_TOKEN.encode("utf-8")),
        )
        try:
            opener = _mock_opener(side_effect=error)
            with patch.object(team_status, "build_opener", return_value=opener):
                with self.assertRaises(RuntimeError) as ctx:
                    github_get_all("https://api.github.com", "/repos/a/b/issues", TEST_TOKEN)
        finally:
            error.close()
        self.assertIn("HTTP 403", str(ctx.exception))
        self.assertNotIn(TEST_TOKEN, str(ctx.exception))

    def test_github_get_all_handles_network_timeout_oserror_and_http_exceptions(self):
        exceptions = (
            URLError(f"network error {TEST_TOKEN}"),
            TimeoutError(f"timeout {TEST_TOKEN}"),
            ConnectionResetError(f"reset {TEST_TOKEN}"),
            http.client.IncompleteRead(TEST_TOKEN.encode("utf-8"), 50),
            ValueError(f"bad header {TEST_TOKEN}"),
        )
        for exc in exceptions:
            with self.subTest(exception=type(exc).__name__):
                opener = _mock_opener(side_effect=exc)
                with patch.object(team_status, "build_opener", return_value=opener):
                    with self.assertRaises(RuntimeError) as ctx:
                        github_get_all("https://api.github.com", "/repos/a/b/issues", TEST_TOKEN)
                self.assertNotIn(TEST_TOKEN, str(ctx.exception))

    def test_github_get_all_rejects_invalid_utf8_json_and_response_shapes(self):
        cases = (
            b"\xff\xfe",
            b"{bad-json",
            b"{}",
            b'"text"',
            b"123",
            b'[{"ok": 1}, "not-a-dict"]',
            b"[1]",
            b"[null]",
        )
        for raw in cases:
            with self.subTest(raw=raw):
                opener = _mock_opener(return_value=_mock_response(raw))
                with patch.object(team_status, "build_opener", return_value=opener):
                    with self.assertRaises(RuntimeError) as ctx:
                        github_get_all("https://api.github.com", "/repos/a/b/issues", TEST_TOKEN)
                self.assertNotIn(TEST_TOKEN, str(ctx.exception))

    def test_main_exit_code_0_on_success_and_when_api_url_unset(self):
        for include_api_url in (True, False):
            with self.subTest(include_api_url=include_api_url):
                env = {
                    "GITHUB_REPOSITORY": "owner/repo",
                    "GITHUB_TOKEN": TEST_TOKEN,
                }
                if include_api_url:
                    env["GITHUB_API_URL"] = "https://api.github.com"
                stdout = io.StringIO()
                stderr = io.StringIO()
                with patch.dict(os.environ, env, clear=True):
                    with patch.object(team_status, "github_get_all", side_effect=[[], []]):
                        with patch.object(sys, "stdout", stdout), patch.object(sys, "stderr", stderr):
                            code = team_status.main()
                self.assertEqual(code, 0)
                self.assertIn("AI-Dev-Team status — owner/repo", stdout.getvalue())
                self.assertEqual(stderr.getvalue(), "")

    def test_main_exit_code_1_on_runtime_error(self):
        env = {
            "GITHUB_REPOSITORY": "owner/repo",
            "GITHUB_TOKEN": TEST_TOKEN,
            "GITHUB_API_URL": "https://api.github.com",
        }
        stderr = io.StringIO()
        with patch.dict(os.environ, env, clear=True):
            with patch.object(team_status, "github_get_all", side_effect=RuntimeError("api failure")):
                with patch.object(sys, "stderr", stderr):
                    code = team_status.main()
        self.assertEqual(code, 1)
        self.assertIn("api failure", stderr.getvalue())

    def test_main_exit_code_2_on_invalid_env_inputs(self):
        cases = (
            {"GITHUB_REPOSITORY": "a/b/c", "GITHUB_TOKEN": TEST_TOKEN, "GITHUB_API_URL": "https://api.github.com"},
            {"GITHUB_REPOSITORY": "/", "GITHUB_TOKEN": TEST_TOKEN, "GITHUB_API_URL": "https://api.github.com"},
            {"GITHUB_REPOSITORY": "owner/repo?x=1", "GITHUB_TOKEN": TEST_TOKEN, "GITHUB_API_URL": "https://api.github.com"},
            {"GITHUB_REPOSITORY": ".", "GITHUB_TOKEN": TEST_TOKEN, "GITHUB_API_URL": "https://api.github.com"},
            {"GITHUB_REPOSITORY": "..", "GITHUB_TOKEN": TEST_TOKEN, "GITHUB_API_URL": "https://api.github.com"},
            {"GITHUB_REPOSITORY": "../..", "GITHUB_TOKEN": TEST_TOKEN, "GITHUB_API_URL": "https://api.github.com"},
            {"GITHUB_REPOSITORY": "../evil", "GITHUB_TOKEN": TEST_TOKEN, "GITHUB_API_URL": "https://api.github.com"},
            {"GITHUB_REPOSITORY": "owner/..", "GITHUB_TOKEN": TEST_TOKEN, "GITHUB_API_URL": "https://api.github.com"},
            {"GITHUB_REPOSITORY": "owner/.", "GITHUB_TOKEN": TEST_TOKEN, "GITHUB_API_URL": "https://api.github.com"},
            {"GITHUB_REPOSITORY": "./repo", "GITHUB_TOKEN": TEST_TOKEN, "GITHUB_API_URL": "https://api.github.com"},
            {"GITHUB_REPOSITORY": "", "GITHUB_TOKEN": TEST_TOKEN, "GITHUB_API_URL": "https://api.github.com"},
            {"GITHUB_REPOSITORY": "owner/repo", "GITHUB_TOKEN": "", "GITHUB_API_URL": "https://api.github.com"},
            {"GITHUB_REPOSITORY": "owner/repo", "GITHUB_TOKEN": TEST_TOKEN, "GITHUB_API_URL": ""},
            {"GITHUB_REPOSITORY": "owner/repo", "GITHUB_TOKEN": TEST_TOKEN, "GITHUB_API_URL": "http://api.github.com"},
            {"GITHUB_REPOSITORY": "owner/repo", "GITHUB_TOKEN": TEST_TOKEN, "GITHUB_API_URL": "https://api.github.com#frag"},
            {"GITHUB_REPOSITORY": "owner/repo", "GITHUB_TOKEN": TEST_TOKEN, "GITHUB_API_URL": "https://api.github.com\\evil"},
        )
        for env in cases:
            with self.subTest(env=env):
                stderr = io.StringIO()
                with patch.dict(os.environ, env, clear=True):
                    with patch.object(team_status, "build_opener") as mock_build_opener:
                        with patch.object(sys, "stderr", stderr):
                            code = team_status.main()
                self.assertEqual(code, 2)
                mock_build_opener.assert_not_called()

    def test_read_bounded_enforces_limit_and_github_get_all_caps_response(self):
        with self.assertRaises(ValueError):
            _read_bounded(io.BytesIO(b"abc"), max_bytes=-1)

        self.assertEqual(_read_bounded(io.BytesIO(b"abcde"), max_bytes=5), b"abcde")
        with self.assertRaises(RuntimeError) as ctx:
            _read_bounded(io.BytesIO(b"abcdef"), max_bytes=5)
        self.assertIn("maximum allowed size", str(ctx.exception).lower())

        multi_chunk = b"x" * (65536 * 2 + 17)
        self.assertEqual(_read_bounded(io.BytesIO(multi_chunk), max_bytes=len(multi_chunk)), multi_chunk)
        with self.assertRaises(RuntimeError) as ctx:
            _read_bounded(io.BytesIO(multi_chunk + b"!"), max_bytes=len(multi_chunk))
        self.assertIn("maximum allowed size", str(ctx.exception).lower())

        exact_payload = b"[" + b" " * (team_status.MAX_RESPONSE_BYTES - 2) + b"]"
        self.assertEqual(len(exact_payload), team_status.MAX_RESPONSE_BYTES)
        opener = _mock_opener(return_value=_mock_response(exact_payload))
        with patch.object(team_status, "build_opener", return_value=opener):
            self.assertEqual(
                github_get_all("https://api.github.com", "/repos/a/b/issues", TEST_TOKEN), []
            )

        oversized = (
            b'[{"t":"'
            + TEST_TOKEN.encode("utf-8")
            + b'","x":"'
            + (b"a" * (team_status.MAX_RESPONSE_BYTES + 1))
            + b'"}]'
        )
        opener = _mock_opener(return_value=_mock_response(oversized))
        with patch.object(team_status, "build_opener", return_value=opener):
            with self.assertRaises(RuntimeError) as ctx:
                github_get_all("https://api.github.com", "/repos/a/b/issues", TEST_TOKEN)
        self.assertIn("maximum allowed size", str(ctx.exception).lower())
        self.assertNotIn(TEST_TOKEN, str(ctx.exception))



if __name__ == "__main__":
    unittest.main()
