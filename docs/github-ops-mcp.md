# GitHub-ops MCP server (read-only v1)

`makimonolib/github_ops_server.py` is a separate FastMCP server that exposes
read-only GitHub observations as MCP tools. GitHub reads come from the vendored
[`gh_identity.py`](../vendor/gh_identity.py) (GHI), the fleet's one read-only
GitHub observer; the vendored [`gh_ops.py`](../vendor/gh_ops.py) (the parent's
write tool) supplies only its offline `url_*` builders and `scrub`. The exception is `resolve_public`: it is an intentionally small,
stdlib-only anonymous resolver owned by this lab because it combines GitHub
UI/API/raw URLs with GitHub Pages and records direct HTTP observations.

This endpoint runs separately from the mock catalog in
`server.py` and `catalog.py`. It reuses `server.ObservabilityMiddleware`, so `tools/call` rows
land in the same `MAKIMONO_LOG` JSONL as every other server here when
that variable is set — best-effort: a middleware-API mismatch is swallowed,
never a reason the GitHub tools stop working.

No Ironmate/GitHub tool already existed in this repo:
[`mcp_client.py`](../makimonolib/mcp_client.py) is a
generic, business-logic-free adapter that only logs whatever MCP tool call a
caller hands it (see [`docs/mcp-client-call.md`](mcp-client-call.md)) — it is not
a GitHub client and has no `gh_ops`-shaped operations to align with, so this
is new surface, not a duplicate.

## Run it

```bash
pip install -e '.[test]'   # or: pip install "fastmcp>=4.1.1"
export GITHUB_TOKEN=ghp_...   # or GH_TOKEN; omit for unauthenticated (low rate limit) reads
python -m makimonolib.github_ops_server
```

