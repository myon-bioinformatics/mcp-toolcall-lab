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

Each output comes with its existing provider or adoption receipt, exact
SHA-256, raw and gzip sizes. CI builds both twice, requires a closed ESM
with declared exports, and checks real ExcelJS workbook writeBuffer/load
using the emitted browser module in Node. This is not a real browser audio
or visual test. Existing PSWB/BTK consumer acceptance remains necessary.
The CI artifact is not a permanent asset store: reusable asset retention,
sync and restoration belong to CCCC and the existing locks. No new asset
registry or runtime npm installation is introduced.
