<p align="center">
  <img src="docs/assets/makimono-icon.png" alt="MAKIMONO icon: a white fox holding a scroll that reads MAKIMONO, with the Python logo" width="280">
</p>

# MAKIMONO (巻物)

**Cross-runtime capability integration — Summon the tools you need.**

<p align="center">
  <img src="docs/assets/makimono-concept.png" alt="MAKIMONO concept: a white fox and an orange fox open a glowing scroll. Providers and capabilities (Wikipedia, pixiv Encyclopedia, Wave Tool, engines such as models, browser APIs) feed the scroll, which reuses existing capabilities, connects different environments and calls what is needed when it is needed, across execution environments (browser/Worker, Node.js/Deno, Python, MCP, HTTP, CLI) for consumers (humans, applications, repositories, LLMs)." width="640">
</p>

*Main concept figure. It shows the architectural categories described below, not a claim that every
provider, environment and consumer combination is implemented.*

MAKIMONO is named after the summoning scrolls in NARUTO: call the needed
capability when it is needed, rather than owning or reimplementing every tool.
MAKIMONO connects reusable capabilities across execution environments and
interfaces, without requiring the same language, protocol or engine.

| Axis | Examples |
| --- | --- |
| Capabilities | External JS/Python modules, browser-native APIs, specialized engines, model inference |
| Execution environments | Browser/Worker, Node.js/Deno, CPython/Pyodide, local processes and remote services |
| Connection interfaces | Direct functions and imports, ES-module entry points, CLI, HTTP APIs, MCP and LLM tool-call schemas |
| Consumers and providers | Applications, other repositories, humans and LLMs; an LLM may also provide inference or call tools |

These are architectural categories, not a claim that every combination is
implemented. MCP is one possible interface, not the scope of the project.
A runtime, framework or model engine remains with its provider. MAKIMONO
owns only reusable composition and the connection across an actual boundary.
Native APIs and direct calls take precedence over additional adapters.

This repository began with LLM-to-MCP tool discovery and invocation tests.
Its working scope now also includes useful tools that otherwise live only in
the Portfolio: ordinary callable modules with explicit inputs and results,
usable without that site's routes, profile or page layout. MAKIMONO is the
project's chosen name, replacing the working label Tool Workbench. The GitHub
repository is `myon-bioinformatics/MAKIMONO`, the Python package and PyPI name
are `makimono`, and the command-line tools and environment variables use the
`makimono-` / `MAKIMONO_` prefix. The earlier `mcp-toolcall-lab` identifiers
were removed without compatibility aliases.

The first extracted tool is the [wave workbench](docs/wave-tool.md): SSIS owns
sampling, DRAgoWing owns figures, and PSWB owns the browser controls. This
repository owns only the existing load/retune/reset interaction and its result
assembly. The [in-process session](makimonolib/mcp_inprocess.py) is a
separate callable boundary for protocol messages and tool execution; its
stdlib core can be supplied without optional readers or a model backend.

New entries need a real consumer, reusable behavior and an explicit ownership
decision. The project is not a general-purpose runtime or a new inference
engine: it makes existing capabilities available through the appropriate
execution and connection boundary. API information belongs with the ontology providers, reusable assets
and byte storage with CCCC, and browser operation/test primitives with BTK.
Site-specific content and navigation stay with the site. A direct provider
call does not need a new wrapper, registry, adapter generator or runtime.

### Reusable connections and generated entry modules

MAKIMONO may provide reusable build-time entry-module composition (`.mjs`) when
multiple consumers would otherwise maintain the same connection logic. The
module is a way to summon an existing capability, not another implementation of
it. Use browser-native APIs first and the original provider's exports next.
Use existing build tools for dependency resolution and bundling. A single
consumer's small, specific initializer stays with that consumer until reuse
justifies moving it.

