"""Anonymous, read-only resolver for public GitHub resources.

The resolver distinguishes an observed HTTP result from an unverified claim.
It never accepts credentials and never turns an unobserved resource into
"inaccessible".
"""
from __future__ import annotations

import http.client, json, re
from pathlib import Path
from runpy import run_path
from datetime import datetime, timezone; from typing import Any, Callable; from urllib.error import HTTPError, URLError; from urllib.request import Request, urlopen

# The wheel and downstream vendor copies put cli_args beside this file.
_cli_path = Path(__file__).with_name("cli_args.py")
if not _cli_path.is_file():
    _cli_path = Path(__file__).resolve().parents[2] / "vendor" / "cli_args.py"
_github_links = run_path(str(_cli_path))["github_links"]


_OWNER = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")
_REF = re.compile(r"^[A-Za-z0-9._/-]+$")


def _repo(value: str) -> str:
    if not isinstance(value, str) or value.count("/") != 1:
        raise ValueError("repo must be owner/name")
    owner, name = value.split("/", 1)
    if not _OWNER.fullmatch(owner):
        raise ValueError("repo owner must use GitHub-safe alphanumeric/hyphen form")
    if not _NAME.fullmatch(name) or name in {".", ".."}:
        raise ValueError("repo name is invalid")
    return value


def _ref(value: str) -> str:
    if not isinstance(value, str) or not value or not _REF.fullmatch(value) or ".." in value:
        raise ValueError("ref must be a simple Git ref")
    return value


def candidate_urls(repo: str, *, ref: str = "main", path: str | None = None) -> list[dict[str, str]]:
    """Build public GitHub UI/API/raw/Pages candidates without network access."""
    repo = _repo(repo)
    ref = _ref(ref)
    links = _github_links(repo, ref=ref, path=path, public_http=True)
    return [{"kind": kind, "url": url} for kind, url in links.items()]


def _header(headers: Any, name: str) -> str | None:
    if headers is None:
        return None
    try:
        value = headers.get(name)
        if value is not None:
            return str(value)
    except (AttributeError, TypeError):
        pass
    try:
        for key, value in headers.items():
            if str(key).lower() == name.lower():
                return str(value)
    except (AttributeError, TypeError):
        pass
    return None


def _rate_limited(headers: Any) -> bool:
    return (
        (_header(headers, "X-RateLimit-Remaining") or "").strip() == "0"
        or _header(headers, "Retry-After") is not None
    )


def _status(code: int, headers: Any = None) -> str:
    if 200 <= code < 400:
        return "reachable"
    if code == 403 and _rate_limited(headers):
        return "rate_limited"
    if code in (401, 403):
        return "auth_required"
    if code == 404:
        return "not_found"
    if code == 429:
        return "rate_limited"
    return "http_error"


def probe_url(
    url: str,
    *,
    opener: Callable[..., Any] = urlopen,
    timeout: float = 10,
) -> dict[str, Any]:
    """Observe one public HTTPS URL. No token/cookie is accepted or attached."""
    if not isinstance(url, str) or not url.startswith("https://"):
        raise ValueError("url must use https")
    checked_at = datetime.now(timezone.utc).isoformat()
    request = Request(url, headers={"User-Agent": "mcp-toolcall-lab-public-resolver/1"})
    try:
        with opener(request, timeout=timeout) as response:
            code = int(getattr(response, "status", response.getcode()))
            final_url = response.geturl()
            headers = getattr(response, "headers", None)
    except HTTPError as exc:
        code = exc.code
        final_url = exc.filename or url
        headers = exc.headers
    except (URLError, TimeoutError, OSError, http.client.HTTPException):
        return {
            "status": "unverified",
            "url": url,
            "resolved_url": None,
            "http_status": None,
            "checked_at": checked_at,
            "evidence": "network_error",
        }
    return {
        "status": _status(code, headers),
        "url": url,
        "resolved_url": final_url,
        "http_status": code,
        "checked_at": checked_at,
        "evidence": "http_response",
    }


def resolve_public_github(
    repo: str,
    *,
    ref: str = "main",
    path: str | None = None,
    probe: bool = True,
    opener: Callable[..., Any] = urlopen,
) -> dict[str, Any]:
    """Return candidates and, when requested, direct anonymous HTTP evidence."""
    candidates = candidate_urls(repo, ref=ref, path=path)
    observations = [
        {**item, **probe_url(item["url"], opener=opener)}
        for item in candidates
    ] if probe else []
    return {
        "repository": repo,
        "ref": ref,
        "path": path,
        "auth": "anonymous",
        "candidates": candidates,
        "observations": observations,
        "status": "observed" if probe else "not_checked",
    }


def diagnostics_payload(
    record: dict[str, Any],
    *,
    path: str = "README.md",
    probe: bool = True,
    opener: Callable[..., Any] = urlopen,
) -> dict[str, Any]:
    """``{"schema_version", "metadata", "resolver", "generated_at"}`` for a repository diagnostics page.

    ``record`` is a gh_identity repository-metadata record. The resolver looks at its repository and
    head branch. A branch that is not a simple Git ref (a detached head, for one) is reported as
    ``not_checked`` with ``reason: unsupported_ref`` instead of raising; an invalid repository name
    still raises. PySaiyanWeBoo's repository_diagnostics.js reads the result.
    """
    repository, ref = record["repository"]["full_name"], record["head"]["branch"]
    _repo(repository)
    try:
        _ref(ref)
    except ValueError:
        resolver = {"repository": repository, "ref": ref, "path": path, "auth": "anonymous",
                    "candidates": [], "observations": [], "status": "not_checked", "reason": "unsupported_ref"}
    else:
        resolver = resolve_public_github(repository, ref=ref, path=path, probe=probe, opener=opener)
    return {"schema_version": "1.0", "metadata": record, "resolver": resolver, "generated_at": record["generated_at"]}


def write_diagnostics(
    out_dir: Path,
    record: dict[str, Any],
    *,
    probe: bool = True,
    opener: Callable[..., Any] = urlopen,
) -> dict[str, Any]:
    """Write ``repository-diagnostics.json`` (the payload) and ``.jsonl`` (the record on one line); return the payload.

    ascii_artist, markdown and this repository publish these two files beside PySaiyanWeBoo's diagnostics page.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = diagnostics_payload(record, probe=probe, opener=opener)
    (out_dir / "repository-diagnostics.json").write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    (out_dir / "repository-diagnostics.jsonl").write_text(
        json.dumps(record, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    return payload
