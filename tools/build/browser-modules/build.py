"""Generate optional, single-file browser ES modules from selected providers.

The Tone entry is extracted from PSWB at a13b029d159bc381e8fea7b4c0ab09d3f5c9834c.
ExcelJS and Plotly use verified upstream browser distributions, not Python or Node reimplementations.
3Dmol, fflate, 🧮 Temml, 🏹 Flechette, 🔢 numpy-ts and 🤗 Transformers.js are already native ES modules: they are
delivered byte for byte, without Node. 🎨 Shiki is bundled from the same npm lock as Tone, into one build-time highlighter.
The sampled voices' recordings (🎸 🎹 🎻 …) are delivered as folders of files beside the Tone module, for its Sampler voices.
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
    # Mermaid 12's official IIFE is closed (no chunks). Replace only the
    # upstream global-export footer with an ESM entry, then use pinned esbuild.
    # npm integrity agrees in nlohmann/json f34c246 and github/gh-aw 99dfcb3.
    "mermaid": {
        "origin": {"source": "npm", "package": "mermaid", "version": "12.4.1", "license": "MIT",
                   "tarball_integrity": "sha512-8uCLCSeow+N6CrNzAB54lbNFipC1DOPXZeOTeSlfvJaNUohg0A9eebmJNxs4Ik/OyEDqmF2thvyCzkwkmNnTtg=="},
        "files": {"mermaid": ("dist/mermaid.min.js", "assets/mermaid/mermaid.min.js"),
                  "mermaid-license": ("LICENSE", "assets/mermaid/LICENSE"),
                  "mermaid-notices": ("THIRD_PARTY_NOTICES", "assets/mermaid/THIRD_PARTY_NOTICES")},
        "origins": {"mermaid-license": {"source": None, "repository": "mermaid-js/mermaid",
                                      "ref": "9667c1be1b0735890aa3d2663b4bc3a9cd5be613", "license": "MIT"}},
        "git_blobs": {"mermaid-license": "2e5daebd2ad0fb200080a27d98aec5f04902acdd"},
        "notices": ("mermaid-notices",),
        "output": "mermaid.min.mjs", "exports": ("default",),
        "iife_footer": 'globalThis["mermaid"] = globalThis.__esbuild_esm_mermaid_nm["mermaid"].default;',
        "entry": """const api = __esbuild_esm_mermaid_nm["mermaid"].default;
api.initialize({startOnLoad: false, securityLevel: 'strict', htmlLabels: false});
export default api;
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
}

