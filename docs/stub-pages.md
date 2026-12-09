> 🔌 Publication: the portfolio builds the Tool Lab from `main` at its deploy time
> (`python -S -m makimonolib.stub_front pages`, no Docker) and publishes it at
> https://myon-bioinformatics.github.io/tools/#mcp (🔌 MCP 実験室), like Ironmate's studios.
> The page records no run; its report links this workflow's runs. The lab continues
> producing `_site/` in `stub-pages-observations` artifacts, running Docker/MCP tests,
> and preserving raw logs separately. This repository's own Pages is its usage guide
> (`pages.yml`, whose `build` job runs the portfolio's commands).
> Earlier deployment descriptions below document the pre-transfer layout.

# Serverless stub try (GitHub Actions + Pages)

GitHub Pages hosts a **static** report. It cannot keep Docker running
or the local `GET /wiki` stub backend. The Wiki panel defaults to direct
browser → MediaWiki (`origin=*`), requiring no hosted Deno service.
Optionally set `MAKIMONO_PAGES_MCP_URL` to a verified HTTPS endpoint
when generating `_site/` to select Streamable HTTP MCP (JSON-RPC, SSE,
protocol/session headers). An empty value is valid for publication; configured
non-HTTPS values are rejected. MCP errors are shown without automatic direct
fallback. Deno can remain a local/CI experiment. GitHub Actions
is the compute for the Last Actions snapshot: it starts one compose
network, sends a turn through the stub, appends anti-patterns as JSONL,
then keeps `_site/` as a workflow artifact. The portfolio publishes the Tool Lab at
https://myon-bioinformatics.github.io/tools/#mcp and the Execution Lab at
https://myon-bioinformatics.github.io/tools/#mcp-execution.

The portfolio opens the direct Wikipedia / optional MCP form at `/tools/#wiki`.
The standalone build uses the same `#wiki` hash.
The `/wiki` path belongs to the local stub.
Default view (`#` / empty hash) is generation identity (Commit /
optional Version, plus `_site/build_meta.json`), a short pointer, and a
concise Last Actions snapshot. It does **not** embed the mock
heading-pulldown "Try it" demo — that pulldown read
`fixtures/stub_front`, not Wikipedia, and looked like a stub Wiki UI.

`usable_session_id()` stays on the MCP mock: a missing session is
missing, never the string `"None"`.

## Same Docker network

| Service | DNS | Role |
| --- | --- | --- |
| `stub-front` | `:8765` | vendored `markdown.py` + stdlib chat stub |
| `mcp-mock` | `http://mcp-mock:8000/mcp` | generated FastMCP mock |
| `cpu-llm` | `http://cpu-llm:8080/v1` | CPU-class model (`demos/openai_toolcall_mock.py` today) |

```bash
docker compose -f docker/stub-pages/docker-compose.yml up --build
python scripts/stub_pages_smoke.py
python -m makimonolib.stub_front pages --out _site --last-run test-results/last-run.json
```

Actions: workflow `stub-pages` (push / pull_request). Default `pytest -q`
does not start this stack.

Ledger: `test-results/antipatterns.jsonl` (dictionary:
`fixtures/antipatterns/catalog.yaml`). A miss does not pretend Send failed.
Raw MCP / cpu-llm / last-run files stay Actions artifacts. Pages only gets
`index.html`, `pages-hash.js`, `pages-wiki.js`, allowlisted `summary.json`,
and `build_meta.json`. Docker
container logs are captured into `test-results/docker-logs/` on the smoke
job; they are artifacts, not Pages content.

## Real tiny GGUF (opt-in)

`docker-compose.gguf.yml` swaps `cpu-llm` for a **digest-pinned**
`ghcr.io/ggml-org/llama.cpp:server-b11669` (`v0.7.0`, build `b11669`, see
`llama.cpp.image.provenance.json`) serving a real model instead of
`demos/openai_toolcall_mock.py`. Healthcheck is the image's own `curl -f /health`
(no `bash` / `/dev/tcp`).
Off by default (never on a plain push); turn it on locally:

```bash
python3 scripts/fetch_tiny_cpu_gguf.py docker/stub-pages/models/model.gguf
docker compose -f docker/stub-pages/docker-compose.yml \
  -f docker/stub-pages/docker-compose.gguf.yml up --build
```

`scripts/fetch_tiny_cpu_gguf.py` uses a **commit-pinned URL + sha256** for
the default file (`bartowski/SmolLM2-135M-Instruct-GGUF` /
`SmolLM2-135M-Instruct-Q4_K_M.gguf` @ `09816acd…`,
`sha256=2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d`).
That digest was hashed on GitHub-hosted Actions run
[35433174462](https://github.com/myon-bioinformatics/MAKIMONO/actions/runs/35433174462)
after download. A custom `CPU_LLM_GGUF_REPO` still discovers via the HF
API; `CPU_LLM_GGUF_URL` downloads that URL. Bytes are always re-hashed;
a pin mismatch is a hard failure. Overlay `build: !reset` drops the lite
Dockerfile so `up --build` pulls the digest-pinned llama.cpp image
instead of trying to tag a built stand-in as `image@sha256:...`.
Pages deploy runs only from `main` (`github.ref == 'refs/heads/main'`).
A feature-branch run must not enter the `github-pages` environment.

`scripts/stub_pages_smoke.py` also calls `/v1/chat/completions` for real
(not just `/health`) — a process can be "up" while inference itself is
broken (OOM, bad model args, a GGUF that never finished loading). A miss
there is logged as `CPU_LLM_COMPLETION_FAILED`, distinct from
`CPU_LLM_UNREACHABLE`. `cpu_llm_backend` (`lite-stub` / `real-gguf`) is
in the published summary so the Pages report says honestly which one ran.

## Terminal page shell

The published Pages shell, local `/wiki`, and local `/pixiv` share one
local stylesheet, `makimonolib/static/terminal.css`, generated by
`scripts/build_terminal_css.py` from PySaiyanWeBoo's
`pysaiyanweboo.core_css("terminal")` (tokens, base, components and the `terminal`
theme: `# ` titles, `[tags]`, `> ` buttons, dark monospace) plus the lab's
few layout rules (`.term-shell` / `.term-header` / `.term-workspace`,
`#pages-nav`, `[data-cache]`). Pages use PySaiyanWeBoo's `ui-*` classes
(`ui-page`, `ui-panel`, `ui-card`, `ui-tag`, `ui-output`, ...) and
`<body data-ui-theme="terminal">`; the file is committed so the stdlib-only
stub server needs no pysaiyanweboo at runtime, and `tests/test_stub_pages.py` fails
when it drifts from the generator (`uv run --extra test python
scripts/build_terminal_css.py` regenerates it). The wide layout keeps the
primary report/wiki view beside supporting tool-catalog/provenance cards;
the `720px` fallback stacks the primary content first on narrow screens.
`write_pages()` copies `terminal.css` next to `index.html`; the local
server answers `GET /terminal.css` directly from
`makimonolib/static/terminal.css`. The same generator writes
`static/galleria.css`, the Gradio galleria's override sheet coloured from the
same terminal palette (`gradio_galleria.TERMINAL_CSS` reads it).

The supporting catalog is generated directly from Python's `AVAILABLE_TOOLS`
and `TOOL_DESCRIPTIONS`, so Pages exposes the current seven tools, including
`fetch_pixiv_dictionary_section` and `fetch_pixiv_dictionary_article`,
without maintaining a second hand-written list. MCP protocol behavior,
fixtures, trace/log semantics, and execution remain owned by this repository.

## What the published page is

Converted Markdown on this page (headings, lists, fenced JSON, …) is
styled with `vendor/markdown.py`'s `default_stylesheet()`, not a
lab-authored showcase CSS file. Hide/show of Home vs `#wiki` still uses
the HTML `hidden` attribute.

Near the top: a plain-HTML generation block (`Commit <shortSha>`, linked
when `commitUrl` is known; Version only if `makimonolib.__version__`
exists — this package does not invent one). Schema:
`write_pages()` → `_site/build_meta.json` (`version`, `sha`, `shortSha`,
`ref`, `committedAt`, `subject`, `commitUrl`, `dirty`). gh_identity
collects the checkout (`checkout_head` / `git_status`); PySaiyanWeBoo's
`build_meta()` assembles the record and `build_meta_html()` shows the line,
the same pair markdown uses. Identity and `ref` are the checkout's own
(`GITHUB_SHA` and Actions refs never replace them); only
`GITHUB_REPOSITORY` / `GITHUB_SERVER_URL` build the commit link. `dirty`
is source-tree dirty (null when unobservable): it ignores default `_site/`
and the chosen `--out` directory so generating (or regenerating) the Pages
tree cannot mark a clean checkout dirty.

The home view keeps Last Actions on this host. `#wiki` is a browser
Wikipedia client (direct MediaWiki by default, optional Streamable HTTP MCP;
heading switches reuse the in-memory extract). The Python FastMCP
`fetch_wikipedia_*` tools and the local stub form stay on compose /
`stub_front serve`.

```bash
python -m makimonolib.stub_front serve --port 8765
# open http://127.0.0.1:8765/wiki
```

Deep-link the wiki panel as
`https://myon-bioinformatics.github.io/tools/#wiki`
(optionally append `?title=Mathematics&lang=en` to the fragment). `write_pages()` copies
`pages-hash.js` and `pages-wiki.js` next to `index.html`. Do not
confuse that with `stub-demo.js` (local/test only).

Pages `#wiki` uses browser → MediaWiki `origin=*` by default, or browser →
MCP (`POST /mcp`) when explicitly configured. It is not an OpenAI `tool_calls` loop.
The "Last Actions summary" JSON on the home view is the last
`stub-pages` smoke snapshot — the actual value of this host — kept
thinner than generation + the `#wiki` form.

Pages `#pixiv` is the **Open → Source → Extract** workflow, not a search box:
unlike MediaWiki's `origin=*`, `dic.pixiv.net` is not known to send
permissive CORS headers, so `pages-pixiv.js` makes **no** browser fetch of it
at all (the earlier CORS-fetch attempt from this same panel is retired).
Instead it generates and validates the real `https://dic.pixiv.net` URLs
from a title — `/a/{title}` (article), `/history/{title}` (history), and
`/history/{title}/{numeric_revision_id}/source` (a specific revision's
"原文表示" / view-source page, e.g. `BLEACH/8852559/source`) — so a visitor
can open them in a new tab. Pasting that revision's source text back into the
panel runs Extract entirely client-side, normalizing it into a stable
`{title, reading, overview, headings, body}` shape (HTML-shaped paste text
yields real headings from its own `<h1>`–`<h6>` tags, mirroring the
h-level-to-`#`-heading model `pixiv_dictionary_tool.py` already gets from
`vendor/markdown.py`'s `html_to_markdown()`; plain-text paste yields
title/body only rather than guessing at pixiv's undocumented wiki markup).
Paste normalization (CRLF/lone-CR/U+2028/U+2029 line breaks, NBSP/U+3000
whitespace, trailing whitespace) and an input-size budget (checked before any
decoding, not after) are tested in `tests/test_pixiv.py`. The
revision-source URL shape has its own valid/invalid contract table in
`fixtures/pixiv_dictionary/history_source_urls.json` (JP/raw-Unicode/
percent-encoded titles, a title containing `/` encoding to `%2F`,
host/scheme restrictions, query/fragment/trailing-slash handling, and the
positive-no-leading-zero/15-digit-cap revision id rule) — synthetic data
only, no pixiv article text. CI stays fixture-based: none of this depends on
a live `dic.pixiv.net` request in the default `pytest -q` run. The panel
still points at the local/MCP path (`stub_front serve` + `/pixiv?title=...`,
`fetch_pixiv_dictionary_article`) as a plain code block for an automatic,
authoritative fetch — that local/MCP path and the
`fetch_pixiv_dictionary_section`/`_article` MCP tools are **out of scope**
for this workflow's replacement, unaffected by it, and continue to fetch
`dic.pixiv.net` server-side as before. The panel never shows a `127.0.0.1`
URL as if this static host could reach it — regression-tested by
`tests/test_stub_pages.py::test_pixiv_pages_panel_never_regresses_to_localhost_dead_end`,
`test_pixiv_pages_search_is_retired`, and `tests/test_pixiv.py`.

Pages `#pokemon` (after Wiki and Pixiv in the nav) is the same source-or-API
idea for PokéAPI: **Fetch** asks `https://pokeapi.co/api/v2/pokemon/<name>`
once from the browser, **Open JSON** opens that URL so you can copy the text
the browser shows (its view-source / raw tab), and pasting it back runs
**Extract** with no network at all. The panel is PySaiyanWeBoo's shared source panel
(the pinned `pysaiyanweboo`: `source_panel_html`, `source.js`, `source.css`); this repo
keeps only its JSON spec, `fixtures/pokeapi/pokeapi.spec.json`, and no panel
script or stylesheet of its own. The spec reads the same fields as
`adapters/pokeapi.py` and writes the same Markdown tables, which
`tests/test_stub_pages.py::test_pokemon_spec_writes_the_python_adapter_markdown_byte_for_byte`
compares byte for byte on `fixtures/pokeapi/ditto.json`; the panel's own
behaviour (fetch error paths, paste path, Chromium) is tested in PySaiyanWeBoo
(`docs/source-panel.md`). PokéAPI's CORS behavior is documented only
second-hand and the live browser fetch is **not** exercised in CI; when
it is blocked the panel says so and the paste path still works.

Evidence for the URL shapes above is two separate things, kept distinct
rather than blended into one "iPhone-validated" claim: (1) a **manual** check
by @myon-bioinformatics on a real iPhone against live `dic.pixiv.net`
(2026-09-24, via a screenshot of Safari shared in this PR's thread; the
iOS/Safari version was not recorded and is not guessed here), which is what
confirmed the `/a/{title}`, `/history/{title}`, and
`/history/{title}/{revision_id}/source` shapes and the `BLEACH/8852559`
example; and (2) **CI** coverage in `.github/workflows/stub-pages.yml`, which
runs Playwright's `webkit` browser under an `"iPhone 13"` **device
emulation** profile — a real WebKit engine, but not real iOS hardware or
Safari. CI emulation is what runs on every `stub-pages` build; the manual
check is a point-in-time confirmation that CI's assumptions about the real
site match reality.

## Local heading-lookup JS (not on Pages)

`makimonolib/static/stub_demo.js` still re-implements
`slugify()` / `lookup_heading()` / `classify_prompt()` in vanilla JS for
local tests. `write_stub_demo_page()` writes that script plus
`{title, slug, body}` corpus JSON. `write_pages()` does **not** copy
those files into `_site/` and does not mount `#stub-demo` on the
published index. The Pages `#wiki` view is the browser Wikipedia MCP
form (plus a pointer to local `GET /wiki`), not that fixtures/stub_front
mock.

A prompt that would trigger a real MCP tool call (mirrors
`MCP_PATTERNS`' tokens and tool names, kept in sync by
`tests/test_stub_pages.py::test_stub_demo_js_mirrors_mcp_patterns_tools_and_tokens`)
is **labelled, never faked**. `tests/test_stub_demo_browser.py` drives
`write_stub_demo_page()` with headless Chromium (same
`pytest.importorskip("playwright.sync_api")` + `browser-test` extra
pattern as `tests/test_browser_fetch_protocol.py`; skips in default
`pytest -q`). With the optional browser extra installed, use the same immutable
BrowserTestKit source as CI for the static server and contrast calculation:

```bash
git clone --filter=blob:none https://github.com/myon-bioinformatics/BrowserTestKit .browsertestkit
git -C .browsertestkit checkout --detach 1af2a9bb099f07c71e02d6865feb8d7a40283198
PYTHONPATH=.browsertestkit uv run --locked --extra test --extra browser-test pytest -q tests/test_stub_demo_browser.py
```

Missing BrowserTestKit in a browser-enabled run is an error, not an extra skip.

## Role split

**Cursor:** compose network, stdlib stub + vendored `markdown.py`,
Actions → Pages, anti-pattern JSONL, `usable_session_id` kept, lite
`cpu-llm` so the stack always starts.

**Claude:** real tiny GGUF overlay + auto-discovery/checksum fetch
script, opt-in workflow_dispatch wiring, a real `/v1/chat/completions`
smoke check (not just `/health`) for both backends, and
`cpu_llm_backend` in the published summary. Accuracy still does not
matter. No second log schema was added.


## Terminal single-CSS page shell

This UI is scoped to this repository (see "Terminal page shell" above for
the implementation). It replaced the multi-file web-ui theme chain with one
stylesheet (`terminal.css`), now generated from PySaiyanWeBoo's `terminal`
theme rather than hand-written here, keeping
semantic HTML, readable output, and desktop/iPhone screenshot regression
coverage (`.github/workflows/stub-pages.yml`'s chromium/webkit screenshot
steps, unchanged by this prototype). `ascii_artist` may enhance text
presentation when available but is not a required UI dependency — it is
not wired into these three surfaces.
