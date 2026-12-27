"""Offline unit tests for skills/fabcrash/scripts/reach.py."""

from __future__ import annotations

import io
import json
import sys
import unittest
import urllib.error
import urllib.parse
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "skills" / "fabcrash" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import reach  # noqa: E402


class _FakeResponse:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def read(self, n: int = -1) -> bytes:
        return self._body if n < 0 else self._body[:n]

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *_args) -> bool:
        return False


class _FakeOpener:
    def __init__(self, body: bytes | None = None, exc: Exception | None = None, handler=None) -> None:
        self._body = body
        self._exc = exc
        self._handler = handler

    def open(self, req, timeout: int = 10):
        if self._handler is not None:
            return self._handler(req, timeout)
        if self._exc is not None:
            raise self._exc
        return _FakeResponse(self._body or b"")


def _http_error(url: str, code: int, reason: str, body: dict | str | None = None) -> urllib.error.HTTPError:
    fp = None
    if body is not None:
        raw = json.dumps(body).encode("utf-8") if isinstance(body, dict) else body.encode("utf-8")
        fp = io.BytesIO(raw)
    return urllib.error.HTTPError(url, code, reason, {}, fp)


class TestReach(unittest.TestCase):
    def _run_json(self, argv: list[str]) -> tuple[int, dict]:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = reach.main(argv)
        return rc, json.loads(buf.getvalue())

    def test_validate_url_allowlist(self) -> None:
        self.assertEqual(reach._validate_url("https://api.modrinth.com/v2/search"), "https://api.modrinth.com/v2/search")
        self.assertEqual(reach._validate_url("https://api.github.com/rate_limit"), "https://api.github.com/rate_limit")
        self.assertEqual(
            reach._validate_url("https://raw.githubusercontent.com/a/b/main/README.md"),
            "https://raw.githubusercontent.com/a/b/main/README.md",
        )
        with self.assertRaises(reach.ReachError) as ctx_http:
            reach._validate_url("http://api.modrinth.com/v2/search")
        self.assertEqual(ctx_http.exception.code, "BAD_INPUT")
        with self.assertRaises(reach.ReachError) as ctx_host:
            reach._validate_url("https://evil.example.com/payload")
        self.assertEqual(ctx_host.exception.code, "BAD_INPUT")

    def test_modrinth_search_and_versions(self) -> None:
        search_body = json.dumps({
            "hits": [{
                "slug": "sodium",
                "title": "Sodium",
                "project_type": "mod",
                "description": "Rendering engine",
                "latest_version": "0.6.0",
                "downloads": 1000,
            }]
        }).encode("utf-8")
        with mock.patch("urllib.request.build_opener", return_value=_FakeOpener(body=search_body)):
            rc, data = self._run_json(["modrinth", "search", "sodium", "--mc", "1.21.1"])
        self.assertEqual(rc, 0)
        self.assertTrue(data["ok"])
        self.assertEqual(data["channel"], "modrinth")
        self.assertEqual(data["action"], "search")
        self.assertTrue(data["meta"]["untrusted"])
        self.assertEqual(data["items"][0]["slug"], "sodium")

        versions_body = json.dumps([
            {
                "id": "v1",
                "version_number": "0.6.0-beta.1",
                "version_type": "beta",
                "game_versions": ["1.21.1"],
                "loaders": ["fabric"],
                "date_published": "2025-01-01",
                "dependencies": [],
                "changelog": "beta",
            },
            {
                "id": "v2",
                "version_number": "0.6.0",
                "version_type": "release",
                "game_versions": ["1.21.1"],
                "loaders": ["fabric"],
                "date_published": "2025-01-02",
                "dependencies": [{"project_id": "abc", "dependency_type": "required"}],
                "changelog": "stable release",
            },
        ]).encode("utf-8")
        with mock.patch("urllib.request.build_opener", return_value=_FakeOpener(body=versions_body)):
            rc, data = self._run_json(["modrinth", "versions", "sodium", "--mc", "1.21.1", "--channel", "release"])
        self.assertEqual(rc, 0)
        self.assertEqual(len(data["items"]), 1)
        self.assertEqual(data["items"][0]["version_number"], "0.6.0")

    def test_github_issues_combines_issues_and_prs_sorted_with_state_and_limit(self) -> None:
        seen_queries: list[str] = []

        def handler(req, _timeout):
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(req.full_url).query)
            q = qs["q"][0]
            seen_queries.append(q)
            if "is:issue" in q:
                return _FakeResponse(json.dumps({
                    "items": [
                        {
                            "number": 10,
                            "title": "Older issue",
                            "state": "closed",
                            "comments": 2,
                            "updated_at": "2025-02-01T00:00:00Z",
                            "html_url": "https://github.com/owner/repo/issues/10",
                        },
                        {
                            "number": 11,
                            "title": "Newest issue",
                            "state": "closed",
                            "comments": 1,
                            "updated_at": "2025-03-01T00:00:00Z",
                            "html_url": "https://github.com/owner/repo/issues/11",
                        },
                    ]
                }).encode("utf-8"))
            return _FakeResponse(json.dumps({
                "items": [
                    {
                        "number": 20,
                        "title": "Middle PR",
                        "state": "closed",
                        "pull_request": {"url": "https://api.github.com/repos/owner/repo/pulls/20"},
                        "comments": 3,
                        "updated_at": "2025-02-15T00:00:00Z",
                        "html_url": "https://github.com/owner/repo/pull/20",
                    }
                ]
            }).encode("utf-8"))

        with mock.patch("urllib.request.build_opener", return_value=_FakeOpener(handler=handler)):
            rc, data = self._run_json([
                "github", "issues", "owner/repo", "MixinApplyError", "--state", "closed", "--limit", "2"
            ])
        self.assertEqual(rc, 0)
        self.assertTrue(data["ok"])
        self.assertEqual(len(seen_queries), 2)
        self.assertTrue(any("is:issue" in q and "is:closed" in q for q in seen_queries))
        self.assertTrue(any("is:pull-request" in q and "is:closed" in q for q in seen_queries))
        self.assertEqual([it["number"] for it in data["items"]], [11, 20])
        self.assertFalse(data["items"][0]["is_pr"])
        self.assertTrue(data["items"][1]["is_pr"])
        self.assertNotIn("partial_errors", data["meta"])

    def test_github_issues_partial_failure_keeps_results(self) -> None:
        def handler(req, _timeout):
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(req.full_url).query)
            q = qs["q"][0]
            if "is:issue" in q:
                return _FakeResponse(json.dumps({
                    "items": [{
                        "number": 7,
                        "title": "Surviving issue",
                        "state": "open",
                        "comments": 0,
                        "updated_at": "2025-02-10T00:00:00Z",
                        "html_url": "https://github.com/owner/repo/issues/7",
                    }]
                }).encode("utf-8"))
            raise _http_error(
                req.full_url,
                403,
                "Forbidden",
                {"message": "API rate limit exceeded for 1.2.3.4"},
            )

        with mock.patch("urllib.request.build_opener", return_value=_FakeOpener(handler=handler)):
            rc, data = self._run_json(["github", "issues", "owner/repo", "crash"])
        self.assertEqual(rc, 0)
        self.assertTrue(data["ok"])
        self.assertEqual([it["number"] for it in data["items"]], [7])
        self.assertEqual(len(data["meta"]["partial_errors"]), 1)
        pe = data["meta"]["partial_errors"][0]
        self.assertEqual(pe["qualifier"], "is:pull-request")
        self.assertEqual(pe["code"], "RATE_LIMITED")
        self.assertIn("API rate limit exceeded", pe["message"])
        self.assertIn("fallback", data["meta"])

    def test_github_read_uses_default_branch_and_explicit_ref(self) -> None:
        seen_urls: list[str] = []

        def handler(req, _timeout):
            seen_urls.append(req.full_url)
            if req.full_url == "https://api.github.com/repos/CaffeineMC/sodium":
                return _FakeResponse(json.dumps({"default_branch": "dev"}).encode("utf-8"))
            if req.full_url == "https://raw.githubusercontent.com/CaffeineMC/sodium/dev/gradle.properties":
                return _FakeResponse(b"mod_version=0.6.0\n")
            if req.full_url == "https://raw.githubusercontent.com/CaffeineMC/sodium/custom/gradle.properties":
                return _FakeResponse(b"mod_version=0.5.0\n")
            raise _http_error(req.full_url, 404, "Not Found")

        with mock.patch("urllib.request.build_opener", return_value=_FakeOpener(handler=handler)):
            rc, data = self._run_json(["github", "read", "CaffeineMC/sodium", "gradle.properties"])
        self.assertEqual(rc, 0)
        self.assertEqual(data["items"][0]["ref"], "dev")
        self.assertEqual(data["meta"]["ref_source"], "default_branch")
        self.assertIn("mod_version=0.6.0", data["items"][0]["content"])

        with mock.patch("urllib.request.build_opener", return_value=_FakeOpener(handler=handler)):
            rc, data = self._run_json(["github", "read", "CaffeineMC/sodium", "gradle.properties", "--ref", "custom"])
        self.assertEqual(rc, 0)
        self.assertEqual(data["items"][0]["ref"], "custom")
        self.assertEqual(data["meta"]["ref_source"], "explicit")
        self.assertIn("mod_version=0.5.0", data["items"][0]["content"])

    def test_github_read_max_chars_and_non_ascii_safe(self) -> None:
        big_text = ("测试—" + ("A" * 5000)).encode("utf-8")
        with mock.patch("urllib.request.build_opener", return_value=_FakeOpener(body=big_text)):
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = reach.main(["--max-chars", "600", "github", "read", "owner/repo", "fabric.mod.json", "--ref", "main"])
        self.assertEqual(rc, 0)
        raw = buf.getvalue().strip()
        self.assertLessEqual(len(raw), 600)
        self.assertTrue(raw.isascii())
        parsed = json.loads(raw)
        self.assertTrue(parsed["meta"].get("truncated"))

    def test_error_codes_422_rate_limit_and_fallback(self) -> None:
        rc, data = self._run_json(["github", "read", "owner/repo", "../secret.txt"])
        self.assertEqual(rc, 1)
        self.assertFalse(data["ok"])
        self.assertEqual(data["error"]["code"], "BAD_INPUT")

        err_404 = _http_error("https://api.modrinth.com/v2/x", 404, "Not Found", {"message": "Not found"})
        with mock.patch("urllib.request.build_opener", return_value=_FakeOpener(exc=err_404)):
            rc, data = self._run_json(["modrinth", "versions", "missing-mod"])
        self.assertEqual(rc, 1)
        self.assertEqual(data["error"]["code"], "NOT_FOUND")
        self.assertIn("fallback", data["error"])

        err_422 = _http_error(
            "https://api.github.com/search/issues",
            422,
            "Unprocessable Entity",
            {"message": "Validation Failed", "errors": [{"message": "Query must include 'is:issue' or 'is:pull-request'"}]},
        )
        with mock.patch("urllib.request.build_opener", return_value=_FakeOpener(exc=err_422)):
            rc, data = self._run_json(["github", "issues", "owner/repo", "crash"])
        self.assertEqual(rc, 1)
        self.assertEqual(data["error"]["code"], "INVALID_QUERY")
        self.assertIn("Validation Failed", data["error"]["message"])
        self.assertIn("is:issue", data["error"]["message"])

        err_429 = _http_error(
            "https://api.github.com/search/issues",
            429,
            "Too Many",
            {"message": "Secondary rate limit exceeded"},
        )
        with mock.patch("urllib.request.build_opener", return_value=_FakeOpener(exc=err_429)):
            rc, data = self._run_json(["github", "issues", "owner/repo", "crash"])
        self.assertEqual(rc, 1)
        self.assertEqual(data["error"]["code"], "RATE_LIMITED")
        self.assertIn("Secondary rate limit exceeded", data["error"]["message"])
        self.assertIn("fallback", data["error"])
        self.assertIn("fallback", data["meta"])

        with mock.patch("urllib.request.build_opener", return_value=_FakeOpener(exc=TimeoutError("timed out"))):
            rc, data = self._run_json(["doctor"])
        self.assertEqual(rc, 1)
        self.assertFalse(data["ok"])
        self.assertIn("fallback", data["meta"])
        self.assertTrue(all(it["error_code"] == "TIMEOUT" for it in data["items"]))

    def test_doctor_ok(self) -> None:
        with mock.patch("urllib.request.build_opener", return_value=_FakeOpener(body=b"{}")):
            rc, data = self._run_json(["doctor"])
        self.assertEqual(rc, 0)
        self.assertTrue(data["ok"])
        self.assertEqual(len(data["items"]), 2)


if __name__ == "__main__":
    unittest.main()