# 🎼 The sampled voices: real recordings as nbrosowsky/tonejs-instruments ships them (GitHub, one .mp3 per note, pinned
# commit and Git blobs; its edits are CC-BY 3.0, reviewed — its LICENSE.md and sample-source-info.txt travel with
# every folder). Only instruments whose original recording's licence was confirmed are here:
#   guitar            University of Iowa MIS (free for any use, no restrictions)
#   harmonium         Freesound 330410 by donyaquick (CC0)
#   every other one   VSCO 2 Community Edition, sgossner/VSCO-2-CE@4403009 on GitHub (CC0 1.0)
# voice → (icon, its folder there, {note: Git blob of <note>.mp3}); Cs4 = C♯4 = D♭4. Tone's Sampler plays a recorded
# note as recorded and re-pitches the nearest one for the rest. Each is delivered as a folder beside the Tone module.
SAMPLED = {
    "guitar": ("🎸", "guitar-acoustic", {
        "C4": "9649e0e9fd72608342c95e22a71609a96ad4dbf8", "Cs4": "52b104803b12e016d542c237edd6982e72fd69ba",
        "D4": "32c010d975402925b175c76bcbb3967a7738648a", "Ds4": "c9aaae1e7de648cbe50d5cd3a5ef52e862690df7",
        "E4": "4b22dcd424038c8f4632dc810cea7c1574a12180", "F4": "5cf6f4e7b518845bb3a4bc6e1f9cd59c5cab2fa5",
        "Fs4": "b7fdde7451a783e253254018d7734ca5db1b9519", "G4": "f2442ff4492f189c0203d1b72ef85a54ba5fb856",
        "Gs4": "627dbdcd4922a94828cae6b85b4185f8620e8d37", "A4": "1558019bfaefb164e250b204aabcffb8d77914ac",
        "As4": "2d0972a4e99c8389ec0200c60d4d63ede2c1b9ea", "B4": "9be9e04c3c8aedfe6ca1cfbaaecfdf8e20a4e679"}),
    "piano": ("🎹", "piano", {
        "C4": "9bb45377ea63ceb4409ec52ebd7d46f8342aafc0", "Cs4": "9a7799523b668f8ffed4c1b02619ef6e89a26759",
        "D4": "adfd8e88cb519c10efb2bdc83fc603727d72c617", "Ds4": "f148dff5aae377414767f9a8c1a3e2aff869ba2d",
        "E4": "a1e2e6f85d5cc19dee5d1bc35c8469ed084d2f50", "F4": "955fa757417a40c3ad1058885545bd4331c2749f",
        "Fs4": "f9e80e6f1d5a8fc18ce0e860700edbeef5bfcac1", "G4": "59e486f41d61c6bd30a804b6f7b84b2c82400335",
        "Gs4": "f2edcfeece3c2d7d4bcb18bb3e86175bc59552a3", "A4": "6fd3ccb03a4e602c399260920dac61be45f1283d",
        "As4": "b087e3879e4bcf6152800e344aa3548849d16e0c", "B4": "7198ab7010a8d40ff1e9e35500b10578e4e335c3"}),
    "harmonium": ("🪗", "harmonium", {
        "C4": "f8fa3d0dafaae80e59af145c325b29c592ca8cbe", "Cs4": "e4b9bed769e6b6409bbd8af13f031a2d10ef7fe1",
        "D4": "bb187bcbb3de07a0f9b718310505937742884b23", "Ds4": "c79c2fb20ceed244196accae3e50243431f538db",
        "E4": "a6ba447a1df88570cac5f0e3b24fedf707a3c7c6", "F4": "5975e579c35033831ba8b697ddaa23b365b3b9f0",
        "G4": "a37cdd1df4ab0443bc93ac44c80fbc3a50dea5ed", "Gs4": "51eedeecb4489638e112ea2cf41df9d74c037a7b",
        "A4": "994dd41c1758fd8e9a18b90168b21aefd10ddf29", "As4": "2be49acc295d4059f85f5088462b5d4c2b9e92c6",
        "B4": "32b91b650a407fbabbb33329c4e1518142c65470"}),
    "organ": ("⛪", "organ", {
        "C3": "31fe80db3e9facac0cc0455ea9c47b65ca61e38b", "Ds3": "2559dcc56a5886371e8d4e4b20ecb359e10ef856",
        "Fs3": "7256430f0a1526708850e61d2f2683d0e31fdc46", "A3": "42f1d2aa045f67525d234f595a93020ed083836c",
        "C4": "4e6142e7b9bde67c6448098704ec3fd9f2210171", "Ds4": "acf87b6bd496c0768bcd1ead835db8a065fd0407",
        "Fs4": "652d3bd364735dcf754e439f6543f7def9cff1bd", "A4": "af848614a6e19c7853ec203d3b3b5fd3f0bb86e0",
        "C5": "97c2eaccb5796019bbf4f1c5934a288e3e8fe2b7", "Ds5": "e2b4c98a6e1a6c54f476af886b8b20400de2d7ef",
        "Fs5": "ee664f2400ae59f16e3197f4f5fe8108b3c6309a", "A5": "5bda82d08fc5e1d88196bd1f479c6b3197c75d40"}),
    "harp": ("🎼", "harp", {
        "C3": "daad8dd7df79f2eeb087e3c05b68ba81d7d9b48f", "E3": "a551d2c78e7ab4fc4cb164d1e970ead43082dcd5",
        "G3": "ae2a7eda20ca4171adb8810c5f8bedfd64e55ce1", "B3": "7a3becc855d11f09993ab3769b29538e1751639f",
        "D4": "8e86df12b6987891609fc1600d7bd8330afb25e8", "F4": "adbb88ed404824f979d71fb09b578d669514a6d1",
        "A4": "d4d3a9c924e316fa792a939b49192224359ecbad", "C5": "8984e861eb23582f1beea27cab4fac7b9e9f870f",
        "E5": "6ff51cfcd022ce23a4599a8331fb3f20779b766a", "G5": "3b4acf65033dad9dd8a23013cdcb9234483f3417",
        "B5": "877df4f86aadceb5cf7f0cd9e8cc5cf9b4d7fa90"}),
    "violin": ("🎻", "violin", {
        "G3": "3c9454a1f4bf011293b05ce40b7e426b5450c716", "A3": "21df7a4ad23e176b58aefa8e4002adbd85b682a1",
        "C4": "a0d87d8f374d8d201df54ac15ba671a31674371b", "E4": "cc175581fbda73806292d8cec7830dc6563deb62",
        "G4": "820af1f52cd2a62f1e083a73b6b9ec2ff5fd739b", "A4": "fdec1284d2c24456315f3f2a6118b253241823ae",
        "C5": "7cdf4a5b2135fca006230772b85b6462fd58b596", "E5": "1a4351abef4cecab8235ab96d44dc6513df8b44c",
        "G5": "c559c09829cf35b37156f925b3e0cb3280101728", "A5": "c7d625bea4f7a3319ffe95d3a848237a07fea52c"}),
    "contrabass": ("🎻", "contrabass", {
        "C2": "032ae1ee3d8d59153a144ec7dc3e0d267be3a50f", "D2": "d519ab5ca0213a0a9fc13313890061313fa27d4b",
        "E2": "f445efe4ae4931b6c1c5ea5c77678128c3abbfc5", "Fs2": "c564618865b36331feb016a9619322af96a6ef2c",
        "Gs2": "27c43d10293c3bfb0472df8530a6386740829eef", "A2": "8c0f0e7e95bb19ba43287fa0af4b42f62ca08570",
        "Cs3": "ec65591107ec14c13d477ae5fd0b4d9495a9bdeb", "E3": "f3a4879660f4efff0c8dacf1a1e8676089f3dae5",
        "Gs3": "990b238bf2088a7d2d35d0190a4d2fc7bf68f720", "B3": "d942003bcfd8663cb8498028ef861962cfc16057"}),
    "flute": ("🪈", "flute", {
        "C4": "186f5822be429415df812af5b2c082275c05127c", "E4": "4292a74a0994f4f79c7fe8008e0c94f4a365eba2",
        "A4": "217d28967a9202a3530aa8df9043e21a317d83e4", "C5": "f184ace719a2b41e7d1011397acb5ef34bda8979",
        "E5": "89db47bf9ed935387d85808c539184192a5bc38c", "A5": "206f907797287fa48c3137f1d62be6c163bdd4e9",
        "C6": "83b86027fde989f9e433c151b86970c8fe74a936", "E6": "cae0be107a7bfb9f60b75a3b88f9444abf032f48",
        "A6": "836da103ea1e56d4603b161f72b6ab5fb1c96c77", "C7": "2f0d93a04145c0d90439d72d4898a26cf56026ea"}),
    "bassoon": ("🎶", "bassoon", {
        "G2": "82653724b3a7d9785482245b0b5bcfb3266f31cd", "A2": "4c9736749e4bf2212805662f5031b3dbdd64c0c6",
        "C3": "9fa479532f7bd7f1f598ccf9c12bbed0e2e3afa4", "G3": "b40f11069bb9340885f7b57611c4733cff5783a3",
        "A3": "9bfc03d095e47a52a631cd4bae9acecdb4e27555", "C4": "3d478215edf69ae5d56a4f3c5dcf01309f8ca822",
        "E4": "10eacdff115d3c0e3e0f55f4c54eaa118f42694d", "G4": "7965ef2674c8bb8a98046bd1d1d82b01401e6ceb",
        "A4": "4ad52c6542e3516dbb88856d8dab3db861ef2110", "C5": "b8c1f71c5a784f7179e962d6ef5c5e0af8619b54"}),
    "trumpet": ("🎺", "trumpet", {
        "F3": "c1f8976c6270bb3c47960ea506f6f4c33343c2b2", "A3": "adccf3824553b63e69bdeec9d2e01bef207c402a",
        "C4": "1d8e9c8892b5db8046a3e8b4d73e2ea6dad1ed18", "Ds4": "5e5b7716b01d5312c787d0867ab987e7d370281f",
        "F4": "dd670642a81fa3cc7a0b1a717f5107c588f49c5d", "G4": "61928c569d58308497e5dbc08f4d9f8269b76b44",
        "As4": "c35fac4f37b53b34bc040c4339ee48e0cbb099a0", "D5": "eed0884d1d0364019e448c9ef361735e79dae1a8",
        "F5": "5b2b954f532c6ed8b70a5d335a06b22b65c38116", "A5": "637be491dacef70e4ac21914eddc66b84af9d319",
        "C6": "5cc20282b9dcb9610ac6afd0ca7d03204a4b8876"}),
    "french-horn": ("📯", "french-horn", {
        "A1": "18eb74b181779687f7c15ff9215048e4192f9e85", "C2": "222acdee1b605d9899f87937a354e4ab2575e5bf",
        "Ds2": "73dd513b95ede2d3f2999bee8aea1d947cca5f91", "G2": "f170646833abd1bccc9a1a30054547249bea9411",
        "D3": "2d8bfaac0d8eed0876d3e0627862189230205435", "F3": "a1b47164567da38fcbb858fd4e3d0fe0298b04ca",
        "A3": "8859783b2f9fe528524dba668903777b827ee209", "C4": "b6f9493189009034d4a09085a3216d4acef8120e",
        "D5": "805ac1e858cb6449a38c3c796ff280e8ff1150f4", "F5": "14e2d7bcc1ba20298946b85f157e080b7bdded01"}),
    "trombone": ("🎺", "trombone", {
        "C3": "0fcb0c16188f27af0c900231cc55a4fd2add0872", "D3": "00cc0ba9070fcad71f30821fe10ac9fe7ba133e5",
        "Ds3": "9c3c496bf554862dc351ffbff96eb9a77904fd3f", "F3": "72210d9fecfdad029ed60bcfa2efa796b4de82a6",
        "Gs3": "ef3afc052424b9c63962094f7c782a0ad32b1b57", "As3": "cb19b147bb33471af0b88ab15db0ffa647ff605e",
        "C4": "7aefefeacd168137fd36bd7d70118fabfe908964", "Cs4": "90a9ec8f8cb222d1606d9e40c17f263ada29f23b",
        "D4": "379afbee7a7820ff9bc66c4cba31b35f3b1378a8", "Ds4": "80fd7e4cb2723a5c2b64d8aee3c356398d53edea",
        "F4": "60b882f8501c834e52f5dce7786f007db39b711a"}),
    "tuba": ("🎺", "tuba", {
        "F1": "c4fea9c09cc7faf6a0217742ed19b1bef894c80e", "As1": "847bf773c08f497b1b6a917fd4e24e47653db2a2",
        "Ds2": "3b06e12b27c2f218819afd27d1aa65171f3c6469", "F2": "21d1b48899b32a0af3f39d129540ec0f6f6b8062",
        "As2": "c00da206f3e2e6c7f5954fd0f7d30cb090a9a288", "D3": "fb269806bcaeb1135fb8f823e5a0feb8de4342a1",
        "F3": "dfd328a27b0c959e7d92d699b97afe38740c7788", "As3": "71b1c62237f5951a43f8b14e53ea1b38a35d724e",
        "D4": "7c121a91fea1bd897b2cb91b91a768bf38e375f8"}),
    "xylophone": ("🥁", "xylophone", {
        "G4": "a62330170a270e40bb520acd9ad6aed80a7c80e1", "C5": "82b721cdbe238dcca792bb6d45813862e1a195c0",
        "G5": "89060fad8029f5b12e173ace94993c1140662eb3", "C6": "b8cf585bb5749942cf784d299106d3e91342a103",
        "G6": "c5b78f7bcdde48a6c63d1fe81a7f239dc0f42db4", "C7": "f5c142158071d34da7d8ce4028d1a8207e07325b",
        "G7": "eaa225f9b01f5d700095b6277de01c1d9441f72a", "C8": "35df34340ea226d1a783dd9a887409ab70d34b9a"}),
}
ADOPTED.update({folder: {
    "origin": {"source": None, "repository": "nbrosowsky/tonejs-instruments", "license": "CC-BY-3.0",
               "license_reviewed": True, "ref": "622c2f1c32c8cfce4158ddc3eb26e518ddef37e5"},
    "files": {**{f"{folder}-{note.lower()}": (f"samples/{folder}/{note}.mp3", f"assets/{folder}/{note}.mp3")
                 for note in notes},
              f"{folder}-license": ("LICENSE.md", f"assets/{folder}/LICENSE.md"),
              f"{folder}-sources": ("sample-source-info.txt", f"assets/{folder}/sample-source-info.txt")},
    "git_blobs": {**{f"{folder}-{note.lower()}": blob for note, blob in notes.items()},
                  f"{folder}-license": "a41abbc4e9d8563bcee9a80ca73aedb4fa2fb7e3",
                  f"{folder}-sources": "cdc072f79253df1dcb2dc2a007710b2b62267ec6"},
    "output": folder, "folder": True,
} for _, folder, notes in SAMPLED.values()})

