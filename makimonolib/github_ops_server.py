"""FastMCP server exposing read-only GitHub observations as MCP tools.

GitHub reads come from the vendored ``vendor/gh_identity.py`` (GHI), the fleet's one
read-only GitHub observer; ``vendor/gh_ops.py`` (the parent's write tool) is used here
only for its offline URL builders and ``scrub``. See ``vendor.lock.json`` and
``docs/github-ops-mcp.md``. ``resolve_public`` intentionally owns a small anonymous
resolver that combines GitHub UI/API/raw candidates with GitHub Pages and direct HTTP
evidence. It never reads or accepts a token.

Read-only: no write operation and no wait loop is exposed here.

``fleet_query`` is the one tool that is not about GitHub REST: it reads the
parent's published ``fleet.jsonld`` (a public GitHub Pages document) through the
vendored ``vendor/vendor_fleet_plan.py`` ``query`` function. It is thin in the
same sense as the ``gh_ops`` wrappers: the graph, its codebook and the query
logic live in the parent; this server only exposes them.

Auth: the token comes only from the ``GH_TOKEN`` / ``GITHUB_TOKEN``
environment variables (or an authenticated ``gh``), exactly as GHI reads them. No tool below accepts a token argument,
returns one, or logs one. Known operational/input errors are scrubbed before
they leave this module; unexpected exceptions remain FastMCP tool errors.
"""

from __future__ import annotations

import os, sys
from datetime import datetime, timezone; from pathlib import Path; from types import ModuleType; from typing import Annotated, Any

from fastmcp import FastMCP
from pydantic import Field

from .github_public_resolver import resolve_public_github

from .vendor_support import REPO_ROOT, load_cli_args
GH_OPS_PATH = REPO_ROOT / "vendor" / "gh_ops.py"
GHI_PATH = REPO_ROOT / "vendor" / "gh_identity.py"
FLEET_PLAN_PATH = REPO_ROOT / "vendor" / "vendor_fleet_plan.py"
FLEET_GRAPH_URL = "https://myon-bioinformatics.github.io/myon-bioinformatics/fleet.jsonld"


def gh_ops_py_path() -> Path | None:
    override = os.environ.get("GH_OPS_PY")
    path = Path(override) if override else GH_OPS_PATH
    return path if path.is_file() else None


def load_gh_ops() -> ModuleType:
    """Load vendored ``gh_ops.py`` by path, the same way ``markdown_lib.load_markdown`` does.

    Not imported as ``makimonolib.vendor.gh_ops`` -- ``vendor/`` is a
    pinned snapshot directory, not a package this project maintains.
    """
    path = gh_ops_py_path()
    if path is None:
        raise FileNotFoundError("vendor/gh_ops.py is missing; see docs/github-ops-mcp.md")
    return load_cli_args().load_vendored("lab_vendored_gh_ops", path)


gh_ops = load_gh_ops()
ghi = load_cli_args().load_vendored("lab_vendored_gh_identity", GHI_PATH)


def fleet_plan_py_path() -> Path | None:
    """The vendored parent ``vendor_fleet_plan.py`` (``VENDOR_FLEET_PLAN_PY`` overrides), or None until it is enrolled."""
    override = os.environ.get("VENDOR_FLEET_PLAN_PY")
    path = Path(override) if override else FLEET_PLAN_PATH
    return path if path.is_file() else None


def load_fleet_plan() -> ModuleType:
    """Load the vendored fleet planner by path (same shape as ``load_gh_ops``); only its ``query`` is used here."""
    path = fleet_plan_py_path()
    if path is None:
        raise FileNotFoundError("vendor/vendor_fleet_plan.py is missing; enroll it from the parent's vendor catalog")
    return load_cli_args().load_vendored("lab_vendored_vendor_fleet_plan", path)


