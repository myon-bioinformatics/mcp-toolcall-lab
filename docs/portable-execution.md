# Portable execution, built once

The public `/execution/` page is a consumer of the reusable execution contract,
not a second Python implementation or a hosted backend. The portfolio publishes it at
https://myon-bioinformatics.github.io/tools/#mcp-execution (the standalone export serves the execution page at `execution/`). GitHub Pages serves static files only:
https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages

## One request, explicit capabilities

`lab-execution/1` accepts exactly `schema`, `operation`, and `input`:

```json
{"schema":"lab-execution/1","operation":"trace_summary","input":{"jsonl":"{\"event\":\"tools/call\",\"outcome\":\"success\"}\n"}}
```

- `trace_summary`: browser and Node import the identical JavaScript module.
  Python invokes that same fixed Node command. Counts come from recorded
  `tools/call` outcomes (`success`, `empty`, `error`, unknown), not caller-side
  MCP client events, fabricated model answers, or a second heuristic implementation.
- `adapter_lookup`: Python calls existing `load_adapter_cache` and
  `execute_via_adapter`; Node invokes that fixed Python command. Input is
  `{"selector":{"query":"public-example"}}` or a `position` selector. The
  adapter path is a trusted CLI option, never a request-selected module/path.
  Existing contract 2.0 receipts and whole-cache verification are retained.
  There is no implicit stored-default approximation.
- `source_selection`: browser, Node and the Python bridge use the same
  JavaScript source selection and static summary verification described below.
- The browser cannot invoke Python. It fetches a receipt only for an exact
  request built into the artifact, labels it `delivery_mode=build_artifact`,
  and returns `cache_miss` for any other valid input. No invented evaluation,
  confidence, fallback answer, or successful execution for an unseen request.

The operations return `model_inference_performed=false`. Top-level confidence
is `null`: this tool has no ground-truth calibration. Jev probability fields
already present in logs are extracted separately with their line and original
`prob_source`; they are unverified recorded claims, not confidence in the
analysis. `noul` is a recorded proposition probability, not a generic confidence.
No API keys, paid model, browser Python runtime or external host is needed.

## Reuse without Pages

Requires Python 3.12+ and Node 26+. No Python/npm packages are installed by this
slice. From the repository root (or the extracted `runtime.zip` root):

```sh
PYTHONPATH=src python -S -m makimono.portable_execution < request.json
node src/makimono/static/portable_cli.mjs < request.json
# The adapter is a caller-selected, locally trusted artifact, not user JSON code.
PYTHONPATH=src python -S -m makimono.portable_execution --adapter adapter.json < adapter-request.json
node src/makimono/static/portable_cli.mjs --adapter adapter.json < adapter-request.json
```

The Python bridge uses the locked `cli_args.node_command()` and
`run_command_bytes()` APIs for runtime selection and bounded process execution.
`CLI_ARGS_NODE` explicitly selects a trusted Node executable; without it, the
canonical resolver tries `NODE` and then `node` on PATH. The Node→Python bridge
uses `PYTHON`. Requests cannot change executable selection.
Cross-runtime leaf calls use `--native-only` so they
cannot recurse. The direct module APIs are `execute(request, adapter_path=...)`
and `execute(request, {adapter})`; the browser core exports `executeTrace` and
`fetchBuildReceipt`. MCP-assisted callers can prepare/validate the same envelope
and call the host API. This change does not register a new MCP tool or claim
that an MCP transport was used.

Reuse audit: the existing engine adapter and shared JSONL writer remain owners
of their contracts. Aoi's `fetch_module.py` downloads/verifies pure Python
wheels; it is not an executor and is unnecessary for this stdlib-only path.
Existing source dispatch already has `source_access.Registry`; this fixed-operation
host introduces no competing registry, arbitrary import, package resolver,
model downloader, bundler, or remote execution framework. The bridge follows the
fixed-command JSON pattern of existing Ironmate wrappers. Browser/Node share
one source file, so there is no mirrored log-analysis algorithm to drift.

## Input and evidence boundaries

- JSON envelope: at most 2 MiB on CLI; trace text at most 1 MiB UTF-8 and 10,000
  lines; selectors at most 4096 UTF-8 bytes. Invalid Unicode is rejected.
- Any malformed/non-object JSONL row rejects the entire analysis. No partial
  success is silently returned. Unknown outcomes are counted as unknown.
- Bridge deadline: 15 seconds. The Python bridge uses one shared 4-MiB cap
  across Node stdout and stderr, with the same canonical process runner used
  elsewhere in MAKIMONO. It parses exact response bytes; malformed UTF-8,
  incomplete execution and nonzero exit cannot become successful receipts.
  Node also limits Python stdout/stderr to 4 MiB. These are not OS-level
  isolation/resource guarantees.
- Log SHA-256, request SHA-256, input bytes and line annotations identify the
  supplied evidence. They do not authenticate the producer or verify log truth.
