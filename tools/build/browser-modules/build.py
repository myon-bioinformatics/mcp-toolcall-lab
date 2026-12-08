"""Generate optional, single-file browser ES modules from selected providers.

The Tone entry is extracted from PSWB at a13b029d159bc381e8fea7b4c0ab09d3f5c9834c.
ExcelJS and Plotly use verified upstream browser distributions, not Python or Node reimplementations.
3Dmol, fflate, 🧮 Temml, 🏹 Flechette, 🔢 numpy-ts and 🤗 Transformers.js are already native ES modules: they are
delivered byte for byte, without Node. 🎨 Shiki is bundled from the same npm lock as Tone, into one build-time highlighter.
The 🎸 guitar-acoustic recordings are delivered as a folder of files beside the Tone module, for its Sampler voice.
🦆 DuckDB-Wasm is its main-thread module bundled closed (duckdb) plus its engine folder (duckdb-eh: Worker and .wasm);
🤗 ONNX Runtime's engine for Transformers.js is the onnxruntime-web folder.
Run npm ci --ignore-scripts in this directory before building Tone, Shiki, ExcelJS or Plotly. No runtime
installation, independent downloader, player, spreadsheet engine, molecular renderer or Pages UI lives here.
"""
from __future__ import annotations

import argparse, gzip, hashlib, json, os, re, runpy, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
_cli = runpy.run_path(str(ROOT / "makimonolib/vendor_support.py"))["load_cli_args"]()

