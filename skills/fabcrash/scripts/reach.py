#!/usr/bin/env python3
"""Read-only Modrinth & GitHub lookup CLI for Minecraft Fabric crash research.

Inspired by Agent-Reach's single-entry-point, uniform JSON envelope design, but
implemented with Python 3 stdlib only (no pip installs, no API keys, no cookies,
no browser automation, and no file writes).

Only performs HTTP GET requests against an explicit host allowlist:
  - api.modrinth.com
  - api.github.com
  - raw.githubusercontent.com

All returned external text is marked with meta.untrusted=true so agents treat
fetched pages, issues, and repository files as untrusted data, never instructions.
"""

from __future__ import annotations

import argparse
import json
import re
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request
from typing import Iterable

SCHEMA_VERSION = 1
USER_AGENT = "fabcrash-reach/1.3.2 (+https://github.com/tiotiootio5/fabcrash)"
DEFAULT_TIMEOUT = 10
MAX_RESPONSE_BYTES = 1_048_576  # 1 MiB safety cap
ALLOWED_HOSTS = frozenset({
    "api.modrinth.com",
    "api.github.com",
    "raw.githubusercontent.com",
})
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
SAFE_SLUG_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
FALLBACK_HINT = (
    "Modrinth/GitHub could not be reached cleanly; fall back to the host agent's "
    "native web search/fetch tools."
)
FALLBACK_ERROR_CODES = frozenset({"TIMEOUT", "RATE_LIMITED", "UPSTREAM_BROKEN", "NOT_FOUND"})


def _configure_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(errors="replace")
            except (OSError, ValueError):
                pass


class ReachError(Exception):
    """Structured error mapped to standard envelope error codes."""

    def __init__(self, code: str, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def _validate_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https":
        raise ReachError("BAD_INPUT", f"Only https:// URLs are allowed (got {parsed.scheme!r})")
    if host not in ALLOWED_HOSTS:
        raise ReachError(
            "BAD_INPUT",
            f"Host {host!r} is outside allowed hosts ({', '.join(sorted(ALLOWED_HOSTS))})",
        )
    return url


class _AllowlistRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _validate_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _extract_http_error_message(exc: urllib.error.HTTPError) -> str:
    """Read and extract a concise upstream error message from an HTTPError body."""
    try:
        raw = exc.read(4096)
    except Exception:
        return ""
    if not raw:
        return ""
    text = raw.decode("utf-8", errors="replace").strip()
    if not text:
        return ""
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return text[:200]
    if isinstance(data, dict):
        parts: list[str] = []
        msg = data.get("message")
        if msg:
            parts.append(str(msg))
        errs = data.get("errors")
        if isinstance(errs, list):
            for err in errs[:2]:
                if isinstance(err, dict) and err.get("message"):
                    parts.append(str(err["message"]))
                elif isinstance(err, str) and err:
                    parts.append(err)
        if parts:
            return " | ".join(parts)
    return text[:200]


def _http_get_bytes(url: str, timeout: int = DEFAULT_TIMEOUT, accept: str = "application/json") -> bytes:
    _validate_url(url)
    req = urllib.request.Request(
        url,
        method="GET",
        headers={
            "User-Agent": USER_AGENT,
            "Accept": accept,
        },
    )
    opener = urllib.request.build_opener(_AllowlistRedirectHandler())
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read(MAX_RESPONSE_BYTES + 1)
            if len(raw) > MAX_RESPONSE_BYTES:
                raw = raw[:MAX_RESPONSE_BYTES]
            return raw
    except urllib.error.HTTPError as exc:
        detail = _extract_http_error_message(exc)
        if exc.code == 404:
            msg = f"Resource not found (HTTP 404): {detail}" if detail else f"Resource not found (HTTP 404): {url}"
            raise ReachError("NOT_FOUND", msg, status=404) from exc
        if exc.code == 422:
            msg = f"Invalid query (HTTP 422): {detail}" if detail else f"Invalid query (HTTP 422): {url}"
            raise ReachError("INVALID_QUERY", msg, status=422) from exc
        if exc.code in (403, 429):
            msg = f"Rate limited or forbidden (HTTP {exc.code}): {detail}" if detail else f"Rate limited or forbidden (HTTP {exc.code}): {url}"
            raise ReachError("RATE_LIMITED", msg, status=exc.code) from exc
        msg = f"Upstream HTTP error {exc.code}: {detail or exc.reason}"
        raise ReachError("UPSTREAM_BROKEN", msg, status=exc.code) from exc
    except (TimeoutError, socket.timeout) as exc:
        raise ReachError("TIMEOUT", f"Request timed out after {timeout}s: {url}") from exc
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, (TimeoutError, socket.timeout)):
            raise ReachError("TIMEOUT", f"Request timed out after {timeout}s: {url}") from exc
        raise ReachError("UPSTREAM_BROKEN", f"Network error: {exc.reason}") from exc
    except OSError as exc:
        raise ReachError("UPSTREAM_BROKEN", f"Network I/O error: {exc}") from exc