- When `MAKIMONO_LOG` is set, the Python CLI appends `portable/execution`
  through the existing writer without copying raw input. It does not emit a
  false `tools/call` event. Node direct analysis has no implicit file writes.
- Trace analysis stays in the browser. Adapter lookup sends the request SHA-256
  in a same-origin static URL, not raw input. Low-entropy selectors may be
  guessable from that hash. Only static examples/receipts are fetched. Rendering uses textContent, never untrusted innerHTML.
- The build publishes only a generated public example: actual deterministic
  mock catalog function calls recorded through `record_call`, not live MCP,
  network data, private logs or model inference. CLI users own access controls
  when choosing their own caches/logs; this is not a sandbox.

## Docker export and publication

```sh
docker build --file docker/portable-pages/Dockerfile --target artifact \
  --build-arg SOURCE_SHA="$(git rev-parse HEAD)" --output type=local,dest=_portable_site .
# Equivalent source-level export when Docker is not available:
PYTHONPATH=src python -S scripts/build_portable_pages.py \
  --source-sha "$(git rev-parse HEAD)" --out _portable_site
```

Docker's final scratch target contains static files only. No `docker run`,
Compose services, port, daemon, browser inference or model downloads are needed.
Base images use explicit runtime/OS tags; those tags are not immutable digest
pins. `build.json` records the declared source commit, runtime versions and
asset hashes. In CI the declared SHA is the checked-out commit; local callers
must supply the corresponding commit and account for uncommitted edits.
Use a fresh output directory: generation rejects an existing execution/ tree
to prevent stale receipts from leaking across builds. Generated receipts are
snapshots, not latest-live values. Runtime source and
existing vendored dependency licenses and lock are shipped alongside the UI.

The existing `pages.yml` builds and verifies the portable export and publishes
the usage guide through the parent's reusable Pages workflow. The portfolio
publishes the execution tool from its own build. `stub-pages.yml` retains the
separate Docker/MCP smoke and observation artifacts.

Validation: `PYTHONPATH=src python -m unittest discover -s tests -p 'test_portable_execution.py'`.
Docker export itself is a separate required CI job; source-level generation is
not evidence that Docker ran.


## Local source selection (no model execution)

The `source_selection` operation uses the same deterministic JavaScript in browser,
Node and the Python→Node bridge. Input is `{text, keywords, sentence_ids}`; the last
two fields are arrays of IDs returned from analysis, not arbitrary selector code.
Start with empty arrays to obtain lexical keyword hints and original sentences.
The 128 KiB UTF-8 source limit, 1,000-sentence limit and selection limits fail closed.
At most 128 unique hints are shown, in first-occurrence order, with explicit total
and truncation metadata. Their counts still cover the whole supplied source.

Keyword counts and punctuation-based sentence boundaries are heuristics, not Jev
probabilities or evidence of semantic correctness. Confidence remains null. IDs
bind the full source SHA-256 and original UTF-16 code-unit offsets; edits invalidate
old IDs, selections and prepared results. Rendered content is plain text.

Selecting sentences prepares a `lab-summary-request/1` file containing only selected
source evidence and its source identity. This is not generated prose. There is no
LLM runtime connected to Pages and no source upload. The file may contain private
text, so inspect it before sharing it. Fixed build settings are temperature 0,
seed 42, top-p 0.75, repeat penalty 1.0 and the pinned engine's integer top-k
default 40. Prepared requests are not proof of execution; fixed settings do not
guarantee identical text across engines or runtime versions.

## Build-time summaries and incremental inputs

The Docker export starts the existing pinned llama.cpp runtime only during the
build, verifies the pinned public GGUF, and generates a bounded window of declared
public selections. The final artifact contains no model, server or executable
runtime. Browser lookup verifies exact input/selection and full recipe hashes,
original execution provenance and the corresponding content-addressed JSONL log.
Unknown selections return `cache_miss` or `not_generated` with null text/confidence.
See [build-time summaries](build-time-summaries.md) for model/license and limits.

Exporting a full input case saves the complete pasted text and selection to the
user's device. It is never uploaded automatically. Explicitly reviewed cases can
be imported into the [JSONL corpus](summary-corpus.md), deduplicated, archived and
selected in bounded build windows. Only missing exact recipe keys invoke the
model; cache hits retain their original execution and log provenance. Distinct
inputs/selections, not changing the sampler seed, provide corpus diversity.

The same verifier works without Pages or a web server, through both existing
CLI hosts. `--summary-dir` selects local static artifacts out of band and never
performs network or model execution:

```sh
PYTHONPATH=src python -S -m makimono.portable_execution --summary-dir exported/execution < source-selection.json
node src/makimono/static/portable_cli.mjs --summary-dir exported/execution < source-selection.json
```

The Docker BuildKit result cache is local to that builder. Fresh hosted runners
do not automatically recover earlier build caches. Persist/restore an explicitly
reviewed local corpus/result store to continue rounds; no scheduled repository
writes or private-data publication are configured by this change.