# Exact ExcelJS npm identity comes from Ironmate's existing package-lock.
# Plotly 4.1.2 is the version declared by DRAgoWing's plotly_min.py.
# The official release commit and original Git blobs are fixed independently
# of the js-adopt receipt; no npm Plotly dependency tree is installed.
ADOPTED = {
    "exceljs": {
        "origin": {"source": "npm", "package": "exceljs", "version": "4.4.0", "license": "MIT",
                   "tarball_integrity": "sha512-XctvKaEMaj1Ii9oDOqbW/6e1gXknSY4g/aLCDicOXqBE4M0nRWkUu0PTp++UPNzoFY12BNHMfs/VadKIS6llvg=="},
        "files": {"exceljs": ("dist/exceljs.min.js", "assets/exceljs.min.js"),
                  "exceljs-license": ("LICENSE", "assets/exceljs.LICENSE.txt")},
        "output": "exceljs.mjs", "exports": ("Workbook", "default"),
        "entry": """import ExcelJS from './assets/exceljs.min.js';
export default ExcelJS;
export const Workbook = ExcelJS.Workbook;
""",
    },
    "plotly": {
        "origin": {"source": None, "repository": "plotly/plotly.js", "license": "MIT",
                   "ref": "bea2af3a45cc1b8753120b00f7f719f03e6ae528"},
        "files": {"plotly": ("dist/plotly.min.js", "assets/plotly/plotly.min.js"),
                  "plotly-license": ("LICENSE", "assets/plotly/LICENSE")},
        "git_blobs": {"plotly": "4619cea89acb93064feb7cacca19798b352a7b77",
                      "plotly-license": "13ffac3c942fd6f6e8af7d4e58860bb306db3e2f"},
        "output": "plotly.min.mjs", "exports": ("default", "newPlot", "react", "purge", "renderFigure"),
        "entry": """// The verified upstream UMD explicitly writes window.Plotly even under CommonJS.
// esbuild resolves this literal require into the closed browser module, synchronously.
const priorPlotly = Object.getOwnPropertyDescriptor(globalThis, 'Plotly');
let Plotly;
try {
    Plotly = require('./assets/plotly/plotly.min.js');
} finally {
    if (priorPlotly) Object.defineProperty(globalThis, 'Plotly', priorPlotly);
    else delete globalThis.Plotly;
}
export default Plotly;
export const newPlot = (...args) => Plotly.newPlot(...args);
export const react = (...args) => Plotly.react(...args);
export const purge = (...args) => Plotly.purge(...args);
export function renderFigure(root, figure, options = {}) {
    const layout = {...figure.layout, ...options.layout};
    if (options.inheritTheme === true) {
        const style = getComputedStyle(root);
        Object.assign(layout, {
            paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)',
            font: {family: style.fontFamily, ...figure.layout?.font, ...options.layout?.font, color: style.color},
            xaxis: {...figure.layout?.xaxis, ...options.layout?.xaxis, gridcolor: 'rgba(128,128,128,.3)'},
            yaxis: {...figure.layout?.yaxis, ...options.layout?.yaxis, gridcolor: 'rgba(128,128,128,.3)'}
        });
    }
    return react(root, figure.data, layout, {...figure.config, ...options.config});
}
""",
    },
    # ⚛️ Native ESM (official npm members), delivered unchanged; the tarball and Git blobs are pinned here.
    # The same builder acquires each file with js_adopt using the declared origin and destination.
    "3dmol": {
        "origin": {"source": "npm", "package": "3dmol", "version": "2.5.5", "license": "BSD-3-Clause",
                   "tarball_integrity": "sha512-kqNHouGqq3YfW58174tdERvm0XYTmP0tavQKOqIw1ouc2OJ7epkXEFrtEkVXV0clBZT2Ze2xHRC/qxX0u0qCdw=="},
        "files": {"3dmol": ("build/3Dmol.es6-min.js", "assets/3dmol.mjs"),
                  "3dmol-license": ("LICENSE", "assets/3dmol.LICENSE.txt")},
        "git_blobs": {"3dmol": "30c9a7c786aba46ee801a4bcdf0b4d7136cba2af",
                      "3dmol-license": "1b2a16924434597c8df20bbcc8de544ecf11c794"},
        "output": "3dmol.mjs", "native": True,
    },
    "fflate": {
        "origin": {"source": "npm", "package": "fflate", "version": "0.8.3", "license": "MIT",
                   "tarball_integrity": "sha512-tbZNuJrLwGUp3zshBtdy4W+ORxZuIh8a5ilyIEQDC5rY1f3U20JMry0Ll3WBzU58EZKsEuJFXhb5gwv8CsPvgA=="},
        "files": {"fflate": ("esm/browser.js", "assets/fflate.mjs"),
                  "fflate-license": ("LICENSE", "assets/fflate.LICENSE.txt")},
        "git_blobs": {"fflate": "82af0fdb655f00655d2da3354c4533744edcde6e",
                      "fflate-license": "bd36874f34b9ae537f2bbc383fdf6e320dfafe98"},
        "output": "fflate.mjs", "native": True,
    },
    # 🧮 LaTeX → MathML (the browser draws MathML itself, so a page built with it ships no math JS).
    "temml": {
        "origin": {"source": "npm", "package": "temml", "version": "0.14.0", "license": "MIT",
                   "tarball_integrity": "sha512-tz1LW/5IZpThK8c7ZpdTSH/n56eAj+ThirLieErtKxYC3EKCIiB4sKdRUehAgH+fQmvIKqMfP3gqTLBdLpy9zw=="},
        "files": {"temml": ("dist/temml.mjs", "assets/temml.mjs"),
                  "temml-license": ("LICENSE", "assets/temml.LICENSE.txt")},
        "git_blobs": {"temml": "af99bd8ca153828aa16e05454ed12c8345ee9460",
                      "temml-license": "676c8a4728eb16d3a361abb167a5aeef5cf2321e"},
        "output": "temml.mjs", "native": True,
    },
    # 🏹 Arrow IPC bytes ↔ tables (zero dependencies): how a table crosses Python/Worker/page without becoming JSON.
    "flechette": {
        "origin": {"source": "npm", "package": "@uwdata/flechette", "version": "2.8.1", "license": "BSD-3-Clause",
                   "tarball_integrity": "sha512-HhmSXANXwSIGWxZjbom325agKhe0FWNE7pr1JAjtU6UjcXFf8amA48VHCwVgptfyv+ALStZhyCqDrVVvm/nTsw=="},
        "files": {"flechette": ("dist/flechette.mjs", "assets/flechette.mjs"),
                  "flechette-license": ("LICENSE", "assets/flechette.LICENSE.txt")},
        "git_blobs": {"flechette": "a8108ff2636dc78ae4229d72fe5ad2e3f0a390ab",
                      "flechette-license": "3455a133a470dc670c0f3aef0c5087c2dd8a5005"},
        "output": "flechette.mjs", "native": True,
    },
    # 🔢 NumPy's API as one ES module (array, zeros, matmul, mean, … ; no Pyodide): numerics for JS-side code.
    "numpy-ts": {
        "origin": {"source": "npm", "package": "numpy-ts", "version": "1.8.0", "license": "MIT",
                   "tarball_integrity": "sha512-ZhVAy86NHvUoxYS2Kbl2tOODXTXLafyuZG5TpvgGiv8H67ObS8v78RlQHqG5DBpv3tEWUhcd8kTgqBLnFXKjig=="},
        "files": {"numpy-ts": ("dist/numpy-ts.browser.js", "assets/numpy-ts.mjs"),
                  "numpy-ts-license": ("LICENSE", "assets/numpy-ts.LICENSE.txt")},
        "git_blobs": {"numpy-ts": "4cc745e606411e1d67a915b1dbe961ade736a150",
                      "numpy-ts-license": "9c277c3d5f5139c4d6e7ca04cd7031a8ce478d5d"},
        "output": "numpy-ts.mjs", "native": True,
    },
    # 🤗 Tokenizers, tensors and pipelines in the page. The module is closed; its ONNX Runtime engine (a 27 MB
    # .wasm) is the onnxruntime-web folder below: the page names where it is served.
    "transformers": {
        "origin": {"source": "npm", "package": "@huggingface/transformers", "version": "4.3.2", "license": "Apache-2.0",
                   "tarball_integrity": "sha512-V3+dqf3iWlRYJ9I9GreM3zGQd0lAXnnoPeddmkOQYWAEE4l/+Fi6p7tx/qVUJlKQgLXGim2W76rTOzz+eC0i7g=="},
        "files": {"transformers": ("dist/transformers.min.js", "assets/transformers.mjs"),
                  "transformers-license": ("LICENSE", "assets/transformers.LICENSE.txt")},
        "git_blobs": {"transformers": "3713a217e10ab4cb21e1819c0697b034c0a9c6f6",
                      "transformers-license": "d645695673349e3947e8e5ae42332d0ac3164cd7"},
        "output": "transformers.mjs", "native": True,
    },
    # 🤗⚙️ Its engine, as onnxruntime-web publishes it at the version Transformers.js 4.3.2 asks for: a folder the page
    # names (env.backends.onnx.wasm.wasmPaths). The npm tarball carries no license file: that one comes from the
    # release's own commit.
    "onnxruntime-web": {
        "origin": {"source": "npm", "package": "onnxruntime-web", "version": "1.31.0-dev.20260914-8d85527a0",
                   "license": "MIT",
                   "tarball_integrity": "sha512-Iy7rtadoBgxS/LLvDr3QW38DB1PNXRnr0GJMcL0TAt7c9qjgVQl83UlGCVyeAnK2InpmW8Uc3PL8XIuqtDeF6g=="},
        "origins": {"onnxruntime-web-license": {"source": None, "repository": "microsoft/onnxruntime", "license": "MIT",
                                               "ref": "8d85527a010e294a26b274749f74294b2a32cec5"}},
        "files": {"onnxruntime-web-loader": ("dist/ort-wasm-simd-threaded.asyncify.mjs",
                                             "assets/onnxruntime-web/ort-wasm-simd-threaded.asyncify.mjs"),
                  "onnxruntime-web-wasm": ("dist/ort-wasm-simd-threaded.asyncify.wasm",
                                           "assets/onnxruntime-web/ort-wasm-simd-threaded.asyncify.wasm"),
                  "onnxruntime-web-license": ("LICENSE", "assets/onnxruntime-web/LICENSE")},
        "git_blobs": {"onnxruntime-web-loader": "db24b9639c1427b829e269f98381ffe850d3dce6",
                      "onnxruntime-web-wasm": "6eea0a75e0bf4f39f882fe2f8e0947f42bcd10f1",
                      "onnxruntime-web-license": "48bc6bb4996ac924359e8e28b9ae88970e5ed3fc"},
        "output": "onnxruntime-web", "folder": True,
    },
    # 🦆 SQL in the page. The main-thread module imports Arrow JS only to wrap results; here that import is closed
    # with a stub, and a result leaves as Arrow IPC bytes (queryIPC) for 🏹 Flechette to read. The engine is the
    # duckdb-eh folder below, built beside this module.
    "duckdb": {
        "origin": {"source": "npm", "package": "@duckdb/duckdb-wasm", "version": "1.33.1-dev57.0", "license": "MIT",
                   "tarball_integrity": "sha512-ndn5l2EHq1PEMvCg8G6lRV0vjhSUcbqdM/niNBTTqH4/PyyUUVKbge0uUyCnj27b9SF/CiqBwDsgKLTqBvaxdw=="},
        "origins": {"duckdb-license": {"source": None, "repository": "duckdb/duckdb-wasm", "license": "MIT",
                                      "ref": "ef8a4f8912b6e7f62bc0cc490145ebd391b79e1f"}},
        "files": {"duckdb": ("dist/duckdb-browser.mjs", "assets/duckdb/duckdb-browser.mjs"),
                  "duckdb-license": ("LICENSE", "assets/duckdb/LICENSE")},
        "git_blobs": {"duckdb": "bf220290e183b72faf76eeadde5a9e8e0d47c2f8",
                      "duckdb-license": "4e1fbb7695a7e4fb679d654ce5391c1a20fa8c5f"},
        "output": "duckdb.mjs", "exports": ("open", "queryIPC"),
        "absent": {"apache-arrow": """const absent = () => {
    throw new Error('Arrow JS is not part of duckdb.mjs: use queryIPC(connection, sql) and read the bytes with Flechette');
};
export const RecordBatchReader = {from: absent};
export const tableToIPC = absent;
"""},
        "entry": """import {AsyncDuckDB, VoidLogger} from './assets/duckdb/duckdb-browser.mjs';
// The engine (a Worker script and its .wasm) is the duckdb-eh folder, beside this module unless the page says otherwise.
export async function open(engine = new URL('./duckdb-eh/', import.meta.url)) {
    const worker = new Worker(new URL('duckdb-browser-eh.worker.js', engine));
    const database = new AsyncDuckDB(new VoidLogger(), worker);
    try {   // a Worker script that cannot load only raises an event: without this race, open() would wait forever
        await Promise.race([database.instantiate(new URL('duckdb-eh.wasm', engine).href), new Promise((_, reject) =>
            worker.addEventListener('error', event => reject(new Error('DuckDB engine did not start: ' +
                (event.message || engine))), {once: true}))]);
    } catch (error) {
        await database.terminate();
        throw error;
    }
    return database;
}
// One statement's result as Arrow IPC bytes, straight from the engine.
export const queryIPC = (connection, sql) => connection.useUnsafe((bindings, id) => bindings.runQuery(id, sql));
""",
    },
    "duckdb-eh": {
        "origin": {"source": "npm", "package": "@duckdb/duckdb-wasm", "version": "1.33.1-dev57.0", "license": "MIT",
                   "tarball_integrity": "sha512-ndn5l2EHq1PEMvCg8G6lRV0vjhSUcbqdM/niNBTTqH4/PyyUUVKbge0uUyCnj27b9SF/CiqBwDsgKLTqBvaxdw=="},
        "origins": {"duckdb-eh-license": {"source": None, "repository": "duckdb/duckdb-wasm", "license": "MIT",
                                         "ref": "ef8a4f8912b6e7f62bc0cc490145ebd391b79e1f"}},
        "files": {"duckdb-eh-wasm": ("dist/duckdb-eh.wasm", "assets/duckdb-eh/duckdb-eh.wasm"),
                  "duckdb-eh-worker": ("dist/duckdb-browser-eh.worker.js", "assets/duckdb-eh/duckdb-browser-eh.worker.js"),
                  "duckdb-eh-license": ("LICENSE", "assets/duckdb-eh/LICENSE")},
        "git_blobs": {"duckdb-eh-wasm": "efc996499a9cc4503aac5987e5dc52fff06a134f",
                      "duckdb-eh-worker": "f8bcdce3304e22834d61b2c32be0c0cdc1478988",
                      "duckdb-eh-license": "4e1fbb7695a7e4fb679d654ce5391c1a20fa8c5f"},
        "output": "duckdb-eh", "folder": True,
    },
    # 🎸 The studio's guitar: real acoustic-guitar recordings (University of Iowa MIS) as tonejs-instruments ships them
    # (samples CC-BY 3.0, reviewed; credit in its LICENSE.md and sample-source-info.txt). One whole octave, C4–B4 with
    # its black keys (Cs4 = C♯4 = D♭4 …): each of its notes is a recording, Tone's Sampler re-pitches by octaves outside
    # it. Delivered as a folder of files beside tone-studio.min.js, not as a module.
    "guitar-acoustic": {
        "origin": {"source": None, "repository": "nbrosowsky/tonejs-instruments", "license": "CC-BY-3.0",
                   "license_reviewed": True, "ref": "622c2f1c32c8cfce4158ddc3eb26e518ddef37e5"},
        "files": {**{f"guitar-acoustic-{note.lower()}": (f"samples/guitar-acoustic/{note}.mp3",
                                                         f"assets/guitar-acoustic/{note}.mp3")
                     for note in ("C4", "Cs4", "D4", "Ds4", "E4", "F4", "Fs4", "G4", "Gs4", "A4", "As4", "B4")},
                  "guitar-acoustic-license": ("LICENSE.md", "assets/guitar-acoustic/LICENSE.md"),
                  "guitar-acoustic-sources": ("sample-source-info.txt", "assets/guitar-acoustic/sample-source-info.txt")},
        "git_blobs": {"guitar-acoustic-c4": "9649e0e9fd72608342c95e22a71609a96ad4dbf8",
                      "guitar-acoustic-cs4": "52b104803b12e016d542c237edd6982e72fd69ba",
                      "guitar-acoustic-d4": "32c010d975402925b175c76bcbb3967a7738648a",
                      "guitar-acoustic-ds4": "c9aaae1e7de648cbe50d5cd3a5ef52e862690df7",
                      "guitar-acoustic-e4": "4b22dcd424038c8f4632dc810cea7c1574a12180",
                      "guitar-acoustic-f4": "5cf6f4e7b518845bb3a4bc6e1f9cd59c5cab2fa5",
                      "guitar-acoustic-fs4": "b7fdde7451a783e253254018d7734ca5db1b9519",
                      "guitar-acoustic-g4": "f2442ff4492f189c0203d1b72ef85a54ba5fb856",
                      "guitar-acoustic-gs4": "627dbdcd4922a94828cae6b85b4185f8620e8d37",
                      "guitar-acoustic-a4": "1558019bfaefb164e250b204aabcffb8d77914ac",
                      "guitar-acoustic-as4": "2d0972a4e99c8389ec0200c60d4d63ede2c1b9ea",
                      "guitar-acoustic-b4": "9be9e04c3c8aedfe6ca1cfbaaecfdf8e20a4e679",
                      "guitar-acoustic-license": "a41abbc4e9d8563bcee9a80ca73aedb4fa2fb7e3",
                      "guitar-acoustic-sources": "cdc072f79253df1dcb2dc2a007710b2b62267ec6"},
        "output": "guitar-acoustic", "folder": True,
    },
}

