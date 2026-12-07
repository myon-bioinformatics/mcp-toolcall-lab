"""Generate optional, single-file browser ES modules from selected providers.

The Tone entry is extracted from PSWB at a13b029d159bc381e8fea7b4c0ab09d3f5c9834c.
ExcelJS uses its upstream browser distribution, not Ironmate's Node oracle.
Run npm ci --ignore-scripts in this directory before building. No runtime
installation, acquisition, player, spreadsheet engine or Pages UI lives here.
"""
from __future__ import annotations

import argparse, hashlib, json, os, re, runpy, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
_cli = runpy.run_path(str(ROOT / "src/mcp_toolcall_lab/vendor_support.py"))["load_cli_args"]()

TONE_ENTRY = """import {Context} from 'tone/build/esm/core/context/Context.js';
import {getContext, setContext, start as startTone} from 'tone/build/esm/core/Global.js';
export {Synth} from 'tone/build/esm/instrument/Synth.js';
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
TONE_EXPORTS = ("Synth", "start", "now", "getContext")
EXCELJS_VERSION = "4.4.0"
# The exact npm release is already recorded in Ironmate's package-lock.json
# at 83e3466785ea9408de9ffa755b8183341b092abc. Only the upstream browser
# bundle is adopted here; no ExcelJS dependency tree is installed.
EXCELJS_INTEGRITY = "sha512-XctvKaEMaj1Ii9oDOqbW/6e1gXknSY4g/aLCDicOXqBE4M0nRWkUu0PTp++UPNzoFY12BNHMfs/VadKIS6llvg=="
EXCELJS_ENTRY = """import ExcelJS from './assets/exceljs.min.js';
export default ExcelJS;
export const Workbook = ExcelJS.Workbook;
"""


def _node(*argv, cwd=HERE, stdin=None):
    return _cli.run_command(
        _cli.Command([os.environ.get("NODE", "node"), *map(str, argv)]),
        cwd=cwd, stdin=stdin, timeout=120, check=True, max_output_bytes=2_000_000,
    ).stdout


def _bundle(entry, out, *, cwd, exports):
    """Delegate bundling to the pinned esbuild; require one self-contained ESM."""
    with tempfile.TemporaryDirectory() as tmp:
        meta = Path(tmp) / "meta.json"
        _node(HERE / "node_modules/esbuild/bin/esbuild",
              "--bundle", "--minify", "--format=esm", "--platform=browser", "--target=es2022",
              "--legal-comments=eof", "--log-level=warning", f"--metafile={meta}",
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


def build_tone(out):
    """Preserve the existing PSWB playback exports and output names."""
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    pins = json.loads((HERE / "package.json").read_text(encoding="utf-8"))
    target = out / "tone-studio.min.js"
    inputs = _bundle(TONE_ENTRY, target, cwd=HERE, exports=TONE_EXPORTS)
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
    (out / "tone-studio.LICENSE.txt").write_bytes("\n\n----------------\n\n".join(licenses).encode("utf-8"))
    node, (subset, full_umd) = _measure(target, HERE / "node_modules/tone/build/Tone.js")
    # Existing receipt fields and schema are kept for consumers of this artifact.
    report = {"schema": "pswb-audio-build/1", "node": node, "tone": pins["dependencies"]["tone"],
              "esbuild": pins["devDependencies"]["esbuild"], "exports": list(TONE_EXPORTS),
              "packages": packages, "subset": subset, "full_umd": full_umd,
              "lock_sha256": hashlib.sha256((HERE / "package-lock.json").read_bytes()).hexdigest()}
    return _write_report(out / "tone-studio.build.json", report)


def exceljs_sources(lock):
    """Select the two exact upstream files from an existing js-adopt receipt."""
    expected = {"exceljs": ("dist/exceljs.min.js", "assets/exceljs.min.js"),
                "exceljs-license": ("LICENSE", "assets/exceljs.LICENSE.txt")}
    if lock.get("schema") != "js-adopt/1" or not isinstance(lock.get("files"), list):
        raise ValueError("expected js-adopt/1")
    selected = {}
    for row in lock["files"]:
        name = row.get("name")
        if name not in expected:
            continue
        if (name in selected or row.get("source") != "npm" or row.get("package") != "exceljs"
                or row.get("version") != EXCELJS_VERSION or row.get("tarball_integrity") != EXCELJS_INTEGRITY
                or (row.get("path"), row.get("destination")) != expected[name]):
            raise ValueError("ExcelJS adoption differs from the declared npm release")
        selected[name] = row
    if set(selected) != set(expected):
        raise ValueError("missing ExcelJS adoption files")
    return selected


def build_exceljs(out, adopt_root, adopt_tool):
    """Convert the verified original browser UMD to a one-file ES module."""
    adopt_root, adopt_tool = Path(adopt_root).resolve(), Path(adopt_tool).resolve()
    sources = exceljs_sources(json.loads((adopt_root / "js.lock.json").read_text(encoding="utf-8")))
    _cli.run_command(_cli.Command([sys.executable, "-S", str(adopt_tool),
                                  "--root", str(adopt_root), "check"]),
                     timeout=120, check=True)
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    target = out / "exceljs.mjs"
    _bundle(EXCELJS_ENTRY, target, cwd=adopt_root, exports=("Workbook", "default"))
    (out / "exceljs.LICENSE.txt").write_bytes((adopt_root / sources["exceljs-license"]["destination"]).read_bytes())
    node, (bundle, original) = _measure(target, adopt_root / sources["exceljs"]["destination"])
    return _write_report(out / "exceljs.build.json", {
        "schema": "makimono-exceljs-build/1", "node": node,
        "esbuild": json.loads((HERE / "package.json").read_text())["devDependencies"]["esbuild"],
        "exports": ["Workbook", "default"], "bundle": bundle, "original": original,
        "sources": sources, "lock_sha256": hashlib.sha256((HERE / "package-lock.json").read_bytes()).hexdigest(),
    })


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", choices=("tone", "exceljs"))
    parser.add_argument("out", type=Path)
    parser.add_argument("--adopt-root", type=Path)
    parser.add_argument("--adopt-tool", type=Path)
    args = parser.parse_args(argv)
    if args.tool == "exceljs":
        if args.adopt_root is None or args.adopt_tool is None:
            parser.error("exceljs requires --adopt-root and --adopt-tool")
        result = build_exceljs(args.out, args.adopt_root, args.adopt_tool)
    else:
        if args.adopt_root is not None or args.adopt_tool is not None:
            parser.error("tone does not use an adoption workspace")
        result = build_tone(args.out)
    print(json.dumps(result, separators=(",", ":")))


if __name__ == "__main__":
    main()
