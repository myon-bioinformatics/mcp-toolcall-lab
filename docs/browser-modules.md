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
🟥 square, 🪚 sawtooth and 🎸 guitar. The receipt lists the same `voices`, so
a page can offer them before Tone loads; PSWB's player builds the one a caller
names and waits for `loaded()`.

🎸 guitar plays real acoustic-guitar recordings: `guitar-acoustic` adopts one
whole octave, C4–B4 with its black keys (`Cs4.mp3` plays C♯4 = D♭4; Tone's
Sampler re-pitches by octaves outside it), from
[nbrosowsky/tonejs-instruments](https://github.com/nbrosowsky/tonejs-instruments)
at a fixed commit through js_adopt, with their Git blobs pinned. The samples
are the University of Iowa MIS recordings, released there under CC-BY 3.0
(reviewed: `license_reviewed`); its LICENSE and `sample-source-info.txt`
travel with them. Build it into the folder that holds `tone-studio.min.js`
(`build.py guitar-acoustic OUT --adopt-tool ADOPT`): the voice's `baseUrl`
(`./guitar-acoustic/`) is resolved against the module.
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

SSIS owns scientific input/geometry/force-field validation. DRAgoWing owns
general figure contracts and measurement visualization. 3Dmol owns molecular
representations, surfaces and rendering. MAKIMONO only connects the existing
assets; no new renderer, compression algorithm, runtime or registry.