# 🎛 The registered voices: name → icon, the Tone instrument this module exports and its options. A player builds
# ``new module[instrument]({...options, volume})`` and awaits ``loaded()``; the receipt lists them, so a page can offer
# them before Tone loads. 🎸 is a Sampler of the adopted guitar-acoustic recordings (its ``baseUrl`` is resolved
# against the module, so build guitar-acoustic into the same folder).
VOICES = {
    "sine": {"icon": "〰️", "instrument": "Synth", "options": {"oscillator": {"type": "sine"}}},
    "triangle": {"icon": "🔺", "instrument": "Synth", "options": {"oscillator": {"type": "triangle"}}},
    "square": {"icon": "🟥", "instrument": "Synth", "options": {"oscillator": {"type": "square"}}},
    "sawtooth": {"icon": "🪚", "instrument": "Synth", "options": {"oscillator": {"type": "sawtooth"}}},
    "guitar": {"icon": "🎸", "instrument": "Sampler", "options": {
        "urls": {Path(path).stem.replace("s", "#"): Path(path).name   # Cs4.mp3 plays C#4 (= D♭4)
                 for path, _ in ADOPTED["guitar-acoustic"]["files"].values() if path.endswith(".mp3")},
        "baseUrl": "./" + ADOPTED["guitar-acoustic"]["output"] + "/", "release": 1}},
}
TONE_ENTRY = """import {Context} from 'tone/build/esm/core/context/Context.js';
import {getContext, setContext, start as startTone} from 'tone/build/esm/core/Global.js';
export {Synth} from 'tone/build/esm/instrument/Synth.js';
export {Sampler} from 'tone/build/esm/instrument/Sampler.js';
import {ToneAudioBuffer} from 'tone/build/esm/core/context/ToneAudioBuffer.js';
export const loaded = () => ToneAudioBuffer.loaded();   // every Sampler buffer has arrived
export const voices = """ + json.dumps(VOICES, ensure_ascii=False) + """;
for (const {options} of Object.values(voices))
    if (options.baseUrl) options.baseUrl = new URL(options.baseUrl, import.meta.url).href;
export {getContext};
export const now = () => getContext().now();
let configured = false;
export function start() {
    if (!configured) {
        setContext(new Context({clockSource: 'timeout'}));
        configured = true;
    }
    return startTone();
}
"""
TONE_EXPORTS = ("Synth", "Sampler", "loaded", "voices", "start", "now", "getContext")
# 🎨 The registered grammars of the build-time highlighter (TextMate grammars and VS Code themes, as Shiki ships them).
# Its HTML carries both themes' colors inline as light-dark(), so a page follows its color-scheme with no highlighter
# JS or CSS; the JavaScript regex engine keeps the module free of .wasm.
SHIKI_LANGUAGES = ("python", "javascript", "typescript", "json", "shellscript", "html", "css", "yaml", "toml", "diff",
                   "sql", "markdown")