def _safe(fn, *args: Any, **kwargs: Any) -> dict[str, Any]:
    """Run one read; known GitHub/input errors become ``ok: False`` (scrubbed), others stay tool errors.

    Unexpected exceptions remain FastMCP tool errors so programming defects or malformed
    upstream responses are not disguised as normal results.
    """
    try:
        result = fn(*args, **kwargs)
    except (ghi.Error, gh_ops.GhOpsError, ValueError, KeyError) as error:
        return {"ok": False, "error": gh_ops.scrub(str(error))}
    return {"ok": True, **result} if "ok" not in result else result


def _pr_for_branch(repo: str, branch: str, state: str) -> dict[str, Any]:
    name = branch.split(":", 1)[-1]
    found = ghi.pull_requests(repo, state=state)
    rows = [row for row in found["pull_requests"] if row["head_ref"] == name]
    return {**found, "ok": bool(rows), "branch": branch, "pull_requests": rows}


def _open_prs(owner: str, org: bool, repos: tuple[str, ...], limit: int) -> dict[str, Any]:
    if repos:
        rows = [dict(row, repository=f"{owner}/{name}") for name in repos
                for row in ghi.pull_requests(f"{owner}/{name}", state="open", max_items=limit)["pull_requests"]]
        rows = sorted(rows, key=lambda row: row.get("updated_at") or "", reverse=True)[:limit]
        return {"ok": bool(rows), "owner": owner, "source": "repositories", "pull_requests": rows}
    found = ghi.search(f"is:pr is:open {'org' if org else 'user'}:{owner}", kind="pr", max_items=limit)
    return {**found, "ok": bool(found.get("items"))}


def _comments(repo: str, number: int, since: str | None, last: int | None, author: str | None) -> dict[str, Any]:
    found = ghi.comments(repo, number)
    rows = [row for row in found["comments"]
            if (author is None or row.get("author") == author) and (since is None or (row.get("created_at") or "") >= since)]
    if last is not None:
        rows = rows[-last:]
    return {**found, "shown": len(rows), "comments": rows}


def _workflow_runs(repo: str, sha: str | None, workflow: str | None, limit: int) -> dict[str, Any]:
    if (sha is None) == (workflow is None):
        raise ValueError("give exactly one of sha or workflow")
    if workflow is not None:
        return ghi.workflow_run_discovery(repo, workflow, max_items=limit)
    return ghi.run_history(repo, head_sha=sha, max_items=limit)


