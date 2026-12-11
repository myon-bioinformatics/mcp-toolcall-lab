# Optional browser modules

MAKIMONO provides the build-time connection to original browser modules, not
their engines. Nothing is loaded by the default Python package or generated
into Git. The build uses the existing Tone.js/esbuild dependency snapshot from
[PSWB's studio-audio recipe](https://github.com/myon-bioinformatics/PySaiyanWeBoo/tree/a13b029d159bc381e8fea7b4c0ab09d3f5c9834c/tools/build/studio-audio).
The exact ExcelJS npm release is the one in
[Ironmate's existing lock](https://github.com/myon-bioinformatics/Ironmate/blob/83e3466785ea9408de9ffa755b8183341b092abc/package-lock.json).
Ironmate's native OOXML implementation and Node ExcelJS oracle remain there.

## Pyodide room composition

`makimono.python_room_source()` is the canonical source of the browser
Python room. It owns Pyodide loading, source installation, module import,
keyword calls, shared boot, explicit recovery and Worker/Blob cleanup. PSWB
owns generic `startTask`/`workerClient` transport and the lab/chat DOM. The
room uses the caller's `workerClient` binding, without importing a UI package
or keeping a second implementation of the transport.

```python
from makimono import entry_module
from makimono import python_room_source

source = entry_module(
    {"./vendor/pswb/js/async-task.js": ("workerClient",)},
    python_room_source(),
)
```

This generates a module exporting `PYTHON_ROOM` and `pythonRoom`. Generation
uses only Python's standard library. Importing the generated module starts no
engine: `room.boot()` starts one module Worker; `room.call()` requires a
successful boot. A lost Worker rejects pending work and notifies `onLost` once.
The next explicit boot creates a fresh room; commands are never replayed.
`room.close()` releases the Worker without reporting a spontaneous loss.

PSWB calls the canonical source when composing a `pylab` or Python-backed chat.
Its `pswlib.browser.python_room_source(module_base=...)` combines this body
with an imported shared transport, or inlines that transport when `module_base`
is absent. The host owns runtime/source URLs and serving the matching assets.
Ordinary HTML generation and `write_js()` do not load this optional assembly.
The old Python exports from PSWB's `async-task.js` are removed; that asset
contains only generic browser task/Worker transport.

The provider was moved from PSWB revision
`add9ef878099ac3c52e73af545294e6bd45937c3`. PSWB distributes a byte-identical,
SHA-locked copy and its license rather than maintaining a second runtime.
Lifecycle regressions live in `tests/test_pyodide.py`; UI integration and
browser/BFCache coverage remain with PSWB and the consuming Portfolio.

### NumPy in the browser: Pyodide's own build

NumPy has no ESM distribution of its own; the browser route is the official
Pyodide distribution (native ESM `pyodide.mjs` plus its NumPy package). No
NumPy bundle is built here, and the stdlib `numpy_min` stand-in is retired
fleet-wide. Ask the room for the package; it is loaded from the same `runtime`
folder before your sources are imported:

```js
const room = pythonRoom({runtime: "./pyodide/", sources: "./py.json", module: "calc", packages: ["numpy"]});
await room.boot();   // Pyodide, then numpy, then the sources; nothing starts before boot()
```

`packages` defaults to `[]`; the names are Pyodide package names and are passed
unchanged to `pyodide.loadPackage`. The host serves the matching Pyodide files.

That is the route for **Python** code. 🔢 JavaScript-side code (an entry body, a
Node build step) that needs the same arithmetic without booting Pyodide uses
[numpy-ts](#-numpy-ts-numpys-api-as-one-module), NumPy's API as one ES module.

## Python entry point

The same stdlib-only Python helper works for a native browser ESM or the
generated module below. The asset is supplied by the caller; the helper
does not build, acquire or run it.

```python
from makimono import await_, entry_module, js

root = js.document.getElementById("chart")
traces = [{"type": "bar", "y": [3, 5, 8]}]
layout = {"title": {"text": "測定結果"}}

source = entry_module(
    {"./plotly.min.mjs": ("newPlot",)},
    await_(js.newPlot(root, traces, layout)),
)
```

Write this source as an `.mjs` file, or use PSWB's existing module_script()
for explicit HTML integration. Python generates native static imports from
the declared exports; the browser resolves them before executing the body.
There is no Node requirement for Python source generation
or the use of a browser-compatible module. Python variables and ordinary
lists/dictionaries compose the arguments; symbolic calls describe the work
that will run in the browser. No raw JavaScript strings or `consts` mapping
are needed for this example. A caller-authored body remains available for
event handlers, control flow and exports. This is not a
Python-to-JS interpreter or an arbitrary Node-API translator. Browser
compatibility and any additional Worker/WASM/assets remain provider contracts.

### Compose more than one module in the same entry

Declare local module specifiers and the required exports in one dictionary.
A list or tuple binds the original names; a nested dictionary maps export
names to local aliases (for example `{"default": "Plotly"}`). No handwritten
`await load()` or destructuring is needed. The browser eagerly loads only
the declared modules. This is native ESM, not tree-shaking of served files.
No registry, additional package, or per-library runtime wrapper is required.

```python
from makimono import await_, entry_module, js, new

source = entry_module(
    {"./exceljs.mjs": ("Workbook",),
     "./plotly.min.mjs": ("newPlot",)},
    await_(js.newPlot(js.root, [{"type": "bar", "y": js.values}], js.layout)),
    data={"sheet": "測定値", "values": [3, 5]},
    consts=dict(
        book=new(js.Workbook),
        sheet=js.book.addWorksheet(js.input.sheet),
        values=js.sheet.addRow(js.input.values).values.slice(1),
        root=js.document.getElementById("chart"),
        layout={"title": {"text": "測定値"}, "height": 280},
    ),
)
```

Static entries reserve `input` and `JSON`. Local bindings must be nonreserved
ASCII JavaScript identifiers; duplicates and invalid declarations are rejected
in Python. Export names and paths are escaped for module and inline HTML use.
Missing actual exports fail at native module link time. The optional
Chromium lane checks ExcelJS-to-Plotly data transfer with the declared static
imports and the identity of both delivered assets across two widths and themes.

For conditional or event-driven loading, pass a single specifier and call
`load()`, or use a name-to-specifier dictionary and call `load("sheet")`.
The lazy forms also reserve `load` and, for named entries, `modules`,
`Object` and `TypeError`.
An unknown or non-string name rejects before an import; explicitly named
`__proto__` is an ordinary key. The ExcelJS round-trip test verifies named
lazy import, alias identity and rejection of unknown names separately.
Async library operations still need their own `await` where applicable.

### Declare constants in Python

The optional `consts` dictionary emits native `const` declarations in insertion
order, after imports and JSON input and before the authored body. Plain Python
values (including strings) are serialized as JSON data, not executed. Use
symbolic expressions such as `new(js.Workbook)` or `js.document.getElementById("chart")`.
Expressions can refer to imported names, `js.input`, or previous declarations;
`await_(js.someAsyncFunction())` uses native top-level await. Later
declarations are not reordered or resolved automatically. A declaration
cannot reuse an imported or generated binding name. JSON follows JavaScript
numeric precision and rejects nonfinite numbers; `const` is not deep freezing.

The helper does not parse or evaluate JavaScript, and expressions and the
authored body must be trusted code. The expression wrapper rejects empty
expressions and inline script end/comment markup; this is not a sandbox or a
JavaScript syntax validator. Browser-dependent work still runs in the browser,
and the browser reports invalid expressions and forward references.
PSWB retains all HTML assembly. The existing optional browser lane uses
the declarations in Plotly/ExcelJS, fflate and 3Dmol rather than a second
code-generation path.

### Python-style symbolic calls

```python
from makimono import await_, entry_module, js

source = entry_module(
    {"./plotly.min.mjs": ("newPlot",)},
    await_(js.newPlot(
        js.document.getElementById("chart"),
        [{"type": "bar", "y": [3, 5, 8]}],
        {"title": {"text": "測定結果"}},
    )),
)
```

`js.name` refers to a browser binding; attributes, calls and indexing
compose native JavaScript expressions without evaluating them in Python.
Use `new(js.Workbook)` for constructors and `await_(...)` for native await.
Arguments may contain Python lists, tuples and string-keyed dictionaries
with nested symbolic expressions. Computed property keys preserve
`__proto__` as data. Strings remain data, not executable expressions.
A single expression or a list/tuple of expressions is an ordered entry body;
ordinary authored text remains available for control flow, exports and other
constructs. Use `JSExpr` only for explicitly trusted expressions that cannot
be written as symbolic calls (e.g. arrow functions). For a JavaScript property
that collides with a Python attribute such as `source`, use `expr["source"]`.
Python truth tests, comparisons, iteration and keyword arguments are not JavaScript
semantics and are rejected; references are resolved by the browser, not
Python. A Python variable assigned an expression does not create a JavaScript
binding: use `consts` when a result must be evaluated once and reused.
There is no transpiler, interpreter, AST inspection or per-library adapter.
The existing browser tests exercise the same entry with Plotly/ExcelJS,
fflate and 3Dmol; PSWB continues to handle HTML embedding.

## Build

Use Node 26 (the existing Tone build floor) and Python 3.12+.

```sh
npm ci --prefix tools/build/browser-modules --ignore-scripts
python -S tools/build/browser-modules/build.py tone /tmp/assets
```

Tone keeps the existing Synth/start/now/getContext contract and single
`tone-studio.min.js` ES module. 🎛 It also registers the studio voices (`VOICES`
in `build.py`): `voices` maps a name to its icon, the Tone instrument the module
exports (`Synth`, `Sampler`) and its options — 〰️ sine, 🔺 triangle,
🟥 square, 🪚 sawtooth and the sampled voices below. The receipt lists the same
`voices`, so a page can offer them before Tone loads; PSWB's player builds the
one a caller names and waits for `loaded()`.

🎼 A sampled voice plays real recordings (`SAMPLED` in `build.py`): one `.mp3`
per note from
[nbrosowsky/tonejs-instruments](https://github.com/nbrosowsky/tonejs-instruments)
at a fixed commit through js_adopt, every Git blob pinned (`Cs4.mp3` plays
C♯4 = D♭4; Tone's Sampler plays a recorded note as recorded and re-pitches the
nearest one for the rest). Its edits are CC-BY 3.0 (reviewed:
`license_reviewed`); its LICENSE and `sample-source-info.txt` travel with
every folder. Only instruments whose original recording's licence was
confirmed are registered:

| voice | original recording | its licence |
| --- | --- | --- |
| 🎸 guitar (one whole octave, C4–B4) | University of Iowa MIS | free for any use, no restrictions |
| 🪗 harmonium | Freesound 330410 by donyaquick | CC0 |
| 🎹 piano, ⛪ organ, 🎼 harp, 🎻 violin, contrabass, 🪈 flute, bassoon, 🎺 trumpet, 📯 french-horn, trombone, tuba, 🥁 xylophone | [VSCO 2 Community Edition](https://github.com/sgossner/VSCO-2-CE) (`4403009`) | CC0 1.0 |

Left out until their source is pinned down: bass-electric, guitar-electric and
saxophone ("Karoryfer", library not named), cello and guitar-nylon (Freesound
packs, CC BY 4.0 seen on one sound each, not on every file) and clarinet (no
source listed).

🥁 💿 The drum kit and the one-shot effects (`STAMPED` / `RECORDED` in
`build.py`) are Samplers too, of recordings two GitHub repositories ship under
a stated licence, at a fixed commit with every Git blob pinned; the statement
travels with its folder (`<folder>.LICENSE.txt`):

| voice | folder, source | its licence |
| --- | --- | --- |
| 🥁 drums (C2 kick, D2 snare, F♯2 closed hat, A♯2 open hat, C♯3 crash, A2 / B2 / D3 toms, G♯3 cowbell: the General MIDI keys), 💿 scratch, ⏪ backspin, 🐦 crow, 🔔 bell, 🚪 door, 💨 swoosh, 🫰 snap | `sonic-pi`: [sonic-pi-net/sonic-pi](https://github.com/sonic-pi-net/sonic-pi) `etc/samples` (`5aeee7a`), Freesound recordings its README links one by one | CC0 1.0 |
| 🐕 dog (`FX_Dog Barking.wav` by davidmenke), 🐓 rooster (`cockeril.wav` by Charliefarley) | `esc-10`: [karolpiczak/ESC-50](https://github.com/karolpiczak/ESC-50) (`33c8ce9`), the ESC-10 subset; both originals are CC0 on Freesound | CC BY 3.0 (reviewed) |

An effect plays its recording on C4 and the Sampler re-pitches it for every
other key, so a page stamps it like any note. Left out: ESC-50's classes
outside ESC-10 (cat, cow, frog … are CC BY-NC) and Sonic Pi's `misc_cineboom`
(its source page is gone).

`build.py tone OUT --adopt-tool ADOPT` delivers the module and every voice's
folder beside it (each voice's `baseUrl`, `./<folder>/`, is resolved against
the module); `build.py <folder> OUT --adopt-tool ADOPT` builds one. Without
`--adopt-tool`, `tone` builds the module alone.
PSWB's Successor studios and Portfolio's Pages workflows check out MAKIMONO's
`main` (🔁) for this build. PSWB's former
builder and npm lock are retired; its player and browser controls remain the
consumer boundary. Both consumers retain their real-audio browser checks.
The generated module, licenses and receipt are build outputs.

ExcelJS uses the parent `js_adopt.py` on `main` (🔁, as CI checks it out).
Set ADOPT to its actual checkout path. The builder stages the declared files in a temporary workspace using js_adopt; pass `--adopt-root DIR` only to rebuild from an existing verified workspace.

```sh
python -S tools/build/browser-modules/build.py exceljs /tmp/assets --adopt-tool "$ADOPT"
```

`exceljs.mjs` exports `Workbook` and the upstream default object. It is
bundled from the upstream browser distribution with esbuild, not from the
Node-specific dependency closure. It does not add an Excel implementation,
a formula evaluator, or a Python-specific wrapper. Browser callers can use
`const {Workbook} = await import("./exceljs.mjs")`. The workbook operations
belong to ExcelJS. Site-specific UI and file selection stay with PSWB/consumers.

### Plotly: official full minified distribution as ESM

DRAgoWing's current Python `plotly_min` serializes the native Plotly figure
schema and draws its own stdlib SVG subset. It is not Plotly.js. Keep that
Python provider; serve the full upstream Plotly.js 4.1.2 minified browser
distribution as a single `plotly.min.mjs` instead of adopting another
Python chart engine. The full distribution is intentional: the existing
consumers also use Sankey, waterfall, heatmap and 3D traces, which a basic
partial bundle would not preserve.

Acquire the reviewed official release commit and license through the same
`js_adopt` provider, not a second fetcher:

```sh
python -S tools/build/browser-modules/build.py plotly /tmp/assets --adopt-tool "$ADOPT"
```

The builder checks the independently pinned original Git blobs as well as
the js-adopt receipt, then delegates ESM conversion/minification to the
existing pinned esbuild. It emits `plotly.min.mjs`, `plotly.LICENSE.txt`
and `plotly.build.json`. Python does not need Node to construct an entry:

```python
from makimono import await_, entry_module, js

figure = {"data": [{"type": "scatter", "x": [1, 2], "y": [3, 5]}],
          "layout": {"title": {"text": "測定値"}}}
source = entry_module(
    {"./plotly.min.mjs": ("newPlot",)},
    await_(js.newPlot(js.document.getElementById("chart"),
                      js.input.data, js.input.layout)),
    data=figure,
)
```

Pass a DRAgoWing figure's `to_dict()` in place of the dictionary when
available; PSWB's existing `module_script()` embeds the entry into HTML.
The module exports the full Plotly default object plus `newPlot`,
`react`, `purge` and `renderFigure(root, figure, options)`; the latter passes the figure data and caller-supplied layout/config overrides to `react`. It does not replace the upstream renderer or require Node at browser runtime. Some Plotly trace types require additional
assets or WebGL; the closed ESM check is not a universal offline guarantee.

Set `options.inheritTheme` to `true` to read the root element's current computed
color and font family on each render, use transparent paper/plot backgrounds,
and apply the shared `rgba(128,128,128,.3)` grid color. Figure font and axis
fields are merged with partial `options.layout` overrides; caller font family
and size take precedence over the inherited family, and the inherited color
is applied last. The supplied layout and options are not modified. This is
opt-in; dimensions, margins and other figure settings remain caller-owned.

Each output comes with its existing provider or adoption receipt, exact
SHA-256, raw and gzip sizes. CI builds all three twice, requires a closed ESM
with declared exports, and checks real ExcelJS workbook writeBuffer/load
using the emitted browser module in Node. In the same existing optional
build lane, real Chromium exercises the Plotly artifact with Python-authored
JSON, six supported trace types, react/purge, two widths and two themes;
its requests are intercepted with exact local artifact bytes. This is not
real audio acceptance or complete Plotly trace coverage. Existing PSWB/BTK
consumer acceptance and CCCC retention remain necessary.
The CI artifact is not a permanent asset store: reusable asset retention,
sync and restoration belong to CCCC and the existing locks. No new asset
registry or runtime npm installation is introduced.

### 🎨 Shiki: code colored at build time

Shiki highlights with VS Code's TextMate grammars and themes. It comes from the
same npm lock as Tone (`shiki` 4.6.1 and its dependencies; a consumer's
`npm ci` here now installs 52 more packages) and is bundled into one closed
`shiki.mjs` with the JavaScript regex engine, so there is no `.wasm`:

```sh
python -S tools/build/browser-modules/build.py shiki /tmp/assets
```

The module exports `codeToHtml(code, options)` and `languages`. The registered
grammars are `SHIKI_LANGUAGES` in `build.py` (Python, JavaScript, TypeScript,
JSON, shell, HTML, CSS, YAML, TOML, diff, SQL, Markdown, and their aliases such
as `py`, `js`, `bash`, `yml`); without `lang` the text is escaped and left
uncolored, and an unregistered grammar is an error rather than a guess.
The intended call is at build time, from Python through Node:

```python
from makimono import call_node

html = call_node("assets/shiki.mjs", "codeToHtml", [source_text, {"lang": "python"}])
```

The returned `<pre>` carries the colors of both themes (GitHub light and dark)
inline as CSS `light-dark()`, so the block follows the page's `color-scheme`
and the page ships **no highlighter JavaScript and no highlighter CSS**. The
same module also runs in a browser when a page must color text it only
receives at run time. Pass `themes`/`defaultColor` in `options` to override.
`shiki.LICENSE.txt` lists every bundled package; `shiki.build.json` records the
languages, themes, packages and the bundle's size and SHA-256.

The lane builds it twice (identical bytes), calls it from Python through Node
(Japanese text, `</script>`, an alias, plain text, an unknown grammar) and, in
Chromium, checks that the build-time HTML shows `#D73A49` under a light
scheme and `#F97583` under a dark one with nothing else loaded, and that the
browser and Node produce the same HTML. Where highlighted code is placed
(Markdown's `code_block` fence, a guide page) stays with markdown/PSWB.

## Native ESM: no Node build

[3Dmol.js 2.5.5](https://github.com/3dmol/3Dmol.js/releases/tag/2.5.5)
provides `build/3Dmol.es6-min.js`.
[fflate 0.8.3](https://github.com/101arrowz/fflate/blob/dcb3714a6c25db3a2748641019c5277413d09714/package.json)
provides `esm/browser.js`. Acquire with the existing js-adopt, then let the same
builder deliver them (no Node, no esbuild, no second recipe):

```sh
python -S tools/build/browser-modules/build.py 3dmol /tmp/assets --adopt-tool "$ADOPT"
python -S tools/build/browser-modules/build.py fflate /tmp/assets --adopt-tool "$ADOPT"
```
The builder pins the npm tarball integrity and the Git blobs of the module and
its license, runs `js_adopt check`, and writes `3dmol.mjs` byte for byte with
`3dmol.LICENSE.txt` and `3dmol.build.json` (bytes, gzip bytes, SHA-256).
Pass the delivered module to `makimono.entry_module`; 3Dmol is
544 KB (157 KB gzip), so a page that does not always show a molecule loads it
on demand with the single-specifier form and `load()`:

```python
from makimono import entry_module

source = entry_module("./vendor/3dmol.mjs", """
const {createViewer} = await load();
const viewer = createViewer(document.getElementById("molecule"), {backgroundColor: "white"});
viewer.addModel(input.pdb, "pdb");
viewer.setStyle({}, {stick: {}});
viewer.zoomTo();
viewer.render();
""", data={"pdb": pdb_text})
```

The Portfolio's ⚛️ molecule viewer (myon-bioinformatics.github.io) is the first
consumer: its Pages build calls this builder into `tools/vendor/`.
The existing Chromium test lane exercises both delivered modules through the
shared entry, at 320/1280 px and two themes. Python zipfile is the independent
ZIP interoperability witness; 3Dmol uses a two-atom synthetic PDB with expected
serials, elements, coordinates and rotation, plus a PNG receipt. Acquisition
uses Python -S with empty PATH, not Node. No actual scientific accuracy or GPU
performance claim follows from this synthetic test.

### More modules: 🧮 Temml, 🏹 Flechette, 🔢 numpy-ts, 🤗 Transformers.js, 🦆 DuckDB-Wasm

Four more official, closed ES modules are delivered the same way: the npm
tarball integrity and the Git blobs of the module and its license are pinned
in `build.py`, `js_adopt` acquires them with Python only, and the bytes are
written unchanged with a license and a receipt.

```sh
for name in temml flechette numpy-ts transformers; do
  python -S tools/build/browser-modules/build.py "$name" /tmp/assets --adopt-tool "$ADOPT"
done
```

| Module | Upstream (license) | Size (gzip) | What it connects |
| --- | --- | --- | --- |
| 🧮 `temml.mjs` | [Temml 0.14.0](https://github.com/ronkok/Temml) (MIT) | 479 KB (115 KB) | LaTeX → MathML text |
| 🏹 `flechette.mjs` | [Flechette 2.8.1](https://github.com/uwdata/flechette) (BSD-3-Clause) | 189 KB (44 KB) | Arrow IPC bytes ↔ tables |
| 🔢 `numpy-ts.mjs` | [numpy-ts 1.8.0](https://github.com/dupontcyborg/numpy-ts) (MIT) | 2.95 MB (680 KB) | NumPy's API in JavaScript |
| 🤗 `transformers.mjs` | [Transformers.js 4.3.2](https://github.com/huggingface/transformers.js) (Apache-2.0) | 588 KB (171 KB) | tokenizers, tensors, pipelines |

A build step reaches a module's exports from Python by writing a small entry
beside it and calling that entry in Node. Nothing new is needed for this:
`entry_module` writes the entry and `call_node` calls it.

#### 🧮 Temml: MathML written at build time

Browsers draw MathML themselves, so a formula converted at build time needs no
math JavaScript on the page:

```python
from pathlib import Path
from makimono import call_node, entry_module

Path("assets/temml-bridge.mjs").write_text(entry_module(
    {"./temml.mjs": {"default": "temml"}},
    "export const mathml = (tex, options) => temml.renderToString(tex, options);"))
mathml = call_node("assets/temml-bridge.mjs", "mathml", [r"\frac{a}{b}", {"displayMode": True}])
```

`{"throwOnError": True}` turns a malformed formula into a failed build. Temml's
optional fonts and CSS are not delivered; the result uses the page's math font.
The lane checks that Node and Chromium return the same MathML text and that
Chromium lays the fraction out (numerator above denominator) at two widths and
two themes. Rich Markdown's `mathml` provider is unchanged (`pswlib.mathml`
has its own input syntax); accepting LaTeX there is PSWB's decision.

#### 🏹 Flechette: a table as Arrow IPC bytes

`tableToIPC` / `tableFromIPC` carry typed columns (with nulls and Unicode)
across Node, Python, a Worker and the page as bytes instead of JSON. The lane
writes a table in Node (stream and file format), has Python check Arrow's
framing (the stream's continuation marker, the file's `ARROW1` magic at both
ends), reads it back in Chromium, re-encodes it there and reads that in Node
again. Bytes that are not Arrow are refused. No query engine is included.

#### 🔢 numpy-ts: NumPy's API as one module

`array`, `zeros`, `linspace`, `matmul`, `mean`, `sum`, `log`, `reshape`, `.T`,
`.tolist()` and the rest of the upstream export list, with no dependency and no
Pyodide boot. The lane draws its input values as A×10⁻ᴺ per run, computes in
Node and in Chromium, requires both to agree exactly, and compares them with
plain Python arithmetic (the independent witness); shapes that cannot be
multiplied are refused. Python code that needs real NumPy keeps using the
Pyodide room above. This is upstream's own NumPy compatibility, not a claim
checked here beyond those operations.

#### 🤗 Transformers.js and its engine

`transformers.mjs` is closed and its pure-JavaScript parts (tokenizers, `Tensor`)
work as delivered. Inference needs ONNX Runtime's engine, a separate folder
recipe: `ort-wasm-simd-threaded.asyncify.mjs` and its 27 MB `.wasm` from
`onnxruntime-web` 1.31.0-dev.20260914-8d85527a0, the exact version this
Transformers.js asks for.

```sh
python -S tools/build/browser-modules/build.py onnxruntime-web /tmp/assets --adopt-tool "$ADOPT"
```

Left alone, the module fetches the engine from jsDelivr at that version; a
page that serves the folder says where:

```js
env.backends.onnx.wasm.wasmPaths = new URL("./onnxruntime-web/", import.meta.url).href;
```

A page that serves its own model files turns the Hub off and names their
folder — as a **path**; a full URL there loads nothing:

```js
env.allowRemoteModels = false;
env.allowLocalModels = true;
env.localModelPath = new URL("./models/", location.href).pathname;   // models/<owner>/<name>/config.json …
```

The lane builds a tokenizer from a synthetic 8-token vocabulary (Python's own
lookup is the witness, Japanese and an unknown emoji included); checks that,
with a folder named and empty, the module asks for the engine only there; and
runs a real ONNX graph (a 2×2 float32 `MatMul`) in the delivered `.wasm` in
Chromium against plain Python.

It also runs **one pretrained model** end to end in Chromium:
[Xenova/all-MiniLM-L6-v2](https://huggingface.co/Xenova/all-MiniLM-L6-v2)
(sentence embeddings, 8-bit ONNX, 23 MB, Apache-2.0), pinned by Hub commit,
byte count and SHA-256 and fetched with `prepare_model_file`. Three questions
are each nearest (cosine, by more than 0.2) to the differently worded sentence
that answers them, the vectors have unit length, and all four runs return the
same numbers. No reference implementation checks the vectors themselves.
The model is the test's own pin, not a builder recipe: models, their
acquisition and retention are the host's (and CCCC's) responsibility. The upstream bundle embeds ONNX Runtime Web's JavaScript (MIT);
its license arrives with the engine folder (`onnxruntime-web.LICENSE.txt`,
adopted from the release's commit because the npm tarball carries none).

#### 🦆 DuckDB-Wasm: SQL in a Worker, results as Arrow IPC

Two recipes, like Tone and its guitar: `duckdb` is the main-thread module,
`duckdb-eh` the engine folder (a Worker script and a 36 MB `.wasm`,
@duckdb/duckdb-wasm 1.33.1-dev57.0, DuckDB v1.5.4, MIT). Build both into the
same folder; `duckdb` also needs `npm ci` for esbuild.
The parent `js_adopt` tool (parent #586) receives MAKIMONO's locked CCCC
source for npm adoption. Within one adoption workspace, the three DuckDB
npm members share one integrity-keyed temporary `.ccz` tarball, while licenses
are still adopted separately. The remote integrity check stays independent.
The browser engine lane reuses a single workspace and records cache entry
counts, stored bytes and adoption timings in `engines/browser.json`.
Separate CLI calls with separate temporary workspaces do not share this cache;
no persistent cache or Worker state is introduced. The cache does not reduce
Wasm compilation time or prove lower peak memory use.

```sh
python -S tools/build/browser-modules/build.py duckdb /tmp/assets --adopt-tool "$ADOPT"
python -S tools/build/browser-modules/build.py duckdb-eh /tmp/assets --adopt-tool "$ADOPT"
```

`duckdb.mjs` (23 KB) exports `open(engine)` — it starts the Worker from the
`duckdb-eh/` folder beside the module, or from the folder URL given, and
returns upstream's `AsyncDuckDB` — and `queryIPC(connection, sql)`, one
statement's result as Arrow IPC bytes. 🏹 Flechette reads them:

```python
from makimono import await_, entry_module, js

source = entry_module(
    {"./duckdb.mjs": ("open", "queryIPC"), "./flechette.mjs": ("tableFromIPC",)},
    js.console.table(js.rows),
    data={"sql": "SELECT 42 AS answer"},
    consts=dict(
        database=await_(js.open()),
        connection=await_(js.database.connect()),
        rows=js.tableFromIPC(await_(js.queryIPC(js.connection, js.input.sql))).toArray(),
    ),
)
```

Upstream's module imports Arrow JS only to wrap results. That import is closed
with a stub, so **`connection.query()`, `send()` and `insertArrowTable()` are
not available** and say so (`Arrow JS is not part of duckdb.mjs …`); everything
that does not touch Arrow JS (`connect`, `registerFileText`, `queryIPC`, …) is
upstream's own. The Worker script must be same-origin with the page. `open`
rejects when the engine cannot start instead of waiting forever.

The lane runs one aggregate over Japanese column names, a `NULL` and per-run
A×10⁻ᴺ values in Chromium and compares it with SQLite (stdlib) running the
same statement; a syntax error, the Arrow JS path and a missing engine folder
are each refused with a message. The 64 MB of engine files are built into a
temporary folder there; only `engines/browser.json` is kept as evidence.
Memory is bounded by WebAssembly (4 GB, browsers often less).

SSIS owns scientific input/geometry/force-field validation. DRAgoWing owns
general figure contracts and measurement visualization. 3Dmol owns molecular
representations, surfaces and rendering. Temml owns LaTeX parsing, Flechette the Arrow
format, numpy-ts its numerics, Transformers.js and ONNX Runtime tokenization
and inference, DuckDB its SQL engine, Shiki grammars and themes. MAKIMONO only connects the existing
assets; no new renderer, compression algorithm, runtime or registry.

## Mermaid: optional closed browser module

The official Mermaid 12.4.1 browser distribution is optional and uses the same
`js_adopt`/CCCC acquisition and existing esbuild snapshot as the other modules.
No npm dependency is added to MAKIMONO's default package or the builder lock.
The tarball integrity agrees in [nlohmann/json's pinned lock](https://github.com/nlohmann/json/blob/f34c246038fae9e95b944246c01d9e7c0444cfe3/docs/mkdocs/scripts/mermaid/package-lock.json)
and [github/gh-aw's pinned lock](https://github.com/github/gh-aw/blob/99dfcb3b9f68e3094d7e85fff9ead6b6e6e1ba20/docs/package-lock.json).
The [upstream IIFE build](https://github.com/mermaid-js/mermaid/blob/9667c1be1b0735890aa3d2663b4bc3a9cd5be613/.esbuild/util.ts)
explicitly disables splitting; the exact global-export footer is replaced with
an ESM default export. A changed footer fails the build. The source license and
THIRD_PARTY_NOTICES are retained in the output license.

```sh
python -S tools/build/browser-modules/build.py mermaid /tmp/assets --adopt-tool /path/to/js_adopt.py
```

Output: `mermaid.min.mjs`, `mermaid.LICENSE.txt`, `mermaid.build.json`.
The receipt records byte/gzip sizes and SHA-256. The actual API requires a DOM;
this is not a Node-only render or a new graph engine. Import only when needed.
The default export disables automatic document scanning and starts with strict
security and SVG labels. Host code must keep untrusted Markdown in an isolated
rendering document, disallow untrusted config overrides, preserve CSP, and
embed the result as an inert image rather than inserting raw SVG into the host.
The existing Chromium lane tests trusted static fixtures in two themes and at
320/1280px, actual label content, invalid syntax and absence of global exports.
No public page or extra workflow is added.
