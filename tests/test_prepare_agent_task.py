"""Unit tests for prepare_agent_task (100% mocked, zero network)."""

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

import prepare_agent_task as pat

TEST_TOKEN = "sentinel-test-token-value"


def _mock_response(raw_bytes: bytes) -> MagicMock:
    response = MagicMock()
    response.__enter__.return_value = response
    response.__exit__.return_value = False
    response.read.side_effect = io.BytesIO(raw_bytes).read
    return response


def _mock_opener(side_effect=None, return_value=None) -> MagicMock:
    opener = MagicMock()
    if side_effect is not None:
        opener.open.side_effect = side_effect
    else:
        opener.open.return_value = return_value
    return opener


def _valid_issue_payload() -> dict:
    return {
        "number": 12,
        "title": "Add workflow runbook",
        "html_url": "https://github.com/owner/repo/issues/12",
        "state": "open",
        "body": (
            "### Goal\n\nDocument workflow.\n\n"
            "### Primary agent\n\nGoogle Antigravity\n\n"
            "### Context and references\n\nRead AGENTS.md first.\n\n"
            "### Scope\n\ndocs/multi-agent-workflow.md\n\n"
            "### Out of scope\n\nDo not modify unrelated files.\n\n"
            "### Acceptance criteria\n\nRunbook exists.\n\n"
            "### Validation\n\npython3 scripts/validate_repo.py\n\n"
            "### Risk\n\nLow\n"
        ),
    }