def create_mcp() -> FastMCP:
    """Build the read-only GitHub-ops MCP server."""
    mcp = FastMCP("makimono-github-ops")

    try:
        from .server import ObservabilityMiddleware

        mcp.add_middleware(ObservabilityMiddleware())
    except Exception as error:
        # Tracing is best-effort: MAKIMONO_LOG is unset by default, and a
        # missing/incompatible fastmcp middleware API must never block the
        # GitHub-ops tools themselves from working.
        if os.environ.get("MAKIMONO_LOG"):
            stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
            # Exception text may contain credentials or private paths.
            print(
                f"{stamp} WARNING github_ops observability middleware unavailable "
                f"({type(error).__name__}); GitHub tools remain enabled",
                file=sys.stderr,
                flush=True,
            )

    @mcp.tool(
        description=(
            "One compact look at a PR (GHI pr_status): state, draft, merged, mergeable_state, head/base, "
            "recent workflow runs, unfinished or failed checks and the latest conversation."
        )
    )
    def pr_status(repo: str, number: int) -> dict[str, Any]:
        return _safe(ghi.pr_status, repo, number)

    @mcp.tool(
        description=(
            "PRs whose head branch is `branch` (an `owner:` prefix is ignored; GHI pull_requests). "
            "`ok` is False when there is none -- answers \"is there already a PR for this "
            "branch, and was it merged?\" before creating one."
        )
    )
    def pr_for_branch(repo: str, branch: str, state: str = "all") -> dict[str, Any]:
        return _safe(_pr_for_branch, repo, branch, state)

    @mcp.tool(
        description=(
            "Open PRs across every repository of `owner`, most recently updated first. "
            "Uses GHI search (`is:pr is:open`, `org=True` for `org:OWNER`, "
            "else `user:OWNER`) unless "
            "`repos` is given, in which case each named repository is read through its own "
            "/repos/OWNER/NAME/pulls endpoint instead -- for tokens/proxies that allow "
            "repository-scoped reads but not search. `ok` is False when nothing is open."
        )
    )
    def open_prs(
        owner: str,
        org: bool = False,
        repos: list[str] | None = None,
        limit: Annotated[int, Field(ge=1, le=100)] = 50,
    ) -> dict[str, Any]:
        return _safe(_open_prs, owner, org, tuple(repos or ()), limit)

    @mcp.tool(
        description=(
            "An issue/PR conversation as rows (GHI comments): id, author, created_at, character count, "
            "a whitespace-collapsed preview and URL -- never the whole thread. `author` and `since` "
            "filter, then `last` keeps the most recent N. Read-only."
        )
    )
    def issue_comments(
        repo: str,
        number: int,
        since: str | None = None,
        last: Annotated[int | None, Field(ge=1, le=100)] = None,
        author: str | None = None,
    ) -> dict[str, Any]:
        return _safe(_comments, repo, number, since, last, author)

    @mcp.tool(
        description=(
            "Check-run summary for one commit SHA (GHI checks): state, counts by conclusion and each run. "
            "A single read: it never polls or sleeps."
        )
    )
    def check_runs(
        repo: str,
        sha: str,
        min_checks: Annotated[int, Field(ge=1, le=100)] = 1,
    ) -> dict[str, Any]:
        return _safe(ghi.checks_for_sha, repo, sha, min_checks)

    @mcp.tool(
        description=(
            "List workflow runs for exactly one of a head SHA or a workflow file name "
            "(e.g. ci.yml), via GHI run_history / workflow_run_discovery."
        )
    )
    def workflow_runs(
        repo: str,
        sha: str | None = None,
        workflow: str | None = None,
        limit: Annotated[int, Field(ge=1, le=100)] = 30,
    ) -> dict[str, Any]:
        return _safe(_workflow_runs, repo, sha, workflow, limit)

    @mcp.tool(
        description=(
            "Web URL for a PR, or one of its checks/files/commits tabs, plus the matching REST "
            "API URL (files/commits only; checks has none -- check runs are looked up by commit "
            "SHA, not PR number). Pure string building: no network access."
        )
    )
    def url_pr(repo: str, number: int, tab: str | None = None) -> dict[str, Any]:
        return _safe(gh_ops.url_pr, repo, number, tab=tab)

    @mcp.tool(description="Web and REST API URL comparing base...head. Pure string building: no network access.")
    def url_compare(repo: str, base: str, head: str) -> dict[str, Any]:
        return _safe(gh_ops.url_compare, repo, base, head)

    @mcp.tool(
        description=(
            "Web blame URL for `path` at `ref` (optionally anchored to `line`). GitHub has no "
            "REST blame endpoint, so `api` is always null. Pure string building: no network access."
        )
    )
    def url_blame(repo: str, ref: str, path: str, line: int | None = None) -> dict[str, Any]:
        return _safe(gh_ops.url_blame, repo, ref, path, line=line)

    @mcp.tool(
        description=(
            "Web commit-history URL for `path` at `ref`, and the equivalent REST commits query. "
            "Pure string building: no network access."
        )
    )
    def url_history(repo: str, ref: str, path: str) -> dict[str, Any]:
        return _safe(gh_ops.url_history, repo, ref, path)

    @mcp.tool(
        description=(
            "Web and REST API URL listing workflow runs, optionally filtered by workflow file, "
            "branch, event, or status. Pure string building: no network access."
        )
    )
    def url_runs(
        repo: str,
        workflow: str | None = None,
        branch: str | None = None,
        event: str | None = None,
        status: str | None = None,
    ) -> dict[str, Any]:
        return _safe(gh_ops.url_runs, repo, workflow=workflow, branch=branch, event=event, status=status)

    @mcp.tool(
        description=(
            "Web and REST API search URL. `kind` one of code/issues/pullrequests/repositories/"
            "commits; issues/pullrequests add an `is:issue`/`is:pr` qualifier to `query`. "
            "Pure string building: no network access."
        )
    )
    def url_search(query: str, kind: str = "code") -> dict[str, Any]:
        return _safe(gh_ops.url_search, query, kind=kind)

    @mcp.tool(
        description=(
            "Resolve public GitHub repository/API/Pages and optional raw-content locations, "
            "then anonymously probe them for direct HTTP evidence. Distinguishes reachable, "
            "not_found, auth_required, rate_limited, http_error, and unverified network errors. "
            "No token is accepted or attached; set probe=false to build candidates only."
        )
    )
    def resolve_public(
        repo: Annotated[str, Field(description="Public GitHub repository in owner/name form.")],
        ref: Annotated[str, Field(description="Git ref used for raw/contents candidates.")] = "main",
        path: Annotated[
            str | None,
            Field(description="Optional relative repository path to resolve as raw/contents URLs."),
        ] = None,
        probe: Annotated[
            bool,
            Field(description="When true, anonymously probe each candidate and return HTTP evidence."),
        ] = True,
    ) -> dict[str, Any]:
        return _safe(resolve_public_github, repo, ref=ref, path=path, probe=probe)

    @mcp.tool(
        description=(
            "Direct raw-content URL (raw.githubusercontent.com) for `path` at `ref`, and the "
            "equivalent REST contents API URL. Pure string building: no network access."
        )
    )
    def url_raw(repo: str, ref: str, path: str) -> dict[str, Any]:
        return _safe(gh_ops.url_raw, repo, ref, path)

    @mcp.tool(
        description=(
            "Ask the myon-bioinformatics fleet knowledge graph (the parent's published fleet.jsonld): "
            "kind=deps lists what one repository depends on (vendored files, launcher, licenses, workflow pins, "
            "hub records) grouped by relation; kind=who resolves a name, a previous name or a repository_id to the "
            "repository's identity; kind=facts searches the remaining actions (FLEET-n, their key, subject and "
            "detail); kind=why gives the basis of one node (Repo:path or Repo:path#entry): the relations it rests on, "
            "each with its record, basis (observed/derived/hypothesis), comparison and state; kind=reverify gives what a "
            "change of one node reaches: affected repositories, tests to rerun, records to recheck and files with no "
            "registered test. Reads one public JSON-LD document anonymously; no token, no GitHub API."
        )
    )
    def fleet_query(
        kind: Annotated[str, Field(description="deps | who | facts | why | reverify",
                                   pattern="^(deps|who|facts|why|reverify)$")],
        term: Annotated[str, Field(description="repository (deps), name / previous name / repository_id (who), "
                                               "text to search (facts; empty lists everything), "
                                               "'Repo:path' or 'Repo:path#entry' (why, reverify)", max_length=300)] = "",
        severity: Annotated[str | None, Field(description="facts only: failure | blocked | unavailable | updated | insufficient",
                                              pattern="^(failure|blocked|unavailable|updated|insufficient)$")] = None,
        graph: Annotated[str, Field(description="https URL of a fleet JSON-LD document", pattern="^https://",
                                    max_length=500)] = FLEET_GRAPH_URL,
    ) -> dict[str, Any]:
        try:
            planner = load_fleet_plan()
        except (FileNotFoundError, ImportError) as error:
            return {"ok": False, "error": str(error)}
        try:
            result = planner.query(kind, term, graph=graph, severity=severity)
        except (ValueError, OSError) as error:
            return {"ok": False, "error": gh_ops.scrub(str(error))}
        return {**result, "ok": True, "matched": bool(result["rows"])}

    return mcp


def run_server(mcp: FastMCP | None = None) -> None:
    server = mcp or create_mcp()
    server.run(
        transport="http",
        host=os.environ.get("GITHUB_OPS_MCP_HOST", "127.0.0.1"),
        port=int(os.environ.get("GITHUB_OPS_MCP_PORT", "8010")),
        path="/mcp",
    )


mcp = create_mcp()


if __name__ == "__main__":
    run_server(mcp)
