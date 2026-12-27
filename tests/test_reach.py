"""Offline unit tests for skills/fabcrash/scripts/reach.py."""

from __future__ import annotations

import io
import json
import sys
import unittest
import urllib.error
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
    def __init__(self, body: bytes | None = None, exc: Exception | None = None) -> None:
        self._body = body
        self._exc = exc

    def open(self, req, timeout: int = 10):
        if self._exc is not None:
            raise self._exc
        return _FakeResponse(self._body or b"")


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

    def test_github_issues_and_read_with_max_chars(self) -> None:
        issues_body = json.dumps({
            "items": [{
                "number": 42,
                "title": "Crash on startup",
                "state": "closed",
                "comments": 5,
                "updated_at": "2025-02-01T00:00:00Z",
                "html_url": "https://github.com/owner/repo/issues/42",
            }]
        }).encode("utf-8")
        with mock.patch("urllib.request.build_opener", return_value=_FakeOpener(body=issues_body)):
            rc, data = self._run_json(["github", "issues", "owner/repo", "MixinApplyError"])
        self.assertEqual(rc, 0)
        self.assertEqual(data["items"][0]["number"], 42)
        self.assertFalse(data["items"][0]["is_pr"])

        big_text = ("A" * 5000).encode("utf-8")
        with mock.patch("urllib.request.build_opener", return_value=_FakeOpener(body=big_text)):
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = reach.main(["--max-chars", "600", "github", "read", "owner/repo", "fabric.mod.json"])
        self.assertEqual(rc, 0)
        raw = buf.getvalue().strip()
        self.assertLessEqual(len(raw), 600)
        parsed = json.loads(raw)
        self.assertTrue(parsed["meta"].get("truncated"))

    def test_error_codes_and_bad_input(self) -> None:
        rc, data = self._run_json(["github", "read", "owner/repo", "../secret.txt"])
        self.assertEqual(rc, 1)
        self.assertFalse(data["ok"])
        self.assertEqual(data["error"]["code"], "BAD_INPUT")

        err_404 = urllib.error.HTTPError("https://api.modrinth.com/v2/x", 404, "Not Found", {}, None)
        with mock.patch("urllib.request.build_opener", return_value=_FakeOpener(exc=err_404)):
            rc, data = self._run_json(["modrinth", "versions", "missing-mod"])
        self.assertEqual(rc, 1)
        self.assertEqual(data["error"]["code"], "NOT_FOUND")

        err_429 = urllib.error.HTTPError("https://api.github.com/search/issues", 429, "Too Many", {}, None)
        with mock.patch("urllib.request.build_opener", return_value=_FakeOpener(exc=err_429)):
            rc, data = self._run_json(["github", "issues", "owner/repo", "crash"])
        self.assertEqual(rc, 1)
        self.assertEqual(data["error"]["code"], "RATE_LIMITED")

        with mock.patch("urllib.request.build_opener", return_value=_FakeOpener(exc=TimeoutError("timed out"))):
            rc, data = self._run_json(["doctor"])
        self.assertEqual(rc, 1)
        self.assertFalse(data["ok"])
        self.assertTrue(all(it["error_code"] == "TIMEOUT" for it in data["items"]))

    def test_doctor_ok(self) -> None:
        with mock.patch("urllib.request.build_opener", return_value=_FakeOpener(body=b"{}")):
            rc, data = self._run_json(["doctor"])
        self.assertEqual(rc, 0)
        self.assertTrue(data["ok"])
        self.assertEqual(len(data["items"]), 2)


if __name__ == "__main__":
    unittest.main()