| Responsibility | Canonical owner |
| --- | --- |
| Tool behavior, algorithms, and original exports | Original provider, including external projects |
| Reusable tool composition, entry-module source generation when needed | MAKIMONO |
| Pyodide loading, Python calls and Worker recovery | MAKIMONO `pyodide.python_room_source()` |
| Asset acquisition and pinned source identity | Existing QueRyu, js-adopt and vendor/gh_identity mechanisms |
| Retained bytes, archive selection, restoration and byte verification | CaChereCyCle (CCCC) |
| Generic HTML, CSS, local module links and browser UI bindings | PySaiyanWeBoo |
| Browser operations and runtime evidence | BrowserTestKit |
| Tool placement, presets and final publication | Consuming application |

Use existing dependency locks and asset receipts; do not introduce a second
catalog, package resolver, cache, renderer, player or universal runtime.
Generated modules and related assets can be emitted at build time and restored
from a verified cache when the existing contract permits it. The declared
source/build inputs and the expected output bytes are distinct evidence. No general package resolver or synchronization system is implemented here.
The first optional asset recipes are [Tone.js and ExcelJS browser ES modules](docs/browser-modules.md); the existing player and independent Office oracle remain with their providers.
🧮 Temml, 🏹 Flechette, 🔢 numpy-ts, 🤗 Transformers.js (with its ONNX Runtime engine), 🦆 DuckDB-Wasm and 🎨 Shiki are delivered by the same builder; the guide says what each lane does and does not show.
Python can also [call a trusted local ES-module function through Node](docs/node-esm.md), using the locked CLI provider rather than another launcher.
The same guide covers [Pyodide room composition](docs/browser-modules.md#pyodide-room-composition):
PSWB assembles the UI and shared Worker transport with the canonical MAKIMONO
runtime source. Runtime acquisition and engine execution remain separate.

### Rich Markdown: provider source of truth

[`render_sources.json`](makimonolib/render_sources.json) is the build-time
declaration of the rich Markdown capability: canonical repository, module,
public exports and the exact source files needed by each selected provider.
The recipe identifies required and optional providers. A host-local entry
uses the host's own checkout, rather than recursively fetching PSWB or pinning
it to the declaration that PSWB itself consumes.

PSWB reads this definition during source staging and uses its existing
gh_identity source verification and HTML build. Markdown owns document
structure, fenced input and bounded TOON dispatch; the official codec owns
TOON decoding; the math and figure providers own their respective data and
validation. PSWB owns HTML placement, CSS and the host document. MAKIMONO
does not import or wrap PSWB to render rich Markdown.

TOON authoring uses one display-name key, such as `math:` with its formula
below it. The host registers that name once; `renderer` and `value` are no
longer repeated in each document. The Markdown source declaration and the
packaged Markdown snapshot use the same verified revision.

Build source with Markdown's `section`, `table`, `details` and `code_block`
helpers. Its `markdown_to_html` also handles explicitly trusted authored
`markdown="1"` containers together with specialist fence callbacks, preserving
the completed callback HTML. The host then embeds that finished HTML; ordinary
conversion continues to escape raw HTML unless the caller enables `raw_html`.

The math entry records the current presentation MathML provider
(`pswlib.mathml`); a separately established math library can replace that
source definition without requiring PSWB to reimplement its algorithms.
Only selected source files are staged; no registry-driven arbitrary imports,
new dependency resolver or second renderer. Source definitions and retained
vendor bytes have different purposes: existing vendor.lock.json still verifies
the actual files used by MAKIMONO's other features.

The experiments below describe existing capabilities and their limits; their
presence does not make this repository the canonical owner of every operation.
Routing, compression, statistics and observation caches require their own
provider review before relocation. The earlier adaptive-inference proposal in
[Issue #147](https://github.com/myon-bioinformatics/MAKIMONO/issues/147)
remains a research proposal, not the admission rule for reusable tools.

- [Implemented lanes and their limits](#implemented-lanes-and-their-limits)
- [What “adapter” means here](#what-adapter-means-here)
- [Quick start](#quick-start)
- [Offline replay and observation-cache reuse](#offline-replay-and-observation-cache-reuse)
- [Clients, traces, and source reuse](#clients-traces-and-source-reuse)
- [Tests and optional experiments](#tests-and-optional-experiments)
- [Documentation and next steps](#documentation-and-next-steps)

## Implemented lanes and their limits

| Lane | Implemented now | Important boundary |
| --- | --- | --- |
| Reusable assembled tools | Wave workbench with `load`, `view`, `retune` and `reset` | Uses SSIS and DRAgoWing supplied by the caller; contains no waveform engine, renderer or browser runtime. |
| MCP protocol and tool calls | FastMCP Streamable HTTP, one package server, curl/httpx/SDK tests, LibreChat/Open WebUI integration, correlated JSONL traces | Three tools are deterministic mocks; Wikipedia and pixiv tools perform real public HTTP access when called. |
| Avoiding a selector-LLM call | Typed Jev routing decisions and an assisted executor with confidence/policy fallback; direct GitHub (`McpClient`) calls and injected Wikipedia/mock calls | Skipping the downstream selector is not “zero inference”: the decision backend may itself run a model. It is not a general execution planner. |
| Fetch once, inspect locally | HTML snapshots, hash-checked extraction, constrained selectors, offline CSS inspection; Wikipedia/pixiv article reuse | Source retrieval and cached extraction are not model inference. A snapshot is not a browser DOM or proof of source authenticity. |
| Reusing engine observations | `EngineSpec`, `DistilledAdapter`, caller-supplied observations, JSON export/load with a canonical SHA-256 checksum, keyed lookup | Despite the API name, this does not train/distill weights, quantize a model, launch Hugging Face/Docker engines, or execute their model weights. |
| Reducing history work | Conservative compaction, provenance kept out of model messages, numeric history-growth telemetry, a separate real-GGUF benchmark path | Compaction can decline reduction to preserve user instructions. Character estimates are not measured tokens; the optional benchmark reports actual server usage. |

These are related modules and experiments, **not one end-to-end adaptive runtime**.
The default test lane uses fixtures, mocks, and local servers rather than live
external services. Optional network/model lanes are separate; installing the
package or reading a source specification is not evidence that a real model ran.

### What “adapter” means here

- **Source adapters** normalize retrieval/extraction and retain provider-specific
  errors, pagination, version, and provenance. The registry lives in
  [`source_access.py`](makimonolib/source_access.py); the provider modules
  live under [`adapters/`](makimonolib/adapters/). They do not automatically
  register every operation as an MCP tool.
- **Judgment backends** implement the `Backend.answer()` boundary for fixture,
  TypeSafe-mock, or injected OpenAI-compatible transports. `prob_source` keeps
  fixture values, self-reported model confidence, and other probability sources
  distinct. [`jev_router.py`](makimonolib/jev_router.py) decides;
  [`jev_assisted.py`](makimonolib/jev_assisted.py) executes or falls back.
- **Engine observation adapters** store a specification and supplied observations
  in [`engine_adapter.py`](makimonolib/adapters/engine_adapter.py).
  `DistilledAdapter` is the current artifact/API name, not proof of learned-model
  distillation, a LoRA/PEFT adapter, or a portable replacement for an upstream model.

The engine-cache API performs only an exact stored-key lookup.
`execute_via_adapter()` returns `cache_miss` for an unknown selector, even when
a default observation exists. A literal default selector is itself an observation.
`device_used` is unknown; `device_requirement` records the upstream declaration.
`runtime_bounds` are metadata, not enforced limits. SHA-256 checks consistency,
not producer authenticity. No inference is performed.

The planned contract in [#147](https://github.com/myon-bioinformatics/MAKIMONO/issues/147)
separates cached observations, actual model inference, and approximation/retrieval;
adds explicit miss/unsupported results and measured backend/device provenance;
and only then expands CPU execution, cache/recomputation, and optional optimizers.
Model-weight distillation and quantization remain distinct from today's
observation-cache implementation.

## Portable input-first execution

Docker can export a static `/execution/` application without keeping a container
running. Browser and Node share one log-analysis implementation; Python uses it
through the same JSON contract, while Node delegates verified observation replay
to the existing Python adapter. Unknown inputs never receive invented results.
[Contract, CLI reuse, evidence limits and Docker build](docs/portable-execution.md).
🔌 The portfolio builds both pages from `main` at its deploy time (🔌 MCP 実験室: `tools/mcp/` and `tools/mcp/execution/`); this repository's Pages is its usage guide.

## Quick start

### Requirements

- Python **3.12+**. Exact dependency versions are recorded in `uv.lock`; the
  Playwright `pyee` 15 override requires Python 3.12 or newer. Implementation
  and the main pytest suite follow the newest Python 3.x (3.15 today), which
  is also recommended for this package. The [main CI result parity job](.github/workflows/ci.yml)
  checks a representative result on Python 3.12 by SHA-256 comparison against 3.15.
- The default Python library has no runtime dependencies. FastMCP, MCP, and Pydantic are installed only with the `mcp` extra (also selected by `test`); see [`pyproject.toml`](pyproject.toml).
- `[tool.uv] override-dependencies` lifts upstream Gradio/Playwright caps for
  `pillow`, `safehttpx`, `tomlkit`, and `pyee`. Overrides replace upstream
  Requires-Dist for locking; remove each when upstream metadata permits the fixed
  version. Use the locked uv commands below when those optional lanes are needed.
- Keep this package in its own environment, separate from Open WebUI's environment.
- Docker, browser tooling, Gradio, model weights, and external credentials are
  needed only for their respective optional lanes.

For library use, install with `pip install -e .`; Markdown, browser tools and
Pyodide source generation do not need the MCP SDK. To start the HTTP MCP server,
explicitly select the extra:

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e '.[mcp]'
python -m makimono
```

If activation is unavailable, use `.venv/bin/python` directly. The server exposes
Streamable HTTP at `http://127.0.0.1:8000/mcp`; it is not a chat UI. In a second
terminal with the same environment, exercise a deterministic mock:

```bash
fastmcp list http://127.0.0.1:8000/mcp --json
fastmcp call http://127.0.0.1:8000/mcp find_municipalities query=Exampleville --json
scripts/mcp_curl_smoke.sh
scripts/mcp_fastmcp_cli_smoke.sh
```

The current shared catalog has seven tools:

- Offline mocks: `find_municipalities`, `find_transaction_prices`, `find_stations`.
- Real Wikipedia HTTP: `fetch_wikipedia_section`, `fetch_wikipedia_article`.
- Real public pixiv Encyclopedia HTTP: `fetch_pixiv_dictionary_section`,
  `fetch_pixiv_dictionary_article`.

The three mock tools run offline. The Wikipedia and pixiv Encyclopedia tools
access their respective public sources when called. See
[`catalog.py`](makimonolib/catalog.py) for the shared catalog.

On another host, install the project from its checkout with `pip install '.[mcp]'`
and start it with `python -m makimono`. The package includes the locked Markdown parser.
The Docker stacks use the same package via [docker/Dockerfile.mcp](docker/Dockerfile.mcp).
Set `MCP_HOST=0.0.0.0` only when a trusted client must reach it across network
namespaces. The lab server has no authentication by default.

## Offline replay and observation-cache reuse

### Select and replay recorded fixtures

From a source checkout, these entry points can run with the standard library
alone. They do not call a provider or load a model:

```bash
PYTHONPATH=. python -S -m makimonolib.prompt_experiment replay --case 'available*' --list
PYTHONPATH=. python -S -m makimonolib.prompt_experiment replay --out test-results/prompt-experiments.jsonl
PYTHONPATH=. python -S -m makimonolib.jev_shim replay --case 'noul*' --exclude '*malformed*'
```

Repeated `--case` rules are ORed over record IDs; `--exclude` applies afterward.
Fixtures are one JSONL ledger per independent replay family, supplied with
`--fixtures PATH.jsonl`. Selection is case-sensitive; duplicate IDs, invalid
records and symlink inputs are rejected. `--list` reads and validates the ledger
but never resolves secondary sources, replays, or writes an audit; it cannot
be combined with `--out`. Input/selection errors return 2; existing replay verdict
codes remain 0/1. The prompt replay distinguishes raw argument-schema validity
from server acceptance. Fixtures describe their recorded catalog, not necessarily
the current seven-tool server. Comparison JSONL is not an HTTP/MCP wire log.

For new collections of independently replayable records, prefer JSONL rather
than one JSON file per case. Retain single-object configuration, protocol JSON,
lockfiles and immutable historical evidence in their declared formats; do not
rewrite their hashes or add a compatibility copy merely for migration.

### Store and reuse a known observation

This is an **observation-cache example**, not model inference. It uses a known
key and never loads weights, starts Docker, or contacts Hugging Face:

```python
from pathlib import Path
from makimonolib.adapters.engine_adapter import (
    distill_engine_adapter, execute_via_adapter, export_adapter_cache,
    extract_engine_spec, load_adapter_cache,
)

spec = extract_engine_spec(
    engine_name="recorded-example",
    source_type="local",
    repo_or_image="fixtures/recorded-example",  # metadata only; not opened
    revision_or_tag="fixture-v1",
)
adapter = distill_engine_adapter(
    spec, {"known-input": {"evaluation_score": 0.25, "source": "fixture"}},
)
path = export_adapter_cache(adapter, Path("test-results/observation-adapter.json"))
restored = load_adapter_cache(path)
result = execute_via_adapter(restored, {"query": "known-input"})
assert result["evaluation"]["source"] == "fixture"
```

Do not interpret the elapsed lookup time as model latency or the declared device
as a measurement. See the limitations above and the
[cache integrity contract](docs/source-adapters.md#cache-checksum-contract-and-compatibility).

## Clients, traces, and source reuse

### LibreChat and Open WebUI

In Open WebUI, add an **MCP (Streamable HTTP)** connection, not OpenAPI:

| Client location | MCP server URL |
| --- | --- |
| Same host | `http://127.0.0.1:8000/mcp` |
| Docker client, server on host | `http://host.docker.internal:8000/mcp` |
| Another VM or compose service | `http://<mock-hostname>:8000/mcp` |

Use the correct bind address/network route. The lab server has no authentication
by default; do not expose it as a public service. For LibreChat, run
`python -m makimono` and use
[`examples/librechat.mcp.example.yaml`](examples/librechat.mcp.example.yaml) against
the same endpoint rather than starting a second independent mock.

```bash
python -m makimonolib.frontends
python -m makimonolib.chat_ui describe openwebui
# With the real UI running and browser-test dependencies installed:
python -m makimonolib.chat_ui send --client openwebui --url http://127.0.0.1:3000
python -m makimonolib.chat_ui send --client librechat --url http://127.0.0.1:3080
```

The client definitions in [`frontends.py`](makimonolib/frontends.py) are
the shared selector/authentication source. A product conversation ID resumes a
product conversation; a lab `chat_*` ID is a trace pin, not a product session ID.

### Trace what actually happened

Set `MAKIMONO_LOG=toolcalls.jsonl` before starting the server. Direct MCP calls
and chat-simulated calls share JSONL records, distinguished by correlation
metadata. Protocol events, durations, call outcomes, and chat/call IDs can be
joined with the OpenAI mock's wire projection:

```bash
python -m makimonolib.trace_probe kinds
python -m makimonolib.trace_probe --chat-id chat_lab1 \
  --mcp-log test-results/mcp-toolcalls.jsonl \
  --openai-log test-results/openai-mock.jsonl
python -m makimonolib.history_growth test-results/openai-mock.jsonl
```

An empty successful result (`[]`) is not an error. Unknown tools, invalid
arguments, and timeouts are errors. FastMCP's CLI may reject an unknown name
before it reaches the server. `chat_sim.py` models generic OpenAI-compatible
`tool_calls`/`tool` messages, not a product's database or actual UI behavior.
See [conversation identities](docs/conversation-urls.md),
[history telemetry](docs/history-growth-telemetry.md), and
[anti-patterns](docs/antipatterns.md).

### Reuse retrieved content

The stdlib source registry offers offline `html/extract` and `css/inspect`, plus
explicitly network-enabled Wikipedia operations and an optional trusted
Niconico binding. It does not automatically expose a generic network MCP tool.
Use saved snapshots for repeated selector/extraction work; changing a selector
does not fetch linked resources. The explicit capture CLI, snapshot validation,
network opt-in, and extraction limits are documented in
[Source access](docs/source-access.md).

### Static Pages versus local execution

The [Tool Lab on the portfolio](https://myon-bioinformatics.github.io/tools/#mcp) is a static
workspace/report, not a hosted Python inference service. Its tool catalog is
generated from the shared Python catalog; the `#wiki` panel is a browser
Streamable HTTP MCP client of the Wikipedia-only Deno server (`POST /mcp`;
set `MAKIMONO_PAGES_MCP_URL` when publishing). The `#pixiv` panel
extracts pasted revision source offline; it does not fetch the live article
like the Python tools. The local `/wiki` endpoint is a separate stub:

```bash
python -m makimonolib.stub_front turn --heading Exampleville
python -m makimonolib.stub_front serve --port 8765
python -m makimonolib.stub_front pages --out _site --last-run test-results/last-run.json
```

Pages also publishes repository diagnostics (🩺 the `#diagnostics` panel of the same page), 🤝 an in-page MCP server to try the protocol on (the `#protocol` panel, PySaiyanWeBoo's MCP lab; nothing is sent) and build/run identity. The UI shell
is pinned from PySaiyanWeBoo; tool execution, fixtures, traces, and protocol behavior
remain owned here. See [Pages/stub boundaries](docs/stub-pages.md),
[local stub roadmap](docs/stub-front-roadmap.md), and the separate
[Wikipedia-only Deno MCP deployment](docs/wikipedia-mcp-deploy.md).

A page that runs Python itself (Pyodide) has no socket to listen on. [`mcp_inprocess.py`](makimonolib/mcp_inprocess.py)
is MCP without HTTP for that case: `Session` answers initialize, ping, tools/list and tools/call in one process, with the same
refusals (an unlisted tool or arguments against the `inputSchema` are `-32602`; a tool that ran and failed is `isError`), is its
own client, and keeps the JSONL trace. The host registers its tools and injects the transport (`browser_tools(get)` gives this
repository's readers that a browser can use). Around a model it offers only the tools a judgment backend picks and refuses a
call that was not offered. Stdlib only; the portfolio's 💬 chat runs it for `/mcp` and `/ask`.

The public municipality examples use fictional Exampleville / Example Region
(code `90001`), not a user location. Live Wikipedia starts with an empty title;
offline article fixtures are synthetic.

## 🎞️ Browser evidence

![Stub Pages (home, wiki, pixiv, diagnostics) and the portable execution page in Chromium](docs/evidence/browser.gif)

🗓️ 2026-11-07 · 🧭 Chromium 153 · 🐧 Linux · 🎞️ 2026-11-29 (Chromium 158) · receipt [`docs/evidence/browser.json`](docs/evidence/browser.json)

| 🧪 Suite | ✅ | 📝 |
| --- | ---: | --- |
| `test_browser_fetch_protocol.py` · `test_stub_demo_browser.py` | 8 | |
| `test_portable_*.py` · `test_incremental_summary_build.py` | 202 | |
| `scripts/check_portable_browser.py` | ✅ | without `--require-generated` (see below) |
| `scripts/wikipedia_article_screenshot.py` (offline fixtures) | ✅ | |
| `test_gradio_galleria.py` · `test_streamable_http_protocol.py` | 14 | |
| 🎞️ evidence GIF shots | 7 | |

🚫 Not run here (Docker unavailable): the GGUF / llama-server build of the portable site, `stub_pages_smoke`, and the Open WebUI / LibreChat `real_chat_ui` suite. Firefox / WebKit not installed.

🔁 Re-record (every page is self-contained; the `#diagnostics` panel and the stub pages' `terminal.css` come from the pinned PySaiyanWeBoo dependency in the `test` extra — `scripts/build_terminal_css.py` regenerates the stylesheet):

```sh
PYTHONPATH=. uv run --locked --only-group pages python -m makimonolib.stub_front pages --out /tmp/site
PYTHONPATH=. uv run --locked --only-group pages python -m makimonolib.makimono_repository_diagnostics /tmp/site
PYTHONPATH=. python -S scripts/build_portable_pages.py --out /tmp/site/MAKIMONO --source-sha "$(git rev-parse HEAD)"
uvx --from git+https://github.com/myon-bioinformatics/BrowserTestKit evidence-gif docs/evidence/browser.gif --serve /tmp/site --force   # 🧾 plan: browser.json
```

## Tests and optional experiments

### Default regression suite

```bash
pip install -e '.[test]'
python -m pytest -q
# Reproduce the pinned CI dependency set with uv:
uv run --locked --extra test pytest -q --junitxml=reports/pytest.xml
```

The default lane uses fixtures/mocked external access and local protocol servers.
A passing fixture test is not live-provider or real-model evidence. CI uses
change detection, so documentation-only changes may skip heavier product jobs.
See [Python/JUnit evidence](docs/python-junit-ci.md) and
[vendor automation](docs/vendor-automation.md).

### Actual browser and product integration

```bash
pip install -e '.[test,browser-test]'
playwright install chromium
uv run --locked --extra test --extra browser-test pytest -q tests/test_browser_fetch_protocol.py
```

That browser test proves same-origin HTTP/MCP access, not a chat UI. Both Docker
lanes exercise real product input/Send and capture traces. Open WebUI asserts the
full tool-call wire, ID correlation, and rendered result; LibreChat records a
successful MCP return or a classified anti-pattern. They use separate stacks:

```bash
# LibreChat
mkdir -p test-results
docker compose -f docker/librechat-smoke/docker-compose.yml up --build -d
LIBRECHAT_BASE_URL=http://127.0.0.1:3080 \
  MAKIMONO_LOG=$PWD/test-results/mcp-toolcalls.jsonl \
  OPENAI_MOCK_LOG=$PWD/test-results/openai-mock.jsonl \
  uv run --locked --extra test --extra browser-test pytest tests/real_chat_ui/test_librechat_docker.py -v

# Open WebUI
docker compose -f docker/openwebui-smoke/docker-compose.yml up --build -d
OPEN_WEBUI_BASE_URL=http://127.0.0.1:3000 \
  MAKIMONO_LOG=$PWD/test-results/mcp-toolcalls.jsonl \
  OPENAI_MOCK_LOG=$PWD/test-results/openai-mock.jsonl \
  uv run --locked --extra test --extra browser-test pytest tests/real_chat_ui/test_openwebui_docker.py -v
```

These tests are skipped when their UI URL is unset. Docker services use service
DNS, not host-loopback addresses. The dedicated workflows retain logs and trace
artifacts. See [LibreChat notes](docs/librechat-mcp-notes.md) and
[Open WebUI notes](docs/openwebui-mcp-notes.md). Wikipedia screenshots, static Pages
screenshots, and opt-in live pixiv captures are separate evidence lanes; skipped
or failed live captures do not establish success.

### Real-model and compute-reduction experiments

The [compaction GGUF benchmark](docs/compaction-gguf-benchmark.md) has a separate
path that runs a pinned, hash-checked SmolLM2 GGUF with a pinned llama.cpp server.
It compares original/compacted requests using real server token usage and local
HTTP latency, with narrow synthetic quality checks. This is distinct from the
observation-cache adapter. Using an already-quantized GGUF does **not** mean this
repository quantized or distilled the model.

Conservative compaction may deliberately retain the original history, especially
when removing prior user instructions would be unsafe. Read
[compaction safety](docs/compaction-safety.md) before interpreting reductions.
Do not generalize fixture accuracy, cache lookup timing, character estimates, or
one model/device result into universal quality or GPU-replacement claims.

Jev paths also distinguish offline replay, injected/mock transports, and explicit
live experiments. The actual TypeSafe `/v1/systemone` wire and the separate
OpenAI-compatible JSON-schema adapter are not interchangeable. Self-reported
confidence is not a calibrated probability. See
[backend contracts](docs/jev-backend.md), [router semantics](docs/jev-router.md),
[offline benchmark](docs/jev-benchmark.md), and
[live benchmark requirements](docs/jev-live-benchmark.md).

### Optional local Galleria

```bash
uv sync --locked --extra test --extra galleria
uv run --locked --extra test --extra galleria python -m makimonolib.gradio_galleria
```

Run from a source checkout because the vendored ASCII/Markdown helpers are
required. This localhost-only editor/viewer needs no model, GPU, or MCP server.
It uses local filesystem paths and is not a public file service. Its dedicated
workflow checks lockfile consistency with `uv lock --check`, imports Gradio and
FastMCP, and tests UI/HTTP behavior plus MCP Streamable HTTP in the same
environment. It preserves the `galleria-junit` artifact separately from the core
test lane. `uv pip check` can disagree with the overridden upstream metadata;
lock consistency and the exercised UI behavior are separate checks.

## Documentation and next steps

- **Sources and adapters:** [Source access](docs/source-access.md),
  [source adapter ownership/cache integrity](docs/source-adapters.md),
  [Wikipedia](docs/wikipedia-tool.md),
  [pixiv fixture contract](docs/pixiv-source-fixture-contract.md),
  [pixiv normalization](docs/pixiv-markup-normalization.md).
- **Routing and judgments:** [Jev wire/calibration](docs/jev-shim.md),
  [backend contracts](docs/jev-backend.md), [router](docs/jev-router.md),
  [GitHub routing](docs/jev-github-routing.md),
  [direct Wikipedia/mock routes](docs/jev-family-direct.md).
- **MCP and UIs:** [LibreChat](docs/librechat-mcp-notes.md),
  [Open WebUI](docs/openwebui-mcp-notes.md),
  [Open WebUI schema notes](docs/openwebui-schema-notes.md),
  [GitHub operations MCP](docs/github-ops-mcp.md),
  [chat/stub contract](docs/chat-stub-contract.md).
- **Software versions and trust:** [Pinned component snapshot](docs/software-components.md),
  [runtime trust receipts](docs/runtime-trust.md).
- **Evidence and reproducibility:** [Anti-pattern catalog](docs/antipatterns.md),
  [conversation URL identities](docs/conversation-urls.md),
  [history telemetry](docs/history-growth-telemetry.md),
  [compaction benchmark](docs/compaction-gguf-benchmark.md),
  [CI/JUnit](docs/python-junit-ci.md), [vendor updates](docs/vendor-automation.md).

The next Adaptive Inference increments are tracked in
[#147](https://github.com/myon-bioinformatics/MAKIMONO/issues/147):

1. Make observation/cache semantics explicit, remove misleading success/device
   reporting, and distinguish miss/unsupported/error from evaluated results.
2. Add a narrow optional real CPU backend to the engine-adapter contract, with
   pinned inputs and measured correctness, latency, memory, and actual-device
   evidence.
3. Evaluate exact-cache invalidation, retrieval/selective recomputation, and
   backend-native cache reuse without conflating them with inference.
4. Explore optional quantization/optimization and capability/budget-aware
   CPU/GPU/NPU planning; validate each supported model/device and quality trade-off.

These are planned phases, not guarantees about today's API. Keep tests and
receipts for cached replay, approximate results, and actual model execution
separate, and preserve an explicit fallback when a route is unsupported.

## Focused test discovery

See [standard-library discovery commands](docs/unittest-discovery.md) for
validated `python -S -m unittest discover` recipes, filename/name filtering,
and the boundary with the full pytest suite.

### Public Python API

Use `import makimono` from the checkout or installed wheel. The public entry is `makimono.py`; implementations and resources live in `makimonolib/`. Import public functions directly, for example `from makimono import call_node, entry_module, prepare_model_file`. Importing the public module does not initialize MCP, launch a process, or access the network. CLI implementation modules use `python -m makimonolib.<module>`; `python -m makimono` starts the MCP server explicitly after installing `.[mcp]`.