class PrepareAgentTaskTests(unittest.TestCase):
    def test_fetch_issue_returns_valid_dict(self):
        payload = {"number": 42, "title": "Valid issue"}
        opener = _mock_opener(return_value=_mock_response(json.dumps(payload).encode("utf-8")))
        with patch.object(pat, "build_opener", return_value=opener) as mock_build_opener:
            result = pat.fetch_issue("https://api.github.com", "owner/repo", 42, TEST_TOKEN)
        self.assertEqual(result, payload)
        mock_build_opener.assert_called_once()
        self.assertIsInstance(mock_build_opener.call_args.args[0], pat._SafeRedirectHandler)
        opener.open.assert_called_once()
        request = opener.open.call_args.args[0]
        self.assertEqual(request.full_url, "https://api.github.com/repos/owner/repo/issues/42")

    def test_fetch_issue_allows_legitimate_dotted_repository_names(self):
        payload = {"number": 1, "title": "Dot repo"}
        for repo in ("owner/.github", "owner/foo.bar", "my.org/my.repo"):
            with self.subTest(repository=repo):
                opener = _mock_opener(return_value=_mock_response(json.dumps(payload).encode("utf-8")))
                with patch.object(pat, "build_opener", return_value=opener):
                    result = pat.fetch_issue("https://api.github.com", repo, 1, TEST_TOKEN)
                self.assertEqual(result, payload)

    def test_fetch_issue_rejects_invalid_api_urls_without_calling_opener(self):
        bad_urls = (
            "",
            "http://api.github.com",
            "file:///etc/passwd",
            "https://user:pass@api.github.com",
            "https://user@api.github.com",
            "https://@api.github.com",
            "https://api.github.com?foo=bar",
            "https://api.github.com?",
            "https://api.github.com#frag",
            "https://api.github.com#",
            "https://api.github.com/with space",
            "https://api.github.com/\nnewline",
            "https://api.github.com\\evil",
            "https://api.github.com:notaport",
            "https://",
        )
        for bad_url in bad_urls:
            with self.subTest(api_url=bad_url):
                with patch.object(pat, "build_opener") as mock_build_opener:
                    with self.assertRaises(RuntimeError) as ctx:
                        pat.fetch_issue(bad_url, "owner/repo", 1, TEST_TOKEN)
                mock_build_opener.assert_not_called()
                self.assertNotIn(TEST_TOKEN, str(ctx.exception))

    def test_fetch_issue_rejects_invalid_and_dot_segment_repositories(self):
        bad_repos = (
            "",
            "owner",
            "a/b/c",
            "/",
            "owner/repo?x=1",
            "owner/repo#frag",
            ".",
            "..",
            "../..",
            "../evil",
            "owner/..",
            "owner/.",
            "./repo",
        )
        for bad_repo in bad_repos:
            with self.subTest(repository=bad_repo):
                with patch.object(pat, "build_opener") as mock_build_opener:
                    with self.assertRaises(RuntimeError):
                        pat.fetch_issue("https://api.github.com", bad_repo, 1, TEST_TOKEN)
                mock_build_opener.assert_not_called()

    def test_fetch_issue_rejects_non_positive_and_bool_issue_number(self):
        for bad_number in (0, -1, True, False):
            with self.subTest(issue_number=bad_number):
                with patch.object(pat, "build_opener") as mock_build_opener:
                    with self.assertRaises(RuntimeError):
                        pat.fetch_issue("https://api.github.com", "owner/repo", bad_number, TEST_TOKEN)
                mock_build_opener.assert_not_called()

    def test_redirect_handler_allows_same_origin_https_within_hop_limit(self):
        handler = pat._SafeRedirectHandler("api.github.com")
        req = Request("https://api.github.com/repos/owner/repo/issues/1")
        for hop in range(pat.MAX_REDIRECTS):
            redirected = handler.redirect_request(
                req,
                io.BytesIO(b""),
                302,
                "Found",
                {},
                f"https://api.github.com/repos/owner/repo/issues/{hop + 2}",
            )
            self.assertEqual(
                redirected.full_url,
                f"https://api.github.com/repos/owner/repo/issues/{hop + 2}",
            )
        with self.assertRaises(HTTPError):
            handler.redirect_request(
                req,
                io.BytesIO(b""),
                302,
                "Found",
                {},
                "https://api.github.com/repos/owner/repo/issues/99",
            )

    def test_redirect_handler_rejects_unsafe_redirect_targets(self):
        req = Request("https://api.github.com/repos/owner/repo/issues/1")
        bad_targets = (
            "http://api.github.com/repos/owner/repo/issues/2",
            "https://evil.example/repos/owner/repo/issues/2",
            "https://api.github.com:8443/repos/owner/repo/issues/2",
            "https://user:pass@api.github.com/repos/owner/repo/issues/2",
            "https://@api.github.com/repos/owner/repo/issues/2",
            "https://api.github.com/repos/owner/repo/issues/2#frag",
            "https://api.github.com/repos\\evil",
            "https://api.github.com/with space",
            "https://api.github.com/\nnewline",
            "https://api.github.com:invalid/path",
            "file:///etc/passwd",
        )
        for target in bad_targets:
            with self.subTest(target=target):
                handler = pat._SafeRedirectHandler("api.github.com")
                with self.assertRaises(HTTPError):
                    handler.redirect_request(req, io.BytesIO(b""), 302, "Found", {}, target)

    def test_fetch_issue_handles_http_error_without_leaking_token(self):
        error = HTTPError(
            "https://api.github.com/repos/owner/repo/issues/7",
            404,
            f"Not Found {TEST_TOKEN}",
            hdrs=None,
            fp=io.BytesIO(TEST_TOKEN.encode("utf-8")),
        )
        try:
            opener = _mock_opener(side_effect=error)
            with patch.object(pat, "build_opener", return_value=opener):
                with self.assertRaises(RuntimeError) as ctx:
                    pat.fetch_issue("https://api.github.com", "owner/repo", 7, TEST_TOKEN)
        finally:
            error.close()
        self.assertIn("HTTP 404", str(ctx.exception))
        self.assertNotIn(TEST_TOKEN, str(ctx.exception))

    def test_fetch_issue_handles_network_timeout_oserror_and_http_exceptions(self):
        exceptions = (
            URLError(f"failed with {TEST_TOKEN}"),
            TimeoutError(f"timed out {TEST_TOKEN}"),
            ConnectionResetError(f"reset {TEST_TOKEN}"),
            http.client.IncompleteRead(TEST_TOKEN.encode("utf-8"), 100),
            ValueError(f"bad header {TEST_TOKEN}"),
        )
        for exc in exceptions:
            with self.subTest(exception=type(exc).__name__):
                opener = _mock_opener(side_effect=exc)
                with patch.object(pat, "build_opener", return_value=opener):
                    with self.assertRaises(RuntimeError) as ctx:
                        pat.fetch_issue("https://api.github.com", "owner/repo", 5, TEST_TOKEN)
                self.assertNotIn(TEST_TOKEN, str(ctx.exception))

    def test_fetch_issue_rejects_invalid_utf8_invalid_json_empty_body_and_non_dict(self):
        cases = (
            b"\xff\xfe",
            b"{not-json",
            b"",
            b"[]",
            b'"string"',
            b"123",
            b"null",
        )
        for raw in cases:
            with self.subTest(raw=raw):
                opener = _mock_opener(return_value=_mock_response(raw))
                with patch.object(pat, "build_opener", return_value=opener):
                    with self.assertRaises(RuntimeError) as ctx:
                        pat.fetch_issue("https://api.github.com", "owner/repo", 5, TEST_TOKEN)
                self.assertNotIn(TEST_TOKEN, str(ctx.exception))

    def test_main_exit_code_0_on_success_and_when_api_url_unset(self):
        for include_api_url in (True, False):
            with self.subTest(include_api_url=include_api_url):
                env = {
                    "GITHUB_REPOSITORY": "owner/repo",
                    "GITHUB_TOKEN": TEST_TOKEN,
                    "TASK_ISSUE_NUMBER": "12",
                    "TASK_BASE_REF": "main",
                }
                if include_api_url:
                    env["GITHUB_API_URL"] = "https://api.github.com"
                stdout = io.StringIO()
                stderr = io.StringIO()
                with patch.dict(os.environ, env, clear=True):
                    with patch.object(pat, "fetch_issue", return_value=_valid_issue_payload()):
                        with patch.object(sys, "stdout", stdout), patch.object(sys, "stderr", stderr):
                            code = pat.main()
                self.assertEqual(code, 0)
                self.assertIn("Add workflow runbook", stdout.getvalue())
                self.assertEqual(stderr.getvalue(), "")

    def test_main_exit_code_1_on_runtime_error_and_build_task_packet_value_error(self):
        env = {
            "GITHUB_REPOSITORY": "owner/repo",
            "GITHUB_TOKEN": TEST_TOKEN,
            "GITHUB_API_URL": "https://api.github.com",
            "TASK_ISSUE_NUMBER": "12",
        }
        stderr = io.StringIO()
        with patch.dict(os.environ, env, clear=True):
            with patch.object(pat, "fetch_issue", side_effect=RuntimeError("boom")):
                with patch.object(sys, "stderr", stderr):
                    code = pat.main()
        self.assertEqual(code, 1)
        self.assertIn("boom", stderr.getvalue())

        stderr = io.StringIO()
        with patch.dict(os.environ, env, clear=True):
            with patch.object(pat, "fetch_issue", return_value={"number": 12, "state": "closed"}):
                with patch.object(sys, "stderr", stderr):
                    code = pat.main()
        self.assertEqual(code, 1)
        self.assertIn("Task packet not generated", stderr.getvalue())

    def test_main_exit_code_2_on_invalid_env_inputs(self):
        cases = (
            {
                "GITHUB_REPOSITORY": "owner/repo",
                "GITHUB_TOKEN": TEST_TOKEN,
                "GITHUB_API_URL": "https://api.github.com",
                "TASK_ISSUE_NUMBER": "²",
            },
            {
                "GITHUB_REPOSITORY": "owner/repo",
                "GITHUB_TOKEN": TEST_TOKEN,
                "GITHUB_API_URL": "https://api.github.com",
                "TASK_ISSUE_NUMBER": "0",
            },
            {
                "GITHUB_REPOSITORY": "owner/repo",
                "GITHUB_TOKEN": TEST_TOKEN,
                "GITHUB_API_URL": "https://api.github.com",
                "TASK_ISSUE_NUMBER": "9" * 4500,
            },
            {
                "GITHUB_REPOSITORY": "owner/repo",
                "GITHUB_TOKEN": TEST_TOKEN,
                "GITHUB_API_URL": "",
                "TASK_ISSUE_NUMBER": "1",
            },
            {
                "GITHUB_REPOSITORY": "owner/repo",
                "GITHUB_TOKEN": TEST_TOKEN,
                "GITHUB_API_URL": "http://api.github.com",
                "TASK_ISSUE_NUMBER": "1",
            },
            {
                "GITHUB_REPOSITORY": "owner/repo",
                "GITHUB_TOKEN": TEST_TOKEN,
                "GITHUB_API_URL": "https://api.github.com?x=1",
                "TASK_ISSUE_NUMBER": "1",
            },
            {
                "GITHUB_REPOSITORY": "owner/repo",
                "GITHUB_TOKEN": TEST_TOKEN,
                "GITHUB_API_URL": "https://api.github.com\\evil",
                "TASK_ISSUE_NUMBER": "1",
            },
            {
                "GITHUB_REPOSITORY": "bad/repo/extra",
                "GITHUB_TOKEN": TEST_TOKEN,
                "GITHUB_API_URL": "https://api.github.com",
                "TASK_ISSUE_NUMBER": "1",
            },
            {
                "GITHUB_REPOSITORY": "../evil",
                "GITHUB_TOKEN": TEST_TOKEN,
                "GITHUB_API_URL": "https://api.github.com",
                "TASK_ISSUE_NUMBER": "1",
            },
            {
                "GITHUB_REPOSITORY": "owner/..",
                "GITHUB_TOKEN": TEST_TOKEN,
                "GITHUB_API_URL": "https://api.github.com",
                "TASK_ISSUE_NUMBER": "1",
            },
            {
                "GITHUB_REPOSITORY": "./repo",
                "GITHUB_TOKEN": TEST_TOKEN,
                "GITHUB_API_URL": "https://api.github.com",
                "TASK_ISSUE_NUMBER": "1",
            },
            {
                "GITHUB_REPOSITORY": "owner/repo",
                "GITHUB_TOKEN": "",
                "GITHUB_API_URL": "https://api.github.com",
                "TASK_ISSUE_NUMBER": "1",
            },
        )
        for env in cases:
            with self.subTest(env=env):
                stderr = io.StringIO()
                with patch.dict(os.environ, env, clear=True):
                    with patch.object(pat, "build_opener") as mock_build_opener:
                        with patch.object(sys, "stderr", stderr):
                            code = pat.main()
                self.assertEqual(code, 2)
                mock_build_opener.assert_not_called()

    def test_main_rejects_invalid_base_ref_before_fetch_issue(self):
        for bad_ref in ("-main", ".hidden", "a//b", "main@{1}", "branch.lock", "main.", "../main"):
            with self.subTest(base_ref=bad_ref):
                env = {
                    "GITHUB_REPOSITORY": "owner/repo",
                    "GITHUB_TOKEN": TEST_TOKEN,
                    "GITHUB_API_URL": "https://api.github.com",
                    "TASK_ISSUE_NUMBER": "12",
                    "TASK_BASE_REF": bad_ref,
                }
                stderr = io.StringIO()
                with patch.dict(os.environ, env, clear=True):
                    with patch.object(pat, "fetch_issue") as mock_fetch:
                        with patch.object(sys, "stderr", stderr):
                            code = pat.main()
                self.assertEqual(code, 2)
                mock_fetch.assert_not_called()
                self.assertIn("Invalid base branch name", stderr.getvalue())

    def test_read_bounded_enforces_limit_and_fetch_issue_caps_response(self):
        with self.assertRaises(ValueError):
            pat._read_bounded(io.BytesIO(b"abc"), max_bytes=-1)

        self.assertEqual(pat._read_bounded(io.BytesIO(b"abcde"), max_bytes=5), b"abcde")
        with self.assertRaises(RuntimeError) as ctx:
            pat._read_bounded(io.BytesIO(b"abcdef"), max_bytes=5)
        self.assertIn("maximum allowed size", str(ctx.exception).lower())

        multi_chunk = b"x" * (65536 * 2 + 17)
        self.assertEqual(pat._read_bounded(io.BytesIO(multi_chunk), max_bytes=len(multi_chunk)), multi_chunk)
        with self.assertRaises(RuntimeError) as ctx:
            pat._read_bounded(io.BytesIO(multi_chunk + b"!"), max_bytes=len(multi_chunk))
        self.assertIn("maximum allowed size", str(ctx.exception).lower())

        exact_payload = b"{" + b" " * (pat.MAX_RESPONSE_BYTES - 2) + b"}"
        self.assertEqual(len(exact_payload), pat.MAX_RESPONSE_BYTES)
        opener = _mock_opener(return_value=_mock_response(exact_payload))
        with patch.object(pat, "build_opener", return_value=opener):
            self.assertEqual(
                pat.fetch_issue("https://api.github.com", "owner/repo", 1, TEST_TOKEN), {}
            )

        oversized = (
            b'{"t":"'
            + TEST_TOKEN.encode("utf-8")
            + b'","x":"'
            + (b"a" * (pat.MAX_RESPONSE_BYTES + 1))
            + b'"}'
        )
        opener = _mock_opener(return_value=_mock_response(oversized))
        with patch.object(pat, "build_opener", return_value=opener):
            with self.assertRaises(RuntimeError) as ctx:
                pat.fetch_issue("https://api.github.com", "owner/repo", 1, TEST_TOKEN)
        self.assertIn("maximum allowed size", str(ctx.exception).lower())
        self.assertNotIn(TEST_TOKEN, str(ctx.exception))



if __name__ == "__main__":
    unittest.main()