Streamable HTTP at `/mcp`, defaulting to `http://127.0.0.1:8010/mcp`
(`GITHUB_OPS_MCP_HOST` / `GITHUB_OPS_MCP_PORT` — deliberately not
`MCP_HOST`/`MCP_PORT`, so it can run alongside `server.py`'s mock on a
different port without either overriding the other's env vars).

```bash
fastmcp list http://127.0.0.1:8010/mcp --json
fastmcp call http://127.0.0.1:8010/mcp pr_status repo=myon-bioinformatics/MAKIMONO number=1 --json
```

## Auth

The token comes **only** from the `GH_TOKEN` / `GITHUB_TOKEN` environment
variables (or an authenticated `gh`), exactly as GHI resolves it. No tool below takes a `token` argument,
returns one, or logs one; `tests/test_server.py` asserts no tool's
schema has a `token` property. `_safe()` catches GHI's `Error`, `gh_ops.GhOpsError`,
`ValueError`, and `KeyError`, scrubs their messages, and returns
`{"ok": False, "error": ...}`. An unexpected exception (for example, a
malformed successful HTTP response that violates the expected response shape)
is left as a FastMCP tool error rather than being reported as an ordinary
`ok: False` result. This keeps implementation defects visible; a tool error
does not terminate the server. Tokens in handled GitHub error text are scrubbed
even if a response body contains one.

## Tools (v1, read-only)

| Tool | Wraps | Notes |
| --- | --- | --- |
| `pr_status(repo, number)` | GHI `pr_status` | One compact look at a PR: state, draft, merged, mergeable_state, head/base, recent runs, unfinished or failed checks, latest conversation. |
| `pr_for_branch(repo, branch, state="all")` | GHI `pull_requests` | Rows whose head branch is `branch` (an `owner:` prefix is ignored). `ok` is False when there is none. |
| `open_prs(owner, org=False, repos=[], limit=50)` | GHI `search` / `pull_requests` | Search (`is:pr is:open user:`/`org:`) by default; `repos=[...]` reads each repository's own `/pulls` instead, for tokens/proxies without search access. `limit` is 1–100. |
| `issue_comments(repo, number, since=None, last=None, author=None)` | GHI `comments` | Preview rows only (no bodies); `author`/`since` filter, then `last` (1–100) keeps the most recent rows. |
| `check_runs(repo, sha, min_checks=1)` | GHI `checks_for_sha` | A single non-waiting read: state, counts by conclusion and each run. `min_checks` is 1–100. |
| `workflow_runs(repo, sha=None, workflow=None, limit=30)` | GHI `run_history` / `workflow_run_discovery` | Exactly one of `sha`/`workflow`. `limit` is 1–100. |
| `url_pr(repo, number, tab=None)` | `gh_ops.url_pr` | Pure string building; no network. |
| `url_compare(repo, base, head)` | `gh_ops.url_compare` | Pure string building; no network. |
| `url_blame(repo, ref, path, line=None)` | `gh_ops.url_blame` | Pure string building; no network. |
| `url_history(repo, ref, path)` | `gh_ops.url_history` | Pure string building; no network. |
| `url_runs(repo, workflow=None, branch=None, event=None, status=None)` | `gh_ops.url_runs` | Pure string building; no network. |
| `url_search(query, kind="code")` | `gh_ops.url_search` | Pure string building; no network. |
| `url_raw(repo, ref, path)` | `gh_ops.url_raw` | Pure string building; no network. |
| `resolve_public(repo, ref="main", path=None, probe=True)` | lab public resolver | Builds repository/API/Pages and optional raw/contents candidates. With `probe=True`, performs anonymous HTTPS observations only and distinguishes reachable/not-found/auth-required/rate-limited/unverified states. No token argument. |
| `fleet_query(kind, term="", severity=None, graph=<parent Pages fleet.jsonld>)` | vendored `vendor_fleet_plan.query` | The parent's fleet knowledge graph: `deps` (what one repository depends on, by relation), `who` (name / previous name / repository_id → identity), `facts` (remaining actions `FLEET-n`), `why` (判断の根拠: the relations one node rests on, each with its record, basis, comparison and state), `reverify` (変更の影響先 / 再テスト / 再検証 / 未登録 for a change of one node). Reads one public JSON-LD document over https anonymously; `graph` must be an `https://` URL. The pinned planner is loaded from `vendor/vendor_fleet_plan.py`; `VENDOR_FLEET_PLAN_PY` overrides the path for local runs. |

## Out of scope for v1 (follow-ups)

`gh_ops.py` is the parent's write tool; none of its writes are wired up here.
Any write as an MCP tool needs its own review of confirmation/dry-run UX before a
model can trigger a real GitHub mutation. Waiting reads (GHI `wait-checks`) are
not exposed either: a tool call must not block for minutes; `check_runs` is the
same read without the wait loop.

## Provenance / refresh

`vendor/gh_ops.py` is the parent repository's `gh_ops.py`
(myon-bioinformatics/myon-bioinformatics). Its [`vendor.lock.json`](../vendor.lock.json)
row follows `main` (🔁) and records the placed commit, Git blob SHA and SHA-256;
`tests/test_fleet.py` fails the build if the vendored file drifts from that record.
It loads the adjacent `vendor/gh_identity.py` and `vendor/cli_args.py`. See
[`vendor/README.md`](../vendor/README.md) for the refresh command.

## Fleet graph (`fleet_query`)

The graph, its codebook (classes, relations, PROV parents) and the query logic
live in the parent repository's `vendor_fleet_plan.py`; its daily Pages build
publishes `fleet.jsonld` next to the audit `data.json`. This server only vendors
that one file and exposes `query(kind, term, graph=, severity=)` as a tool, the
same thin shape as the `gh_ops` wrappers, so the lab is a test boundary for the
graph and not its home. Enrollment follows the usual lock flow (parent catalog
entry → `vendor_sync.py enroll` here → row in `vendor.lock.json`). The lock records
the reviewed parent commit, source blob, and SHA-256.

## Tests

```bash
uv run pytest -q tests/test_server.py tests/test_fleet.py
```

No network: every REST-backed tool test replaces GHI's `request` with fixed
routes and calls the tool
through FastMCP's in-memory `Client(transport=mcp)`, the same in-process
pattern `tests/test_schema.py` uses via `mcp.list_tools()`. Coverage
includes each tool, the URL builders' exact strings, a stubbed 403 surfacing
as `ok: False` rather than a raised exception, and that no tool argument or
result ever contains a token. The MCP input schemas publish numeric bounds and
reject values outside them before calling GitHub. A malformed successful
response is also tested to remain a protocol-level tool error while a later
valid call still succeeds.

A valid `fleet_query` returns `ok: true` even when `rows` is empty;
`matched` reports whether any rows matched. Loading or query errors return
`ok: false` and `error`. Consumers must not treat zero matches as an outage.