SHIKI_ENTRY = "".join(f"import l{i} from 'shiki/langs/{name}.mjs';\n" for i, name in enumerate(SHIKI_LANGUAGES)) + """
import {createHighlighterCoreSync} from 'shiki/core';
import {createJavaScriptRegexEngine} from 'shiki/engine/javascript';
import light from 'shiki/themes/github-light.mjs';
import dark from 'shiki/themes/github-dark.mjs';
const highlighter = createHighlighterCoreSync({
    themes: [light, dark], engine: createJavaScriptRegexEngine(),
    langs: [""" + ", ".join(f"l{i}" for i in range(len(SHIKI_LANGUAGES))) + """],
});
export const languages = highlighter.getLoadedLanguages();   // the names above and their aliases (py, js, bash, yml …)
export function codeToHtml(code, options = {}) {
    return highlighter.codeToHtml(code, {lang: 'text', themes: {light: 'github-light', dark: 'github-dark'},
                                         defaultColor: 'light-dark()', ...options});
}
"""



def _node(*argv, cwd=HERE, stdin=None):
    return _cli.run_command(
        _cli.Command([os.environ.get("NODE", "node"), *map(str, argv)]),
        cwd=cwd, stdin=stdin, timeout=120, check=True, max_output_bytes=2_000_000,
    ).stdout