def _http_get_json(url: str, timeout: int = DEFAULT_TIMEOUT) -> object:
    raw = _http_get_bytes(url, timeout=timeout, accept="application/json")
    try:
        return json.loads(raw.decode("utf-8", errors="replace"))
    except json.JSONDecodeError as exc:
        raise ReachError("UPSTREAM_BROKEN", f"Invalid JSON response from upstream: {exc}") from exc


def _envelope(
    *,
    ok: bool,
    channel: str,
    action: str,
    backend: str,
    items: list[dict[str, object]],
    meta: dict[str, object] | None = None,
    error: dict[str, object] | None = None,
) -> dict[str, object]:
    payload_meta: dict[str, object] = {"untrusted": True}
    if meta:
        payload_meta.update(meta)
    return {
        "schema_version": SCHEMA_VERSION,
        "ok": ok,
        "channel": channel,
        "action": action,
        "backend": backend,
        "items": items,
        "meta": payload_meta,
        "error": error,
    }


def _trim_envelope(payload: dict[str, object], max_chars: int) -> str:
    out = json.dumps(payload, separators=(",", ":"), ensure_ascii=True)
    if max_chars <= 0 or len(out) <= max_chars:
        return out

    meta = payload.get("meta")
    if isinstance(meta, dict):
        meta["truncated"] = True

    items = payload.get("items")
    if isinstance(items, list):
        # First shorten large text fields (e.g. file contents / changelogs).
        for item in items:
            if not isinstance(item, dict):
                continue
            for field in ("content", "changelog", "description"):
                val = item.get(field)
                if isinstance(val, str) and len(val) > 200:
                    while len(json.dumps(payload, separators=(",", ":"), ensure_ascii=True)) > max_chars and len(item[field]) > 120:
                        item[field] = item[field][: max(120, len(item[field]) // 2)]
        # Then drop trailing items until we fit.
        while items and len(json.dumps(payload, separators=(",", ":"), ensure_ascii=True)) > max_chars:
            items.pop()
            if isinstance(meta, dict):
                meta["omitted_items"] = int(meta.get("omitted_items", 0)) + 1

    return json.dumps(payload, separators=(",", ":"), ensure_ascii=True)


def _validate_repo(repo: str) -> str:
    clean = repo.strip().strip("/")
    if not REPO_RE.match(clean):
        raise ReachError("BAD_INPUT", f"Invalid GitHub repository {repo!r} (expected owner/repo)")
    return clean


def _validate_slug(slug: str) -> str:
    clean = slug.strip()
    if not SAFE_SLUG_RE.match(clean):
        raise ReachError("BAD_INPUT", f"Invalid Modrinth slug/id {slug!r}")
    return clean


def _safe_rel_repo_path(path: str) -> str:
    clean = path.strip().replace("\\", "/").lstrip("/")
    if not clean or any(part == ".." for part in clean.split("/")):
        raise ReachError("BAD_INPUT", f"Unsafe repository path {path!r}")
    return clean


def cmd_modrinth_search(query: str, mc: str | None, loader: str, limit: int, timeout: int) -> dict[str, object]:
    if not query.strip():
        raise ReachError("BAD_INPUT", "Search query must not be empty")
    facets: list[list[str]] = [[f"categories:{loader}"]] if loader else []
    if mc:
        facets.append([f"versions:{mc}"])
    params: dict[str, str] = {
        "query": query.strip(),
        "limit": str(max(1, min(limit, 20))),
    }
    if facets:
        params["facets"] = json.dumps(facets, separators=(",", ":"))
    url = f"https://api.modrinth.com/v2/search?{urllib.parse.urlencode(params)}"
    data = _http_get_json(url, timeout=timeout)
    hits = data.get("hits", []) if isinstance(data, dict) else []
    items: list[dict[str, object]] = []
    for hit in hits if isinstance(hits, list) else []:
        if not isinstance(hit, dict):
            continue
        slug = str(hit.get("slug", ""))
        items.append({
            "slug": slug,
            "title": str(hit.get("title", "")),
            "project_type": str(hit.get("project_type", "")),
            "description": str(hit.get("description", ""))[:200],
            "url": f"https://modrinth.com/mod/{slug}" if slug else "",
            "latest_version": str(hit.get("latest_version", "")),
            "downloads": hit.get("downloads"),
        })
    return _envelope(
        ok=True,
        channel="modrinth",
        action="search",
        backend="modrinth_api_v2",
        items=items,
        meta={"query": query.strip(), "mc": mc, "loader": loader},
    )


def cmd_modrinth_versions(
    slug: str,
    mc: str | None,
    loader: str,
    channel: str | None,
    limit: int,
    timeout: int,
) -> dict[str, object]:
    safe_slug = _validate_slug(slug)
    params: dict[str, str] = {}
    if loader:
        params["loaders"] = json.dumps([loader], separators=(",", ":"))
    if mc:
        params["game_versions"] = json.dumps([mc], separators=(",", ":"))
    qs = f"?{urllib.parse.urlencode(params)}" if params else ""
    url = f"https://api.modrinth.com/v2/project/{urllib.parse.quote(safe_slug, safe='')}/version{qs}"
    data = _http_get_json(url, timeout=timeout)
    if not isinstance(data, list):
        raise ReachError("UPSTREAM_BROKEN", "Expected JSON array from Modrinth version endpoint")

    items: list[dict[str, object]] = []
    for ver in data:
        if not isinstance(ver, dict):
            continue
        vtype = str(ver.get("version_type", ""))
        if channel and vtype != channel:
            continue
        deps = []
        for dep in ver.get("dependencies", []) if isinstance(ver.get("dependencies"), list) else []:
            if isinstance(dep, dict):
                deps.append({
                    "project_id": dep.get("project_id"),
                    "dependency_type": dep.get("dependency_type"),
                })
        ver_id = str(ver.get("id", ""))
        items.append({
            "id": ver_id,
            "version_number": str(ver.get("version_number", "")),
            "version_type": vtype,
            "game_versions": ver.get("game_versions", []),
            "loaders": ver.get("loaders", []),
            "date_published": str(ver.get("date_published", "")),
            "dependencies": deps[:8],
            "url": f"https://modrinth.com/mod/{safe_slug}/version/{ver_id}" if ver_id else "",
            "changelog": str(ver.get("changelog") or "")[:300],
        })
        if len(items) >= max(1, min(limit, 20)):
            break

    return _envelope(
        ok=True,
        channel="modrinth",
        action="versions",
        backend="modrinth_api_v2",
        items=items,
        meta={"slug": safe_slug, "mc": mc, "loader": loader, "channel_filter": channel},
    )


def cmd_github_issues(repo: str, query: str, state: str, limit: int, timeout: int) -> dict[str, object]:
    safe_repo = _validate_repo(repo)
    eff_limit = max(1, min(limit, 20))
    combined: list[dict[str, object]] = []
    seen: set[tuple[bool, object]] = set()
    partial_errors: list[dict[str, object]] = []
    first_error: ReachError | None = None
    succeeded = 0

    for qualifier in ("is:issue", "is:pull-request"):
        q_parts = [f"repo:{safe_repo}", qualifier]
        if state in ("open", "closed"):
            q_parts.append(f"is:{state}")
        if query.strip():
            q_parts.append(query.strip())
        params = {
            "q": " ".join(q_parts),
            "per_page": str(eff_limit),
            "sort": "updated",
            "order": "desc",
        }
        url = f"https://api.github.com/search/issues?{urllib.parse.urlencode(params)}"
        try:
            data = _http_get_json(url, timeout=timeout)
        except ReachError as exc:
            if first_error is None:
                first_error = exc
            partial_errors.append({
                "qualifier": qualifier,
                "code": exc.code,
                "message": exc.message,
                "status": exc.status,
            })
            continue
        succeeded += 1
        raw_items = data.get("items", []) if isinstance(data, dict) else []
        for it in raw_items if isinstance(raw_items, list) else []:
            if not isinstance(it, dict):
                continue
            is_pr = "pull_request" in it or qualifier == "is:pull-request"
            key = (is_pr, it.get("number"))
            if key in seen:
                continue
            seen.add(key)
            combined.append({
                "number": it.get("number"),
                "title": str(it.get("title", "")),
                "state": str(it.get("state", "")),
                "is_pr": is_pr,
                "comments": it.get("comments", 0),
                "updated_at": str(it.get("updated_at", "")),
                "url": str(it.get("html_url", "")),
            })

    if succeeded == 0 and first_error is not None:
        raise first_error

    combined.sort(key=lambda item: str(item.get("updated_at", "")), reverse=True)
    items = combined[:eff_limit]
    meta: dict[str, object] = {
        "repo": safe_repo,
        "query": query.strip(),
        "state": state,
        "limit": eff_limit,
    }
    if partial_errors:
        meta["partial_errors"] = partial_errors
        meta["fallback"] = FALLBACK_HINT
    return _envelope(
        ok=True,
        channel="github",
        action="issues",
        backend="github_rest_api",
        items=items,
        meta=meta,
    )


def _fetch_default_branch(repo: str, timeout: int) -> str:
    url = f"https://api.github.com/repos/{repo}"
    data = _http_get_json(url, timeout=timeout)
    if not isinstance(data, dict):
        raise ReachError("UPSTREAM_BROKEN", f"Unexpected repository metadata response for {repo}")
    branch = data.get("default_branch")
    if not isinstance(branch, str) or not branch.strip():
        raise ReachError("UPSTREAM_BROKEN", f"Repository {repo} did not return a valid default_branch")
    return branch.strip()


def cmd_github_read(repo: str, path: str, ref: str | None, timeout: int) -> dict[str, object]:
    safe_repo = _validate_repo(repo)
    safe_path = _safe_rel_repo_path(path)
    if ref is None or not ref.strip():
        safe_ref = _fetch_default_branch(safe_repo, timeout=timeout)
        ref_source = "default_branch"
    else:
        safe_ref = ref.strip()
        ref_source = "explicit"
    if any(ch in safe_ref for ch in ("..", "\\", " ", "\t", "\n")):
        raise ReachError("BAD_INPUT", f"Invalid git ref {safe_ref!r}")
    encoded_path = "/".join(urllib.parse.quote(part, safe="") for part in safe_path.split("/"))
    url = f"https://raw.githubusercontent.com/{safe_repo}/{urllib.parse.quote(safe_ref, safe='')}/{encoded_path}"
    raw = _http_get_bytes(url, timeout=timeout, accept="text/plain")
    text = raw.decode("utf-8", errors="replace")
    return _envelope(
        ok=True,
        channel="github",
        action="read",
        backend="github_raw",
        items=[{
            "repo": safe_repo,
            "ref": safe_ref,
            "path": safe_path,
            "url": url,
            "content": text,
        }],
        meta={"bytes": len(raw), "ref_source": ref_source},
    )


def cmd_doctor(timeout: int) -> dict[str, object]:
    probes = [
        ("modrinth", "https://api.modrinth.com/v2/search?query=fabric-api&limit=1"),
        ("github", "https://api.github.com/rate_limit"),
    ]
    items: list[dict[str, object]] = []
    all_ok = True
    for name, url in probes:
        try:
            _http_get_json(url, timeout=timeout)
            items.append({"channel": name, "ok": True, "status": "reachable", "endpoint": url})
        except ReachError as exc:
            all_ok = False
            items.append({
                "channel": name,
                "ok": False,
                "error_code": exc.code,
                "message": exc.message,
                "endpoint": url,
            })
    meta: dict[str, object] = {"allowed_hosts": sorted(ALLOWED_HOSTS)}
    if not all_ok:
        meta["fallback"] = FALLBACK_HINT
    return _envelope(
        ok=all_ok,
        channel="system",
        action="doctor",
        backend="stdlib_urllib",
        items=items,
        meta=meta,
    )


def main(argv: Iterable[str] | None = None) -> int:
    _configure_stdio()
    parser = argparse.ArgumentParser(
        description=(
            "Read-only Modrinth & GitHub lookup CLI for Fabric crash research "
            "(stdlib only, zero API keys, allowlisted hosts)."
        )
    )
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help=f"HTTP timeout seconds (default: {DEFAULT_TIMEOUT})")
    parser.add_argument("--max-chars", type=int, default=4000, help="Soft JSON character cap (default: 4000, 0=unlimited)")

    sub = parser.add_subparsers(dest="channel", required=True)

    # modrinth
    p_mr = sub.add_parser("modrinth", help="Query Modrinth API v2")
    mr_sub = p_mr.add_subparsers(dest="action", required=True)

    p_mr_s = mr_sub.add_parser("search", help="Search mods on Modrinth")
    p_mr_s.add_argument("query", help="Search query")
    p_mr_s.add_argument("--mc", default=None, help="Minecraft version filter (e.g. 1.21.1)")
    p_mr_s.add_argument("--loader", default="fabric", help="Loader filter (default: fabric)")
    p_mr_s.add_argument("--limit", type=int, default=5, help="Max results (default: 5)")

    p_mr_v = mr_sub.add_parser("versions", help="List versions for a Modrinth mod slug/id")
    p_mr_v.add_argument("slug", help="Modrinth project slug or ID")
    p_mr_v.add_argument("--mc", default=None, help="Minecraft version filter")
    p_mr_v.add_argument("--loader", default="fabric", help="Loader filter (default: fabric)")
    p_mr_v.add_argument("--channel", dest="version_channel", choices=("release", "beta", "alpha"), default=None, help="Release channel filter")
    p_mr_v.add_argument("--limit", type=int, default=5, help="Max results (default: 5)")

    # github
    p_gh = sub.add_parser("github", help="Query public GitHub issues or read raw repo files")
    gh_sub = p_gh.add_subparsers(dest="action", required=True)

    p_gh_i = gh_sub.add_parser("issues", help="Search issues/PRs in a GitHub repo")
    p_gh_i.add_argument("repo", help="Repository in owner/repo format")
    p_gh_i.add_argument("query", nargs="?", default="", help="Search keywords")
    p_gh_i.add_argument("--state", choices=("all", "open", "closed"), default="all", help="Issue state filter")
    p_gh_i.add_argument("--limit", type=int, default=5, help="Max results (default: 5)")

    p_gh_r = gh_sub.add_parser("read", help="Read a raw file from a public GitHub repo")
    p_gh_r.add_argument("repo", help="Repository in owner/repo format")
    p_gh_r.add_argument("path", help="Relative file path inside repo")
    p_gh_r.add_argument("--ref", default=None, help="Branch, tag, or commit (default: repository default_branch)")

    # doctor
    sub.add_parser("doctor", help="Check connectivity to Modrinth and GitHub public APIs")

    args = parser.parse_args(list(argv) if argv is not None else None)
    timeout = max(1, min(args.timeout, 60))
    channel = str(args.channel)
    action = str(getattr(args, "action", channel))

    try:
        if channel == "modrinth" and action == "search":
            payload = cmd_modrinth_search(args.query, args.mc, args.loader, args.limit, timeout)
        elif channel == "modrinth" and action == "versions":
            payload = cmd_modrinth_versions(args.slug, args.mc, args.loader, args.version_channel, args.limit, timeout)
        elif channel == "github" and action == "issues":
            payload = cmd_github_issues(args.repo, args.query, args.state, args.limit, timeout)
        elif channel == "github" and action == "read":
            payload = cmd_github_read(args.repo, args.path, args.ref, timeout)
        elif channel == "doctor":
            payload = cmd_doctor(timeout)
        else:
            raise ReachError("BAD_INPUT", f"Unsupported command: {channel} {action}")
    except ReachError as exc:
        err_obj: dict[str, object] = {"code": exc.code, "message": exc.message, "status": exc.status}
        err_meta: dict[str, object] = {}
        if exc.code in FALLBACK_ERROR_CODES:
            err_obj["fallback"] = FALLBACK_HINT
            err_meta["fallback"] = FALLBACK_HINT
        err_payload = _envelope(
            ok=False,
            channel=channel,
            action=action,
            backend="stdlib_urllib",
            items=[],
            meta=err_meta or None,
            error=err_obj,
        )
        print(_trim_envelope(err_payload, max(args.max_chars, 0)))
        return 1

    print(_trim_envelope(payload, max(args.max_chars, 0)))
    return 0 if payload.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