# 🥁 💿 The drum kit and the one-shot effects: recordings two GitHub repositories ship under a stated licence (pinned
# commit and Git blobs; the statement travels with its folder). What that statement does not cover is left out:
# ESC-50's classes outside ESC-10 are CC BY-NC, and Sonic Pi's misc_cineboom has no source page left.
#   sonic-pi   sonic-pi-net/sonic-pi etc/samples: Freesound recordings placed in the public domain (CC0 1.0); its
#              README.md says so and links every original
#   esc-10     karolpiczak/ESC-50, the ESC-10 subset (CC BY 3.0); its LICENSE credits each clip: 🐕 FX_Dog Barking.wav
#              by davidmenke and 🐓 cockeril.wav by Charliefarley, both CC0 originals from Freesound
# folder → (repository, commit, licence, its statement there and that file's Git blob, the recordings' directory,
# {file: Git blob}); voice → (icon, folder, {note: file}). The kit plays each drum on its General MIDI key; an effect
# plays its recording on C4, and Tone's Sampler re-pitches it for every other key.
RECORDED = {
    "sonic-pi": ("sonic-pi-net/sonic-pi", "5aeee7a2da0252f93f032c8ffddef9b9847c5a7e", "CC0-1.0",
                 "etc/samples/README.md", "137f0ff113ec09fd487182beaad8f82076a32742", "etc/samples", {
                     "drum_bass_hard.flac": "9ed00e338657e157e103868da0fb59c5cac30f8f",
                     "drum_snare_hard.flac": "d02f1332dcd82afd43fecde00f7ae87c6c496428",
                     "drum_cymbal_closed.flac": "8c886e135ec37e3b293112a144b556ef1b545d37",
                     "drum_cymbal_open.flac": "bcfee94874de2bb239debab5fcad5e47e40fffc6",
                     "drum_cymbal_hard.flac": "4650289911e4f977d1ec8da68265ad7a148c11f0",
                     "drum_tom_lo_hard.flac": "43f0ca6b483a1b7e58d0fdec5c705d535c08afc6",
                     "drum_tom_mid_hard.flac": "bc40cee8e967ad1cf503b4a9ca14d854af79d083",
                     "drum_tom_hi_hard.flac": "c52cd33688b9aae8b1218261843a275813530d2c",
                     "drum_cowbell.flac": "43e5f38ff7dbea88bfae5d583fce61b137bf8255",
                     "vinyl_scratch.flac": "e20b016e0338bda89ef0d534dd4597be5a0ceb9d",
                     "vinyl_backspin.flac": "4a9dc420949e129780ae5e0037e562decc22198d",
                     "misc_crow.flac": "d69fddb8954f606398318b8fa68f388b781d8aa0",
                     "perc_bell.flac": "da196669103f40a759a3259d29f9f77210f44377",
                     "perc_door.flac": "7933f2b72dd7a160e99a9dff871d49ed63840ccd",
                     "perc_swoosh.flac": "a00d499aa7510e4fb723483f159bbfc6768f0cd1",
                     "perc_snap.flac": "42a8478896928accd5b6fc5cf2ba563739b4f987"}),
    "esc-10": ("karolpiczak/ESC-50", "33c8ce9eb2cf0b1c2f8bcf322eb349b6be34dbb6", "CC-BY-3.0",
               "LICENSE", "7b7f93640c5d9c62c67bdd68a509991b4db61fbd", "audio", {
                   "5-231762-A-0.wav": "95e1b0e93e1612381a4e1ff9e272ab2c555f0ed4",
                   "1-34119-A-1.wav": "43de1c092e659313a0e5354b1553a7138feb97f5"}),
}
STAMPED = {
    "drums": ("🥁", "sonic-pi", {
        "C2": "drum_bass_hard.flac", "D2": "drum_snare_hard.flac", "F#2": "drum_cymbal_closed.flac",
        "A2": "drum_tom_lo_hard.flac", "A#2": "drum_cymbal_open.flac", "B2": "drum_tom_mid_hard.flac",
        "C#3": "drum_cymbal_hard.flac", "D3": "drum_tom_hi_hard.flac", "G#3": "drum_cowbell.flac"}),
    "scratch": ("💿", "sonic-pi", {"C4": "vinyl_scratch.flac"}),
    "backspin": ("⏪", "sonic-pi", {"C4": "vinyl_backspin.flac"}),
    "dog": ("🐕", "esc-10", {"C4": "5-231762-A-0.wav"}),
    "rooster": ("🐓", "esc-10", {"C4": "1-34119-A-1.wav"}),
    "crow": ("🐦", "sonic-pi", {"C4": "misc_crow.flac"}),
    "bell": ("🔔", "sonic-pi", {"C4": "perc_bell.flac"}),
    "door": ("🚪", "sonic-pi", {"C4": "perc_door.flac"}),
    "swoosh": ("💨", "sonic-pi", {"C4": "perc_swoosh.flac"}),
    "snap": ("🫰", "sonic-pi", {"C4": "perc_snap.flac"}),
}
ADOPTED.update({folder: {
    "origin": {"source": None, "repository": repository, "license": licence, "ref": ref,
               **({} if licence == "CC0-1.0" else {"license_reviewed": True})},   # CC0 needs no review flag (js_adopt)
    "files": {**{f"{folder}-{Path(name).stem.lower().replace('_', '-')}": (f"{directory}/{name}", f"assets/{folder}/{name}")
                 for name in blobs},
              f"{folder}-license": (statement, f"assets/{folder}/{Path(statement).name}")},
    "git_blobs": {**{f"{folder}-{Path(name).stem.lower().replace('_', '-')}": blob for name, blob in blobs.items()},
                  f"{folder}-license": statement_blob},
    "output": folder, "folder": True,
} for folder, (repository, ref, licence, statement, statement_blob, directory, blobs) in RECORDED.items()})