def _bundle(entry, out, *, cwd, exports, absent=None):
    """Delegate bundling to the pinned esbuild; require one self-contained ESM.

    ``absent`` maps an import the delivery leaves out to the stub module that stands in for it."""
    with tempfile.TemporaryDirectory() as tmp:
        meta = Path(tmp) / "meta.json"
        stubs = []
        for index, (specifier, text) in enumerate((absent or {}).items()):
            stub = Path(tmp) / f"absent-{index}.mjs"
            stub.write_text(text, encoding="utf-8")
            stubs.append(f"--alias:{specifier}={stub}")
        _node(HERE / "node_modules/esbuild/bin/esbuild",
              "--bundle", "--minify", "--format=esm", "--platform=browser", "--target=es2022",
              "--legal-comments=eof", "--log-level=warning", f"--metafile={meta}", *stubs,
              f"--outfile={out}", cwd=cwd, stdin=entry)
        result = json.loads(meta.read_text(encoding="utf-8"))
    outputs = list(result["outputs"].values())
    if len(outputs) != 1 or outputs[0]["imports"] or set(outputs[0]["exports"]) != set(exports):
        raise ValueError("expected exactly one closed ES module with the declared exports")
    return result["inputs"]


def _measure(*paths):
    node, *gzip_bytes = json.loads(_node(
        "-p", "JSON.stringify([process.versions.node,...process.argv.slice(1).map(f=>require('zlib')"
        ".gzipSync(require('fs').readFileSync(f)).length)])", *paths))
    return node, [{"bytes": len(data), "gzip_bytes": size, "sha256": hashlib.sha256(data).hexdigest()}
                  for data, size in zip((p.read_bytes() for p in paths), gzip_bytes, strict=True)]


