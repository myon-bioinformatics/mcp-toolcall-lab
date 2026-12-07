# Optional browser modules

MAKIMONO provides the build-time connection to original browser modules, not
their engines. Nothing is loaded by the default Python package or generated
into Git. The build uses the existing Tone.js/esbuild dependency snapshot from
[PSWB's studio-audio recipe](https://github.com/myon-bioinformatics/PySaiyanWeBoo/tree/a13b029d159bc381e8fea7b4c0ab09d3f5c9834c/tools/build/studio-audio).
The exact ExcelJS npm release is the one in
[Ironmate's existing lock](https://github.com/myon-bioinformatics/Ironmate/blob/83e3466785ea9408de9ffa755b8183341b092abc/package-lock.json).
Ironmate's native OOXML implementation and Node ExcelJS oracle remain there.

## Python entry point

The same stdlib-only Python helper works for a native browser ESM or the
generated module below. The asset is supplied by the caller; the helper
does not build, acquire or run it.

```python
from mcp_toolcall_lab.browser_entry import entry_module

source = entry_module(
    "./exceljs.mjs",
    """
const {Workbook} = await load();
const book = new Workbook();
book.addWorksheet(input.sheet);
export const result = await book.xlsx.writeBuffer();
""",
    data={"sheet": "売上"},
)
```

Write this source as an `.mjs` file, or use PSWB's existing module_script()
for explicit HTML integration. The browser resolves `import()` when
`load()` is called; there is no Node requirement for Python source generation
or the use of a browser-compatible module. A caller-authored body controls
constructors, async work, event handlers and return values. This is not a
Python-to-JS interpreter or an arbitrary Node-API translator. Browser
compatibility and any additional Worker/WASM/assets remain provider contracts.

## Build

Use Node 26 (the existing Tone build floor) and Python 3.12+.

```sh
npm ci --prefix tools/build/browser-modules --ignore-scripts
python -S tools/build/browser-modules/build.py tone /tmp/assets
```

Tone keeps the existing Synth/start/now/getContext contract and single
`tone-studio.min.js` ES module. PSWB remains responsible for its player and
browser controls. It should switch to this exact provider after the build and
consumer verification, then remove its former build recipe. Do not copy the
generated engine into a source module.

ExcelJS uses the existing parent `js_adopt.py` from commit
`298d1123e4b417d49ecb61f50cb979939ff9332e`. Set ADOPT to its actual checkout
path. Acquire the two upstream files in a fresh workspace, then build:

```sh
mkdir -p /tmp/exceljs-adopt
python -S "$ADOPT" --root /tmp/exceljs-adopt add-npm exceljs 4.4.0 dist/exceljs.min.js --name exceljs --dest assets --license MIT
python -S "$ADOPT" --root /tmp/exceljs-adopt add-npm exceljs 4.4.0 LICENSE --name exceljs-license --as exceljs.LICENSE.txt --dest assets --license MIT
python -S tools/build/browser-modules/build.py exceljs /tmp/assets --adopt-root /tmp/exceljs-adopt --adopt-tool "$ADOPT"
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
mkdir -p /tmp/plotly-adopt
python -S "$ADOPT" --root /tmp/plotly-adopt add plotly/plotly.js bea2af3a45cc1b8753120b00f7f719f03e6ae528 dist/plotly.min.js --name plotly --dest assets/plotly --license MIT
python -S "$ADOPT" --root /tmp/plotly-adopt add plotly/plotly.js bea2af3a45cc1b8753120b00f7f719f03e6ae528 LICENSE --name plotly-license --dest assets/plotly --license MIT
python -S tools/build/browser-modules/build.py plotly /tmp/assets --adopt-root /tmp/plotly-adopt --adopt-tool "$ADOPT"
```

The builder checks the independently pinned original Git blobs as well as
the js-adopt receipt, then delegates ESM conversion/minification to the
existing pinned esbuild. It emits `plotly.min.mjs`, `plotly.LICENSE.txt`
and `plotly.build.json`. Python does not need Node to construct an entry:

```python
from mcp_toolcall_lab.browser_entry import entry_module

figure = {"data": [{"type": "scatter", "x": [1, 2], "y": [3, 5]}],
          "layout": {"title": {"text": "測定値"}}}
source = entry_module(
    "./plotly.min.mjs",
    """
const {newPlot} = await load();
await newPlot(document.getElementById("chart"), input.data, input.layout);
""",
    data=figure,
)
```

Pass a DRAgoWing figure's `to_dict()` in place of the dictionary when
available; PSWB's existing `module_script()` embeds the entry into HTML.
The module exports the full Plotly default object plus `newPlot`,
`react` and `purge`; it does not replace the upstream renderer or
require Node at browser runtime. Some Plotly trace types require additional
assets or WebGL; the closed ESM check is not a universal offline guarantee.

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