# 🎛 The registered voices: name → icon, the Tone instrument this module exports and its options. A player builds
# ``new module[instrument]({...options, volume})`` and awaits ``loaded()``; the receipt lists them, so a page can offer
# them before Tone loads. A sampled voice is a Sampler of its adopted recordings: its ``baseUrl`` is resolved against
# the module, so its folder is built beside it (``build.py tone OUT --adopt-tool ADOPT`` delivers them all).
VOICES = {
    "sine": {"icon": "〰️", "instrument": "Synth", "options": {"oscillator": {"type": "sine"}}},
    "triangle": {"icon": "🔺", "instrument": "Synth", "options": {"oscillator": {"type": "triangle"}}},
    "square": {"icon": "🟥", "instrument": "Synth", "options": {"oscillator": {"type": "square"}}},
    "sawtooth": {"icon": "🪚", "instrument": "Synth", "options": {"oscillator": {"type": "sawtooth"}}},
    **{voice: {"icon": icon, "instrument": "Sampler", "options": {
        "urls": {note.replace("s", "#"): f"{note}.mp3" for note in notes},   # Cs4.mp3 plays C#4 (= D♭4)
        "baseUrl": f"./{folder}/", "release": 1}} for voice, (icon, folder, notes) in SAMPLED.items()},
    **{voice: {"icon": icon, "instrument": "Sampler", "options": {"urls": notes, "baseUrl": f"./{folder}/", "release": 1}}
       for voice, (icon, folder, notes) in STAMPED.items()},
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
    node, *metrics = json.loads(_node(
        "-p", "JSON.stringify([process.versions.node,...process.argv.slice(1).map(f=>{"
        "const data=require('fs').readFileSync(f);return {bytes:data.length,"
        "gzip_bytes:require('zlib').gzipSync(data).length,"
        "sha256:require('crypto').createHash('sha256').update(data).digest('hex')}})])", *paths))
    return node, metrics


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
    """Stage declared upstream files with js_adopt and its CCCC npm tarball cache."""
    provider = ADOPTED[name]
    root, adopt_tool = Path(root).resolve(), Path(adopt_tool).resolve()
    root.mkdir(parents=True, exist_ok=True)
    for key, (path, destination) in provider["files"].items():
        origin = file_origin(provider, key)
        target = Path(destination)
        if origin["source"] == "npm":
            command = ("add-npm", origin["package"], origin["version"])
            rename = ("--as", target.name, "--npm-cache-provider", str(ROOT / "makimonolib/_cacherecycle.py"))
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


def adopted_entry(provider, original):
    """Use the declared entry; for a pinned closed IIFE, replace its exact global export.

    Fail closed if the upstream build footer changes. Do not evaluate source,
    replace arbitrary occurrences, or add a Mermaid parser.
    """
    if "iife_footer" not in provider:
        return provider["entry"]
    source, sep, tail = original.read_text(encoding="utf-8").rpartition(provider["iife_footer"])
    if not sep or not re.fullmatch(r"\s*(?://[#@] sourceMappingURL=[^\r\n]+)?\s*", tail):
        raise ValueError("upstream IIFE footer changed")
    return source.rstrip() + "\n" + provider["entry"]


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
    license_text = (adopt_root / sources[f"{name}-license"]["destination"]).read_bytes()
    for key in provider.get("notices", ()):
        license_text += b"\n\n" + (adopt_root / sources[key]["destination"]).read_bytes()
    (out / f"{name}.LICENSE.txt").write_bytes(license_text)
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
    original_path = adopt_root / sources[name]["destination"]
    _bundle(adopted_entry(provider, original_path), target, cwd=adopt_root,
            exports=provider["exports"], absent=provider.get("absent"))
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
        if args.adopt_tool is not None and args.tool != "tone":
            parser.error(f"{args.tool} does not use an adoption workspace")
        if args.adopt_root is not None and args.adopt_tool is None:
            parser.error("--adopt-root needs --adopt-tool")
        result = {"tone": build_tone, "shiki": build_shiki}[args.tool](args.out)
        if args.adopt_tool is not None:    # 🎼 tone … and every sampled voice's recordings beside the module
            with tempfile.TemporaryDirectory(prefix="makimono-adopt-") as directory:
                result["recordings"] = list(dict.fromkeys(      # each folder a voice's baseUrl names, once
                    voice["options"]["baseUrl"][2:-1] for voice in VOICES.values() if "baseUrl" in voice["options"]))
                for folder in result["recordings"]:
                    if args.adopt_root is None:
                        prepare_adopted(folder, directory, args.adopt_tool)
                    build_adopted(folder, args.out, args.adopt_root or directory, args.adopt_tool)
    print(json.dumps(result, separators=(",", ":")))


if __name__ == "__main__":
    main()