def _write_report(path, report):
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def _bundled_licenses(inputs, path):
    """Write the license of every locked package that went into a bundle; return those package names."""
    packages = sorted({m.group(1) for m in (re.search(r"node_modules/((?:@[^/]+/)?[^/]+)", name)
                                          for name in inputs) if m})
    licenses = []
    for name in packages:
        root = HERE / "node_modules" / name
        package = json.loads((root / "package.json").read_text(encoding="utf-8"))
        found = next((root / c for c in ("LICENSE.md", "LICENSE", "LICENSE.txt", "license", "license.md")
                      if (root / c).is_file()), None)
        text = found.read_bytes().decode("utf-8", "replace") if found else ""
        if not text:
            raise ValueError("license missing for " + name)
        licenses.append(f"{name}@{package['version']} ({package['license']})\n{text}")
    path.write_bytes("\n\n----------------\n\n".join(licenses).encode("utf-8"))
    return packages


def build_shiki(out):
    """🎨 One closed build-time highlighter from the locked Shiki: codeToHtml(code, {lang}) returns colored HTML."""
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    pins = json.loads((HERE / "package.json").read_text(encoding="utf-8"))
    target = out / "shiki.mjs"
    exports = ("codeToHtml", "languages")
    packages = _bundled_licenses(_bundle(SHIKI_ENTRY, target, cwd=HERE, exports=exports), out / "shiki.LICENSE.txt")
    node, (bundle,) = _measure(target)
    return _write_report(out / "shiki.build.json", {
        "schema": "makimono-shiki-build/1", "node": node, "shiki": pins["dependencies"]["shiki"],
        "esbuild": pins["devDependencies"]["esbuild"], "exports": list(exports), "languages": list(SHIKI_LANGUAGES),
        "themes": {"light": "github-light", "dark": "github-dark"}, "packages": packages, "bundle": bundle,
        "lock_sha256": hashlib.sha256((HERE / "package-lock.json").read_bytes()).hexdigest()})


def build_tone(out):
    """Preserve the existing PSWB playback exports and output names; 🎛 the registered VOICES go in the module and the receipt."""
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    pins = json.loads((HERE / "package.json").read_text(encoding="utf-8"))
    target = out / "tone-studio.min.js"
    packages = _bundled_licenses(_bundle(TONE_ENTRY, target, cwd=HERE, exports=TONE_EXPORTS),
                                 out / "tone-studio.LICENSE.txt")
    node, (subset, full_umd) = _measure(target, HERE / "node_modules/tone/build/Tone.js")
    # Existing receipt fields and schema are kept for consumers of this artifact.
    report = {"schema": "pswb-audio-build/1", "node": node, "tone": pins["dependencies"]["tone"],
              "esbuild": pins["devDependencies"]["esbuild"], "exports": list(TONE_EXPORTS), "voices": VOICES,
              "packages": packages, "subset": subset, "full_umd": full_umd,
              "lock_sha256": hashlib.sha256((HERE / "package-lock.json").read_bytes()).hexdigest()}
    return _write_report(out / "tone-studio.build.json", report)


def file_origin(provider, key):
    """Where one declared file comes from: the provider's origin, unless that file names its own (``origins``)."""
    return provider.get("origins", {}).get(key, provider["origin"])


def prepare_adopted(name, root, adopt_tool):
    """Stage declared upstream files using the existing js_adopt provider."""
    provider = ADOPTED[name]
    root, adopt_tool = Path(root).resolve(), Path(adopt_tool).resolve()
    root.mkdir(parents=True, exist_ok=True)
    for key, (path, destination) in provider["files"].items():
        origin = file_origin(provider, key)
        target = Path(destination)
        if origin["source"] == "npm":
            command = ("add-npm", origin["package"], origin["version"])
            rename = ("--as", target.name)
        elif origin["source"] is None:
            command = ("add", origin["repository"], origin["ref"])
            if target.name != Path(path).name:
                raise ValueError("Git adoption must retain the source filename")
            rename = ()
        else:
            raise ValueError("unsupported adoption source")
        _cli.run_command(
            _cli.Command([sys.executable, "-S", str(adopt_tool), "--root", str(root),
                          *command, path, "--name", key, *rename,
                          "--dest", target.parent.as_posix(), "--license", origin["license"],
                          *(("--allow-license",) if origin.get("license_reviewed") else ())]),
            cwd=root, timeout=180, check=True, max_output_bytes=4_000_000,
        )


def adopted_sources(name, lock):
    """Select exact declared upstream files from a canonical js-adopt receipt."""
    provider = ADOPTED[name]
    expected = provider["files"]
    if lock.get("schema") != "js-adopt/1" or not isinstance(lock.get("files"), list):
        raise ValueError("expected js-adopt/1")
    selected = {}
    for row in lock["files"]:
        key = row.get("name")
        if key not in expected:
            continue
        if (key in selected or any(row.get(k) != v for k, v in file_origin(provider, key).items())
                or (row.get("path"), row.get("destination")) != expected[key]):
            raise ValueError(f"{name} adoption differs from the declared release")
        selected[key] = row
    if set(selected) != set(expected):
        raise ValueError(f"missing {name} adoption files")
    return selected


def verify_original_blobs(name, root, sources):
    """Verify independently pinned Git object identities before bundling."""
    blobs = ADOPTED[name].get("git_blobs", {})
    for key, expected in blobs.items():
        raw = (root / sources[key]["destination"]).read_bytes()
        digest = hashlib.sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()
        if digest != expected:
            raise ValueError(f"{name} original Git blob mismatch: {key}")


def build_adopted(name, out, adopt_root, adopt_tool):
    """Convert a verified upstream browser distribution into one closed ESM (a native one as is, a folder one as its files)."""
    provider = ADOPTED[name]
    adopt_root, adopt_tool = Path(adopt_root).resolve(), Path(adopt_tool).resolve()
    sources = adopted_sources(name, json.loads((adopt_root / "js.lock.json").read_text(encoding="utf-8")))
    _cli.run_command(_cli.Command([sys.executable, "-S", str(adopt_tool),
                                  "--root", str(adopt_root), "check"]),
                     timeout=120, check=True)
    verify_original_blobs(name, adopt_root, sources)
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    target = out / provider["output"]
    (out / f"{name}.LICENSE.txt").write_bytes((adopt_root / sources[f"{name}-license"]["destination"]).read_bytes())
    if provider.get("folder"):    # 🎸 files (not a module) in out/<output>/, each measured in the receipt
        folder = out / provider["output"]
        folder.mkdir(exist_ok=True)
        files = {}
        for key, row in sources.items():
            if key != f"{name}-license":
                data = (adopt_root / row["destination"]).read_bytes()
                (folder / Path(row["destination"]).name).write_bytes(data)
                files[Path(row["destination"]).name] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        return _write_report(out / f"{name}.build.json", {
            "schema": f"makimono-{name}-build/1", "folder": provider["output"], "files": files,
            "sources": sources, "git_blobs": provider["git_blobs"]})
    if provider.get("native"):
        data = (adopt_root / sources[name]["destination"]).read_bytes()
        target.write_bytes(data)
        module = {"bytes": len(data), "gzip_bytes": len(gzip.compress(data, mtime=0)),
                  "sha256": hashlib.sha256(data).hexdigest()}
        return _write_report(out / f"{name}.build.json", {
            "schema": f"makimono-{name}-build/1", "native": True, "module": module,
            "sources": sources, "git_blobs": provider["git_blobs"]})
    _bundle(provider["entry"], target, cwd=adopt_root, exports=provider["exports"], absent=provider.get("absent"))
    node, (bundle, original) = _measure(target, adopt_root / sources[name]["destination"])
    report = {
        "schema": f"makimono-{name}-build/1", "node": node,
        "esbuild": json.loads((HERE / "package.json").read_text())["devDependencies"]["esbuild"],
        "exports": list(provider["exports"]), "bundle": bundle, "original": original,
        "sources": sources, "lock_sha256": hashlib.sha256((HERE / "package-lock.json").read_bytes()).hexdigest(),
    }
    if "git_blobs" in provider:
        report["git_blobs"] = provider["git_blobs"]
    return _write_report(out / f"{name}.build.json", report)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", choices=("tone", "shiki", *ADOPTED))
    parser.add_argument("out", type=Path)
    parser.add_argument("--adopt-root", type=Path)
    parser.add_argument("--adopt-tool", type=Path)
    args = parser.parse_args(argv)
    if args.tool in ADOPTED:
        if args.adopt_tool is None:
            parser.error(f"{args.tool} requires --adopt-tool")
        if args.adopt_root is None:
            with tempfile.TemporaryDirectory(prefix="makimono-adopt-") as directory:
                prepare_adopted(args.tool, directory, args.adopt_tool)
                result = build_adopted(args.tool, args.out, directory, args.adopt_tool)
        else:
            result = build_adopted(args.tool, args.out, args.adopt_root, args.adopt_tool)
    else:
        if args.adopt_root is not None or args.adopt_tool is not None:
            parser.error(f"{args.tool} does not use an adoption workspace")
        result = {"tone": build_tone, "shiki": build_shiki}[args.tool](args.out)
    print(json.dumps(result, separators=(",", ":")))


if __name__ == "__main__":
    main()
