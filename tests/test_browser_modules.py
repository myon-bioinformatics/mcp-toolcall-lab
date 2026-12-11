"""Test the actual optional ESM build in one existing CI lane, not the default runtime."""
import base64, hashlib, io, json, math, os, random, runpy, shutil, sys, tempfile, zipfile
from pathlib import Path

import pytest
from makimonolib.browser_entry import JSExpr, await_, entry_module, js, new
from makimonolib.esm import call_node
from makimonolib.model_prepare import prepare_model_file
from makimonolib.vendor_support import load_cli_args

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "tools/build/browser-modules"
CLI = load_cli_args()
_builder = runpy.run_path(str(BUILDER / "build.py"))
RECORDINGS = [folder for _, folder, _ in _builder["SAMPLED"].values()]
STAMPS = {folder: row[2] for folder, row in _builder["RECORDED"].items()}
del _builder


@pytest.mark.parametrize("name", ["exceljs", "plotly", "mermaid", "3dmol", "fflate", "temml", "flechette", "numpy-ts",
                                  "transformers", "onnxruntime-web", "duckdb", "duckdb-eh", *RECORDINGS, *STAMPS])
def test_adopted_receipt_contract(name, tmp_path):
    module = runpy.run_path(str(BUILDER / "build.py"))
    provider = module["ADOPTED"][name]
    select = module["adopted_sources"]
    rows = [
        {"name": key, **module["file_origin"](provider, key), "path": path, "destination": destination}
        for key, (path, destination) in provider["files"].items()   # a file may name its own origin (a license)
    ]
    assert set(select(name, {"schema": "js-adopt/1", "files": rows})) == set(provider["files"])
    for bad in (rows[:1], rows + rows[:1], [{**rows[0], "destination": "wrong.js"}, rows[1]],
                [{**rows[0], **{key: "changed" for key in provider["origin"]}}, rows[1]]):
        with pytest.raises(ValueError):
            select(name, {"schema": "js-adopt/1", "files": bad})
    if "git_blobs" in provider:
        sources = select(name, {"schema": "js-adopt/1", "files": rows})
        for row in rows:
            path = tmp_path / row["destination"]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"changed")
        with pytest.raises(ValueError, match="original Git blob mismatch"):
            module["verify_original_blobs"](name, tmp_path, sources)


@pytest.mark.parametrize("name,command,license_id", [
    ("exceljs", "add-npm", "MIT"),
    ("plotly", "add", "MIT"),
    ("mermaid", "add-npm", "MIT"),
    ("3dmol", "add-npm", "BSD-3-Clause"),
    ("fflate", "add-npm", "MIT"),
    ("temml", "add-npm", "MIT"),
    ("flechette", "add-npm", "BSD-3-Clause"),
    ("numpy-ts", "add-npm", "MIT"),
    ("transformers", "add-npm", "Apache-2.0"),
    ("onnxruntime-web", "add-npm", "MIT"),
    ("duckdb", "add-npm", "MIT"),
    ("duckdb-eh", "add-npm", "MIT"),
    *((folder, "add", "CC-BY-3.0") for folder in RECORDINGS),
    *((folder, "add", licence) for folder, licence in STAMPS.items()),
])
def test_prepare_adopted_uses_declared_paths_and_canonical_provider(name, command, license_id, tmp_path):
    from unittest.mock import patch
    module = runpy.run_path(str(BUILDER / "build.py"))
    prepare = module["prepare_adopted"]
    provider = module["ADOPTED"][name]
    root = tmp_path / "moved 日本語"
    tool = tmp_path / "adopt.py"
    with patch.object(prepare.__globals__["_cli"], "run_command") as run:
        prepare(name, root, tool)
    assert run.call_count == len(provider["files"])
    for call, (key, (source, destination)) in zip(run.call_args_list, provider["files"].items(), strict=True):
        target = Path(destination)
        origin = module["file_origin"](provider, key)
        # 🦆 The engines' npm tarballs carry no license file: that one file is adopted from the release's commit.
        own = key in provider.get("origins", {})
        assert own == (origin is not provider["origin"]) and (not own or key == name + "-license")
        command = "add" if own else command
        identity = (origin["package"], origin["version"]) if command == "add-npm" else (origin["repository"], origin["ref"])
        rename = ("--as", target.name) if command == "add-npm" else ()
        assert origin["license"] == license_id
        assert call.args[0].argv == (
            sys.executable, "-S", str(tool.resolve()), "--root", str(root.resolve()),
            command, *identity, source, "--name", key, *rename,
            *(("--npm-cache-provider", str(ROOT / "makimonolib/_cacherecycle.py")) if command == "add-npm" else ()),
            "--dest", target.parent.as_posix(), "--license", license_id,
            *(("--allow-license",) if origin.get("license_reviewed") else ()))   # 🎸 CC-BY 3.0: reviewed, so allowed
        assert call.kwargs == {"cwd": root.resolve(), "timeout": 180, "check": True, "max_output_bytes": 4_000_000}


def test_mermaid_iife_conversion_is_exact_and_fails_closed(tmp_path):
    module = runpy.run_path(str(BUILDER / "build.py"))
    provider = module["ADOPTED"]["mermaid"]
    entry = module["adopted_entry"]
    raw = tmp_path / "upstream.js"
    body = 'var __esbuild_esm_mermaid_nm = {};'
    raw.write_text(body + "\n" + provider["iife_footer"] + "\n//# sourceMappingURL=mermaid.min.js.map\n")
    assert entry(provider, raw) == body + "\n" + provider["entry"]
    for invalid in (body, body + provider["iife_footer"] + "\nrunUnexpected();"):
        raw.write_text(invalid)
        with pytest.raises(ValueError, match="footer changed"):
            entry(provider, raw)


def test_python_entry_module_without_node(tmp_path):
    data = {"text": '日本語🧬</script>"\\', "__proto__": {"value": 7}}
    source = entry_module("./provider.mjs", "export const observed = input;", data=data)
    assert "</script>" not in source
    assert source.startswith('const load = () => import("./provider.mjs");\n')
    with pytest.raises(ValueError):
        entry_module("./provider.mjs", "", data={"bad": float("nan")})
    with pytest.raises(ValueError):
        entry_module("", "")
    # A separate no-site Python process generates the same source with an empty
    # PATH. This deliberately does not import the package or start an engine.
    provider = ROOT / "makimonolib/browser_entry.py"
    script = (
        "import json, runpy, sys;"
        "f=runpy.run_path(sys.argv[1])['entry_module'];"
        "sys.stdout.write(f('./provider.mjs','export const observed = input;',"
        "data=json.loads(sys.argv[2])))"
    )
    result = CLI.run_command(CLI.Command([sys.executable, "-S", "-c", script,
                                          str(provider), json.dumps(data)]),
                             env={**os.environ, "PATH": ""}, timeout=10, check=True)
    assert result.stdout == source


def test_named_entry_module_contract():
    source = entry_module({"sheet": "./exceljs.mjs", "__proto__": "./</script>.mjs"},
                          "export const observed = input;", data={"values": [3, 5]})
    assert source.startswith("const modules = JSON.parse(")
    assert "Object.hasOwn(modules, name)" in source
    assert "return import(modules[name]);" in source
    assert "</script>" not in source
    for bad in ({}, {"": "./x.mjs"}, {"x": ""}, {"x": 1}, {1: "./x.mjs"}, [], None):
        with pytest.raises(ValueError):
            entry_module(bad, "")


def test_static_entry_module_contract():
    specifiers = {"./exceljs.mjs": ("Workbook",),
                  "./plotly.min.mjs": {"default": "Plotly", "newPlot": "newPlot", "a-b": "alias"}}
    body = "export const result = input;"
    source = entry_module(specifiers, body, data={"text": "日本語</script>🧬"})
    assert source.startswith('import { Workbook } from "./exceljs.mjs";\n'
                             'import { default as Plotly, newPlot, "a-b" as alias } from "./plotly.min.mjs";\n')
    assert "await load" not in source and "</script>" not in source
    assert source.endswith(body + "\n")
    assert "</script>" not in entry_module({"./</script>.mjs": {"</script>": "safe"}}, "")
    for bad in ({}, {"./x": ()}, {"./x": ["input"]}, {"./x": ["await"]},
                {"./x": ["a;alert(1)"]}, {"./x": ["same"], "./y": ["same"]},
                {"./x": ["same", "same"]}, {"./x": {"default": "default"}},
                {"./x": {3: "x"}}, {"./x": ["x", 5]}, {"name": "./x", "./y": ["Y"]},
                {"": ["A"]}, {"./x": {"": "a"}}, {"./x": ["eval"]}, {"./x": ["arguments"]}):
        with pytest.raises(ValueError):
            entry_module(bad, "")
    # Static entries also generate without Node, site packages or PATH.
    provider = ROOT / "makimonolib/browser_entry.py"
    script = ('import json,runpy,sys;'
              'f=runpy.run_path(sys.argv[1])["entry_module"];'
              'sys.stdout.write(f(json.loads(sys.argv[2]),sys.argv[3],data=json.loads(sys.argv[4])))')
    result = CLI.run_command(CLI.Command([sys.executable, "-S", "-c", script,
        str(provider), json.dumps(specifiers), body, json.dumps({"text": "日本語</script>🧬"})]),
        env={**os.environ, "PATH": ""}, timeout=10, check=True)
    assert result.stdout == source


def test_const_entry_module_contract():
    specifiers = {"./provider.mjs": ("Workbook",)}
    consts = {"label": "日本語</script>🧬", "options": {"__proto__": {"value": 7}, "enabled": True},
              "book": JSExpr("new Workbook()"), "sheet": JSExpr("book.addWorksheet(label)"),
              "value": JSExpr("await Promise.resolve(8)"), "object": JSExpr("{value}")}
    body = "export const result = sheet;"
    source = entry_module(specifiers, body, consts=consts)
    assert "</script>" not in source
    assert source.index("const input") < source.index("const label") < source.index("const book")
    assert "const book = (\nnew Workbook()\n);" in source
    assert "const sheet = (\nbook.addWorksheet(label)\n);" in source
    assert "const value = (\nawait Promise.resolve(8)\n);" in source
    assert "const object = (\n{value}\n);" in source
    assert source.endswith(body + "\n")
    for module, bindings in (
        ("./x", {"load": 1}), ({"named": "./x"}, {"modules": 1}),
        ({"named": "./x"}, {"Object": 1}), ({"named": "./x"}, {"TypeError": 1}),
        (specifiers, {"Workbook": 1}), ("./x", {"input": 1}), ("./x", {"JSON": 1}),
        ("./x", {"await": 1}), ("./x", {"a-b": 1}), ("./x", {3: 1}),
        ("./x", [("a", 1)]), ("./x", {"x": float("nan")}), ("./x", {"x": float("inf")}),
        ("./x", {"x": object()}), ({"./x": ["JSON"]}, None),
    ):
        with pytest.raises((ValueError, TypeError)):
            entry_module(module, "", consts=bindings)
    for expression in ("", " ", 3, '"</SCRIPT>"', '"<!--"'):
        with pytest.raises(ValueError):
            JSExpr(expression)
    provider = ROOT / "makimonolib/browser_entry.py"
    script = ("import runpy,sys;m=runpy.run_path(sys.argv[1]);"
              "sys.stdout.write(m['entry_module']({'./provider.mjs':('Workbook',)},'',"
              "consts={'label':'日本語','book':m['JSExpr']('new Workbook()')}))")
    result = CLI.run_command(CLI.Command([sys.executable, "-S", "-c", script, str(provider)]),
                             env={**os.environ, "PATH": ""}, timeout=10, check=True)
    assert result.stdout == entry_module(specifiers, "", consts={"label": "日本語",
                                                                "book": JSExpr("new Workbook()")})


def test_symbolic_entry_contract():
    imports = {"./provider.mjs": ("Workbook", "newPlot")}
    body = await_(js.newPlot(js.root, [{"type": "bar", "y": js.row,
                                       "__proto__": {"value": 7}}],
                            {"title": {"text": "日本語</script>🧬"}}))
    consts = dict(book=new(js.Workbook), root=js.document.getElementById("chart"),
                  row=js.input.values, first=js.row[0], property=js.root["source"])
    source = entry_module(imports, [body, js.console.log(js.first)],
                          data={"values": [3, 5]}, consts=consts)
    assert source.startswith('import { Workbook, newPlot } from "./provider.mjs";\n')
    assert "</script>" not in source and '["__proto__"]' in source
    assert "const book" in source and "const root" in source and '["source"]' in source
    assert source.index("const root") < source.index("const row") < source.index("await")
    for invalid in (
        lambda: js["a;alert(1)"], lambda: js["await"], lambda: js[1],
        lambda: js.f(float("nan")), lambda: js.f({1: 2}), lambda: js.f(object()),
        lambda: js.f(a=1), lambda: bool(js.foo), lambda: list(js.foo),
        lambda: js.foo == js.foo, lambda: js.foo == js.bar,
        lambda: js.foo != 1, lambda: 1 == js.foo, lambda: js.foo < 1,
        lambda: new("Workbook"), lambda: await_("f()"),
        lambda: entry_module("./x", [js.f(), "raw"]),
        lambda: entry_module("./x", None),
        lambda: entry_module(imports, js.f(), consts={"newPlot": 1}),
    ):
        with pytest.raises((ValueError, TypeError)):
            invalid()
    # Generation is available without a JavaScript engine or site packages.
    provider = ROOT / "makimonolib/browser_entry.py"
    script = ('import runpy,sys;m=runpy.run_path(sys.argv[1]);j=m["js"];'
              'sys.stdout.write(m["entry_module"]("./x",m["await_"](j.work(j.input.values)),'
              'data={"values":[3,5]}))')
    result = CLI.run_command(CLI.Command([sys.executable, "-S", "-c", script, str(provider)]),
                             env={**os.environ, "PATH": ""}, timeout=10, check=True)
    assert result.stdout == entry_module("./x", await_(js.work(js.input.values)),
                                         data={"values": [3, 5]})


def test_symbolic_entry_execution(tmp_path):
    """An offline ESM contract, separate from actual library acceptance below."""
    node = shutil.which("node")
    if not node:
        pytest.skip("Node unavailable for optional ESM execution contract")
    (tmp_path / "provider.mjs").write_text("""
let made = 0;
export class Recorder {
    constructor(label) { made++; this.label = label; this.items = []; this.source = 'property'; }
    async append(value) {
        await new Promise(resolve => setTimeout(resolve, 0));
        this.items.push(value);
        return this;
    }
    finish() { return {made, label: this.label, items: this.items}; }
}
""", encoding="utf-8")
    payload = {"values": [js.first, None, True], "__proto__": {"value": 7},
               "text": "日本語</script>🧬"}
    source = entry_module({"./provider.mjs": ("Recorder",)}, (
        await_(js.recorder.append(js.first)),
        await_(js.recorder.append(payload)),
        js.console.log(js.JSON.stringify({
            "result": js.recorder.finish(), "property": js.recorder["source"],
            "proto_own": js.Object.hasOwn(js.recorder.items[1], "__proto__"),
            "proto_unchanged": js.Object["is"](
                js.Object.getPrototypeOf(js.recorder.items[1]), js.Object.prototype),
            "comment": JSExpr("7 // trailing line comment"),
        })),
    ), consts=dict(recorder=new(js.Recorder, "記録"), first=await_(js.Promise.resolve(3))))
    assert "</script>" not in source
    entry = tmp_path / "entry.mjs"
    entry.write_text(source, encoding="utf-8")
    result = CLI.run_command(CLI.Command([node, str(entry)]), cwd=tmp_path, timeout=10, check=True)
    assert json.loads(result.stdout) == {
        "result": {"made": 1, "label": "記録", "items": [3, {
            "values": [3, None, True], "__proto__": {"value": 7}, "text": "日本語</script>🧬",
        }]}, "property": "property", "proto_own": True, "proto_unchanged": True, "comment": 7,
    }


def test_bundle_measurement_reads_each_input_once(tmp_path, monkeypatch):
    node = shutil.which(os.environ.get("NODE", "node"))
    if not node:
        pytest.skip("Node unavailable for optional ESM execution contract")
    paths = [tmp_path / "empty.mjs", tmp_path / "日本語 binary.mjs"]
    samples = [b"", bytes(range(256)) * 64]
    for path, raw in zip(paths, samples, strict=True):
        path.write_bytes(raw)
    module = runpy.run_path(str(BUILDER / "build.py"))
    measure, original_node = module["_measure"], module["_node"]
    expected = json.loads(original_node("-p",
        "JSON.stringify(process.argv.slice(1).map(f=>require('zlib').gzipSync(require('fs').readFileSync(f)).length))", *paths))

    def observed(flag, expression, *args):
        # Count reads of each requested path inside the actual Node process.
        wrapped = ("(()=>{const fs=require('fs'),read=fs.readFileSync,counts=new Map();"
                   "fs.readFileSync=(f,...a)=>{counts.set(f,(counts.get(f)||0)+1);return read.call(fs,f,...a)};"
                   "const result=(" + expression + ");"
                   "if(process.argv.slice(1).some(f=>counts.get(f)!==1))throw Error('duplicate/missing read');"
                   "return result})()")
        return original_node(flag, wrapped, *args)

    original = Path.open
    def opened(path, *args, **kwargs):
        assert path not in paths, "Python reopened a measured bundle"
        return original(path, *args, **kwargs)

    monkeypatch.setitem(measure.__globals__, "_node", observed)
    monkeypatch.setattr(Path, "open", opened)
    version, rows = measure(*paths)
    assert version == original_node("-p", "process.versions.node").strip()
    assert rows == [{"bytes": len(raw), "gzip_bytes": size, "sha256": hashlib.sha256(raw).hexdigest()}
                    for raw, size in zip(samples, expected, strict=True)]


def test_real_browser_modules(tmp_path):
    """Exercise built ExcelJS in Node and Plotly/ExcelJS in a real browser."""
    tool = os.environ.get("MAKIMONO_JS_ADOPT")
    if not tool:
        pytest.skip("real npm asset lane not requested")
    tool = Path(tool).resolve()
    def run(*argv, cwd=ROOT):
        return CLI.run_command(CLI.Command([str(x) for x in argv]), cwd=cwd,
                               timeout=180, check=True, max_output_bytes=4_000_000).stdout
    run("npm", "ci", "--prefix", BUILDER, "--ignore-scripts")
    adopt = tmp_path / "adopt"
    module = runpy.run_path(str(BUILDER / "build.py"))
    for name in ("exceljs", "plotly", "mermaid"):
        module["prepare_adopted"](name, adopt, tool)
    # Build Tone with its recordings on the first pass; the second checks reproducibility without acquiring them again.
    output = ROOT / "test-results/browser-modules"
    repeat = tmp_path / "repeat"
    module["main"](["tone", str(output), "--adopt-tool", str(tool)])
    for out, names in ((output, ("shiki", "exceljs", "plotly", "mermaid")), (repeat, ("tone", "shiki", "exceljs", "plotly", "mermaid"))):
        for name in names:
            extra = ("--adopt-root", adopt, "--adopt-tool", tool) if name in ("exceljs", "plotly", "mermaid") else ()
            run(sys.executable, "-S", BUILDER / "build.py", name, out, *extra)
    for name in ("tone-studio.min.js", "tone-studio.LICENSE.txt", "tone-studio.build.json",
                 "shiki.mjs", "shiki.LICENSE.txt", "shiki.build.json",
                 "exceljs.mjs", "exceljs.LICENSE.txt", "exceljs.build.json",
                 "plotly.min.mjs", "plotly.LICENSE.txt", "plotly.build.json",
                 "mermaid.min.mjs", "mermaid.LICENSE.txt", "mermaid.build.json"):
        assert (output / name).read_bytes() == (repeat / name).read_bytes(), name
    for stem, filename, field in [
        ("tone-studio", "tone-studio.min.js", "subset"), ("shiki", "shiki.mjs", "bundle"),
        ("exceljs", "exceljs.mjs", "bundle"),
        ("plotly", "plotly.min.mjs", "bundle"), ("mermaid", "mermaid.min.mjs", "bundle"),
    ]:
        receipt = json.loads((output / (stem + ".build.json")).read_text())
        data = (output / filename).read_bytes()
        assert receipt[field]["bytes"] == len(data)
        assert receipt[field]["sha256"] == hashlib.sha256(data).hexdigest()
        print(stem, json.dumps(receipt[field]))
    # Import the actual emitted ESM, not a stand-in or installed Node ExcelJS.
    # Check Japanese text, numeric values, a formula, formatting and a merge.
    source = entry_module({"sheet": "./exceljs.mjs", "__proto__": "./exceljs.mjs",
                           "unused": "./not-requested.mjs"}, """
import assert from 'node:assert/strict';
const sheetModule = await load('sheet');
const {Workbook, default: ExcelJS} = sheetModule;
assert.equal(await load('__proto__'), sheetModule);
for (const name of ['constructor', 'missing', null, ['sheet']]) {
    await assert.rejects(load(name), TypeError);
}
assert.equal(Workbook, ExcelJS.Workbook);
const book = new Workbook();
const sheet = book.addWorksheet(input.sheet);
sheet.addRow(input.row);
sheet.getCell('B1').numFmt = '0.00';
sheet.mergeCells('D1:E1');
const buffer = await book.xlsx.writeBuffer();
const restored = new Workbook();
await restored.xlsx.load(buffer);
const result = restored.getWorksheet('売上');
assert.equal(result.getCell('A1').value, '日本語');
assert.equal(result.getCell('B1').value, 42);
assert.equal(result.getCell('B1').numFmt, '0.00');
assert.equal(result.getCell('C1').value.formula, 'B1*2');
assert.equal(result.getCell('C1').value.result, 84);
assert.equal(result.getCell('E1').isMerged, true);
""", data={"sheet": "売上", "row": ["日本語", 42, {"formula": "B1*2", "result": 84}]})
    entry = output / "exceljs-roundtrip.mjs"
    entry.write_text(source, encoding="utf-8")
    run("node", str(entry), cwd=output)
    entry.unlink()
    # 🎛 The registered voices: the emitted module carries the receipt's list, and each names a constructor it exports.
    # 🎼 A sampled voice is a Sampler of its adopted recordings: `tone OUT --adopt-tool` delivers every folder beside
    # the module, and each voice's urls are exactly the .mp3 files there (🎸 one whole octave, black keys too).
    voices = json.loads((output / "tone-studio.build.json").read_text())["voices"]
    stamped = module["STAMPED"]
    assert voices["sine"]["instrument"] == "Synth" and len(voices) == 4 + len(RECORDINGS) + len(stamped) >= 28
    octave = ["C4", "Cs4", "D4", "Ds4", "E4", "F4", "Fs4", "G4", "Gs4", "A4", "As4", "B4"]
    assert list(voices["guitar"]["options"]["urls"]) == [n.replace("s", "#") for n in octave]
    assert list(voices["piano"]["options"]["urls"].values()) == [n + ".mp3" for n in octave]
    served = dict(voices)
    for voice, (_, folder, notes) in module["SAMPLED"].items():
        options = voices[voice]["options"]
        assert (voices[voice]["instrument"], options["baseUrl"]) == ("Sampler", f"./{folder}/")
        receipt = json.loads((output / f"{folder}.build.json").read_text())
        samples = sorted(name for name in receipt["files"] if name.endswith(".mp3"))
        assert samples == sorted(options["urls"].values()) == sorted(note + ".mp3" for note in notes), voice
        for name in samples:
            data = (output / folder / name).read_bytes()
            assert data[:3] == b"ID3" or (data[0] == 0xFF and data[1] & 0xE0 == 0xE0), (voice, name)   # 🎵 MP3 bytes
            assert hashlib.sha256(data).hexdigest() == receipt["files"][name]["sha256"]
        assert "CC-BY 3.0" in (output / f"{folder}.LICENSE.txt").read_text()
        sources = (output / folder / "sample-source-info.txt").read_text()                 # where each was recorded
        assert "Iowa" in sources and "VSO2" in sources and "330410__donyaquick" in sources
        served[voice] = {**voices[voice], "options": {**options, "baseUrl": (output / folder).as_uri() + "/"}}
    # 🥁 💿 The drum kit and the effects: each is a Sampler of recordings its folder holds (FLAC / WAV bytes, as pinned),
    # and the folder's licence statement is delivered beside it. The kit's keys are the General MIDI drum keys.
    assert STAMPS == {"sonic-pi": "CC0-1.0", "esc-10": "CC-BY-3.0"} and sorted(STAMPS) == sorted({row[1] for row in stamped.values()})
    assert list(voices["drums"]["options"]["urls"])[:3] == ["C2", "D2", "F#2"] and voices["scratch"]["options"]["urls"] == {"C4": "vinyl_scratch.flac"}
    for voice, (_, folder, notes) in stamped.items():
        options = voices[voice]["options"]
        assert (voices[voice]["instrument"], options["baseUrl"], options["urls"]) == ("Sampler", f"./{folder}/", notes)
        receipt = json.loads((output / f"{folder}.build.json").read_text())
        for name in notes.values():
            data = (output / folder / name).read_bytes()
            assert data[:4] == (b"fLaC" if name.endswith(".flac") else b"RIFF"), (voice, name)
            assert hashlib.sha256(data).hexdigest() == receipt["files"][name]["sha256"]
        served[voice] = {**voices[voice], "options": {**options, "baseUrl": (output / folder).as_uri() + "/"}}
    assert "Creative Commons 0" in (output / "sonic-pi.LICENSE.txt").read_text() and "vinyl_scratch" in (output / "sonic-pi.LICENSE.txt").read_text()
    credit = (output / "esc-10.LICENSE.txt").read_text()
    assert "ESC-10 subset is licensed as a Creative Commons Attribution 3.0" in credit
    assert "[5-231762-A.ogg]: clip derived from FX_Dog Barking.wav" in credit and "[1-34119-A.ogg]: clip derived from cockeril.wav" in credit
    assert sorted(json.loads((output / "tone-studio.build.json").read_text())["voices"]) == sorted(voices)
    entry = output / "tone-voices.mjs"
    entry.write_text(entry_module({"tone": "./tone-studio.min.js"}, """
import assert from 'node:assert/strict';
const tone = await load('tone');
assert.deepEqual(tone.voices, input);
for (const {instrument} of Object.values(tone.voices)) assert.equal(typeof tone[instrument], 'function');
assert.equal(typeof tone.loaded, 'function');
""", data=served), encoding="utf-8")
    run("node", str(entry), cwd=output)
    entry.unlink()
    # The actual Plotly distribution requires a DOM. Do not pretend a Node
    # import or a fake window validates rendering. Existing optional Playwright
    # is enabled for this one CI lane; no browser runtime is imported by Python.
    check_plotly_browser(output)
    check_shiki(output)
    check_mermaid_browser(output)


def check_mermaid_browser(output):
    """Render the actual upstream provider in Chromium, not a mock DOM."""
    source = entry_module({"./mermaid.min.mjs": {"default": "Mermaid"}}, """
if (Object.hasOwn(globalThis, 'mermaid') || Object.hasOwn(globalThis, '__esbuild_esm_mermaid_nm'))
    throw Error('Mermaid leaked a global export');
const root = document.getElementById('chart');
const diagram = input.diagram;
const observations = [];
for (const theme of ['default', 'dark']) {
    Mermaid.initialize({startOnLoad: false, securityLevel: 'strict', htmlLabels: false,
                        suppressErrorRendering: true, theme, maxTextSize: 65536, maxEdges: 256});
    const result = await Mermaid.render('cache-' + theme, diagram);
    // This input is a trusted static fixture. Untrusted Markdown must use a
    // separate isolated rendering document and image output, not innerHTML.
    root.innerHTML = result.svg;
    const svg = root.querySelector('svg');
    if (!svg || svg.querySelector('script,foreignObject') ||
        !['検査方式', '保存済み', '未保存', '直接探索'].every(label => svg.textContent.includes(label)))
        throw Error('missing SVG or label');
    const bounds = svg.getBoundingClientRect();
    observations.push({theme, width: bounds.width, height: bounds.height});
}
let invalid = false;
try { await Mermaid.parse('flowchart TD\\nA[unfinished'); } catch { invalid = true; }
window.receipt = {observations, invalid, document_width: document.documentElement.scrollWidth,
                  globals: Object.hasOwn(globalThis, 'mermaid')};
""", data={"diagram": "flowchart TD\nA[検査方式] -->|保存済み| B[復元]\nA -.->|未保存| C[直接探索]"})
    evidence = observe_module(output, "mermaid.min.mjs", source,
                              '<main id="chart"></main>', "#chart{min-width:0;width:100%}#chart svg{max-width:100%;height:auto}")
    for observed in evidence:
        assert observed["invalid"] and not observed["globals"]
        assert observed["document_width"] <= observed["width"]
        assert [row["theme"] for row in observed["observations"]] == ["default", "dark"]
        assert all(0 < row["width"] <= observed["width"] and row["height"] > 0
                   for row in observed["observations"])
    receipt = json.loads((output / "mermaid.build.json").read_text())
    notices = receipt["sources"]["mermaid-notices"]
    assert notices["tarball_integrity"] == receipt["sources"]["mermaid"]["tarball_integrity"]
    assert "MIT" in (output / "mermaid.LICENSE.txt").read_text()
    (output / "mermaid.browser.json").write_text(json.dumps({
        "schema": "makimono-mermaid-browser/1",
        "bundle_sha256": receipt["bundle"]["sha256"], "cases": evidence,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def check_plotly_browser(output):
    bundle = (output / "plotly.min.mjs").read_bytes()
    traces = [
        {"type": "scatter", "x": ["一", "二"], "y": [2, 4]},
        {"type": "bar", "x": ["一", "二"], "y": [2, 4]},
        {"type": "heatmap", "x": ["一", "二"], "y": ["甲", "乙"], "z": [[1, None], [3, 4]], "showscale": False},
        {"type": "pie", "labels": ["一", "二"], "values": [2, 4], "textinfo": "label"},
        {"type": "waterfall", "x": ["一", "二"], "y": [2, 4], "measure": ["relative", "relative"]},
        {"type": "sankey", "node": {"label": ["一", "二"]}, "link": {"source": [0], "target": [1], "value": [2]}},
    ]
    # Python declares both delivered engines and their public exports.
    # No authored loader call or per-library runtime wrapper is necessary.
    body = [
        await_(js.newPlot(js.document.getElementById("chart"),
                         [{"type": "bar", "y": [3, 5, 8]}], js.layout, js.config)),
        await_(js.react(js.root, [{"type": "bar", "y": [8, 5, 3]}], js.layout, js.config)),
    ]
    source = entry_module({"./plotly.min.mjs": {"default": "Plotly", "newPlot": "newPlot",
                                               "react": "react", "purge": "purge", "renderFigure": "renderFigure"},
                           "./exceljs.mjs": ("Workbook",)}, body,
        data={"traces": traces, "sheet": "測定値", "row": [3, 5]}, consts={
            "book": new(js.Workbook),
            "sheet": js.book.addWorksheet(js.input.sheet),
            "row": js.sheet.addRow(js.input.row).values.slice(1),
            "root": js.document.getElementById("chart"),
            "observations": [],
            "layout": {"height": 280, "margin": {"l": 45, "r": 20, "t": 25, "b": 40}, "showlegend": False},
            "config": {"displayModeBar": False, "responsive": True},
            "label": "日本語</script>🧬",
            "metadata": {"__proto__": {"value": 7}},
            "initialized": await_(js.Promise.resolve(JSExpr("row[0] + row[1]"))),
        })
    source += """
if (root._fullData[0].type !== 'bar' || root.data[0].y.join(',') !== '8,5,3')
    throw Error('symbolic newPlot/react sequence did not render in order');
purge(root);
for (const trace of input.traces) {
    await newPlot(root, [trace], layout, config);
    if (!root.querySelector('.main-svg') || root._fullData[0].type !== trace.type)
        throw Error('missing rendered trace ' + trace.type);
    if (trace.type === 'heatmap' && root.data[0].z[0][1] !== null)
        throw Error('missing value changed');
    observations.push(root._fullData[0].type);
    purge(root);
}
await newPlot(root, [input.traces[0]], layout, config);
await renderFigure(root, {data: [{...input.traces[0], y: row}], layout, config},
                   {layout: {title: {text: '測定値'}, font: {color: 'rgb(180, 0, 0)'}},
                    config: {displayModeBar: false}});
if (root.data[0].y.join(',') !== '3,5') throw Error('renderFigure did not update');
if (root.layout.title.text !== '測定値') throw Error('caller layout options were lost');
if (root._fullLayout.font.color !== 'rgb(180, 0, 0)') throw Error('theme inheritance must be opt-in');
const themedFigure = {data: [{...input.traces[0], y: row}], config,
                     layout: {...layout, title: {text: '測定値'}, xaxis: {tickangle: 15}, yaxis: {range: [0, 8]}}};
const inherited = {color: getComputedStyle(root).color, family: getComputedStyle(root).fontFamily};
await renderFigure(root, themedFigure, {inheritTheme: true});
if (root._fullLayout.font.color !== inherited.color || root._fullLayout.font.family !== inherited.family ||
    getComputedStyle(root.querySelector('.xtick text')).fill !== inherited.color)
    throw Error('the rendered figure did not inherit the host font and color');
// A later render reads the current host style; caller font family/size and axis
// fields survive partial overrides, while inherited ink owns the final color.
root.style.color = inherited.color === 'rgb(227, 231, 235)' ? 'rgb(23, 27, 31)' : 'rgb(227, 231, 235)';
root.style.fontFamily = 'monospace';
themedFigure.layout.font = {family: 'serif', size: 14, color: 'red'};
const themeOptions = {inheritTheme: true, layout: {font: {size: 17}, xaxis: {zeroline: false}, yaxis: {tickangle: 20}}};
const originals = JSON.stringify([themedFigure.layout, themeOptions]);
await renderFigure(root, themedFigure, themeOptions);
const ink = getComputedStyle(root).color;
if (root._fullLayout.font.family !== 'serif' || root._fullLayout.font.size !== 17 ||
    root._fullLayout.font.color !== ink || getComputedStyle(root.querySelector('.xtick text')).fill !== ink)
    throw Error('inherited color or caller font precedence was lost');
if (root._fullLayout.xaxis.tickangle !== 15 || root._fullLayout.xaxis.zeroline !== false ||
    root._fullLayout.yaxis.tickangle !== 20 || root._fullLayout.yaxis.range.join(',') !== '0,8')
    throw Error('partial theme options lost figure axis fields');
if (root._fullLayout.paper_bgcolor !== 'rgba(0,0,0,0)' || root._fullLayout.plot_bgcolor !== 'rgba(0,0,0,0)' ||
    root._fullLayout.xaxis.gridcolor !== 'rgba(128,128,128,.3)' || root._fullLayout.yaxis.gridcolor !== 'rgba(128,128,128,.3)')
    throw Error('transparent surfaces or inherited grid style were lost');
if (JSON.stringify([themedFigure.layout, themeOptions]) !== originals)
    throw Error('theme application mutated the caller layout or options');
const prior = globalThis.__makimonoPriorPlotly;
const actual = Object.getOwnPropertyDescriptor(globalThis, 'Plotly');
if (prior === undefined ? actual !== undefined :
    !actual || actual.value !== prior || actual.enumerable || !actual.configurable || !actual.writable)
    throw Error('Plotly changed the preexisting global descriptor');
const bounds = root.getBoundingClientRect();
window.receipt = {version: Plotly.version, types: observations, updated: [...root.data[0].y],
                  sheet: sheet.name, import_mode: 'static', symbolic_body: true,
                  plotly_global_preexisting: prior !== undefined,
                  theme_inheritance: {initial_color: inherited.color, initial_family: inherited.family,
                                      updated_color: ink, caller_family: root._fullLayout.font.family,
                                      caller_size: root._fullLayout.font.size},
                  label, proto_ok: Object.hasOwn(metadata, '__proto__') &&
                      metadata.__proto__.value === 7 && Object.getPrototypeOf(metadata) === Object.prototype,
                  initializer_value: initialized,
                  chart_width: bounds.width, viewport: innerWidth,
                  document_width: document.documentElement.scrollWidth};
"""

    evidence = observe_module(output, ("plotly.min.mjs", "exceljs.mjs"), source,
        '<main id="chart" aria-label="Plotly chart"></main>', "#chart{width:100%;min-width:0}")
    for observed in evidence:
        assert observed["version"] == "4.1.2"
        assert observed["types"] == [trace["type"] for trace in traces]
        assert observed["updated"] == [3, 5]
        assert observed["sheet"] == "測定値" and observed["import_mode"] == "static"
        assert observed["symbolic_body"]
        assert observed["plotly_global_preexisting"] == (observed["width"] == 1280 and observed["theme"] == "github-like")
        assert observed["theme_inheritance"]["initial_color"] != observed["theme_inheritance"]["updated_color"]
        assert observed["theme_inheritance"]["initial_family"]
        assert observed["theme_inheritance"]["caller_family"] == "serif"
        assert observed["theme_inheritance"]["caller_size"] == 17
        assert observed["label"] == "日本語</script>🧬" and observed["proto_ok"]
        assert observed["initializer_value"] == 8
        assert 0 < observed["chart_width"] <= observed["width"]
        assert observed["document_width"] <= observed["width"]
    (output / "plotly.browser.json").write_text(json.dumps({
        "schema": "makimono-plotly-browser/1", "bundle_sha256": hashlib.sha256(bundle).hexdigest(),
        "exceljs_bundle_sha256": hashlib.sha256((output / "exceljs.mjs").read_bytes()).hexdigest(),
        "cases": evidence}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def check_shiki(output):
    """🎨 Build time (Python → Node) colors the code; the browser shows that HTML with no highlighter JS or CSS."""
    receipt = json.loads((output / "shiki.build.json").read_text())
    code = 'def 開く(巻物):\n    return "</script>" + 巻物  # 🧬'
    built = call_node(output / "shiki.mjs", "codeToHtml", [code, {"lang": "python"}])
    assert built.startswith('<pre class="shiki') and "</script>" not in built and "開く" in built and "🧬" in built
    assert "light-dark(#D73A49, #F97583)" in built                      # `def`/`return` in both themes, inline
    assert call_node(output / "shiki.mjs", "codeToHtml", [code, {"lang": "py"}]) == built      # alias of python
    plain = call_node(output / "shiki.mjs", "codeToHtml", ["<b>&"])     # no language: escaped text, no colors inside
    assert "&#x3C;b>&#x26;" in plain and "<b>" not in plain
    with pytest.raises(Exception):                                      # an unregistered grammar is refused, not guessed
        call_node(output / "shiki.mjs", "codeToHtml", ["x", {"lang": "cobol"}])
    source = entry_module({"./shiki.mjs": ("codeToHtml", "languages")}, """
root.innerHTML = input.built;
const keyword = [...root.querySelectorAll('span')].find(span => span.textContent === 'def');
const ink = scheme => { root.style.colorScheme = scheme; return getComputedStyle(keyword).color; };
window.receipt = {light: ink('light'), dark: ink('dark'), languages,
    same: codeToHtml(input.code, {lang: 'python'}) === input.built,
    block_width: root.querySelector('pre').getBoundingClientRect().width,
    viewport: innerWidth, document_width: document.documentElement.scrollWidth};
""", data={"code": code, "built": built}, consts={"root": js.document.getElementById("code")})
    cases = observe_module(output, "shiki.mjs", source, '<main id="code" aria-label="Code"></main>',
                           "#code pre{overflow:auto;max-width:100%}")
    for row in cases:
        assert (row["light"], row["dark"]) == ("rgb(215, 58, 73)", "rgb(249, 117, 131)")   # #D73A49 / #F97583
        assert row["same"]                                              # browser and Node: the same bytes, the same HTML
        assert set(receipt["languages"]) <= set(row.pop("languages"))
        assert 0 < row["block_width"] <= row["viewport"] and row["document_width"] <= row["viewport"]
    (output / "shiki.browser.json").write_text(json.dumps({
        "schema": "makimono-shiki-browser/1", "bundle_sha256": receipt["bundle"]["sha256"],
        "cases": cases}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def observe_module(output, module, source, markup, css="", *, software_gl=False, absent=None):
    """Observe the exact delivered module in the existing Chromium test lane.

    ``absent`` names a folder (below the page) the host does not serve: requests there are answered 404 and listed
    in each case as ``absent``, instead of failing as an unexpected request."""
    from playwright.sync_api import sync_playwright
    import pysaiyanweboo as ui

    origin = "http://module-fixture.test"
    names = (module,) if isinstance(module, str) else module
    bundles = {origin + "/nested/" + name: (output / name).read_bytes() for name in names}
    args = ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"] if software_gl else []
    cases = []
    with sync_playwright() as pw, ui.launch_chromium(pw, extra=args) as browser:
        for width in (320, 1280):
            for theme in ("modern", "github-like"):
                page = browser.new_page(viewport={"width": width, "height": 720})
                errors, external, missing = [], [], []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.add_init_script("""
                    addEventListener("error", e => { window.__makimonoModuleError = e.message || String(e.target?.src || "resource error"); }, true);
                    addEventListener("unhandledrejection", e => { window.__makimonoModuleError = String(e.reason); });
                """)
                if "plotly.min.mjs" in names and width == 1280 and theme == "github-like":
                    page.add_init_script("""
                        globalThis.__makimonoPriorPlotly = {marker: 17};
                        Object.defineProperty(globalThis, "Plotly", {
                            value: globalThis.__makimonoPriorPlotly,
                            writable: true, configurable: true, enumerable: false
                        });
                    """)
                document = ui.render_document(theme=theme, css=ui.core_css(theme) + "\n" + css,
                    trusted_html=markup + ui.module_script(source))
                def route(request):
                    url = request.request.url
                    if url == origin + "/nested/index.html":
                        request.fulfill(body=document, content_type="text/html; charset=utf-8")
                    elif url in bundles:
                        request.fulfill(body=bundles[url], content_type="application/wasm" if url.endswith(".wasm")
                                        else "text/javascript")
                    elif url == origin + "/favicon.ico":
                        request.fulfill(status=204, body=b"")
                    elif absent and url.startswith(origin + "/nested/" + absent):
                        missing.append(url.removeprefix(origin + "/nested/"))
                        request.fulfill(status=404, body=b"")
                    else:
                        external.append(url)
                        request.abort()
                page.route("**/*", route)
                page.goto(origin + "/nested/index.html")
                page.wait_for_function("window.receipt !== undefined || window.__makimonoModuleError !== undefined", timeout=30_000)
                module_error = page.evaluate("window.__makimonoModuleError ?? null")
                assert module_error is None and not errors and not external, (module_error, errors, external)
                observed = page.evaluate("window.receipt")
                cases.append({"theme": theme, "width": width, **observed, **({"absent": missing} if absent else {})})
                page.close()
    return cases


@pytest.mark.parametrize("name,package,version,member,license_id", [
    ("fflate", "fflate", "0.8.3", "esm/browser.js", "MIT"),
    ("3dmol", "3dmol", "2.5.5", "build/3Dmol.es6-min.js", "BSD-3-Clause"),
    ("temml", "temml", "0.14.0", "dist/temml.mjs", "MIT"),
    ("flechette", "@uwdata/flechette", "2.8.1", "dist/flechette.mjs", "BSD-3-Clause"),
    ("numpy-ts", "numpy-ts", "1.8.0", "dist/numpy-ts.browser.js", "MIT"),
    ("transformers", "@huggingface/transformers", "4.3.2", "dist/transformers.min.js", "Apache-2.0"),
])
def test_native_browser_modules(name, package, version, member, license_id, monkeypatch):
    """Adopt official ESM byte-for-byte without any JS build."""
    tool = os.environ.get("MAKIMONO_JS_ADOPT")
    if not tool:
        pytest.skip("real npm asset lane not requested")
    output = ROOT / "test-results/browser-modules/native" / name
    builder = runpy.run_path(str(BUILDER / "build.py"))
    with monkeypatch.context() as no_node:
        no_node.setenv("PATH", "")
        builder["prepare_adopted"](name, output, tool)
        built = builder["build_adopted"](name, output / "site", output, tool)
    lock = json.loads((output / "js.lock.json").read_text(encoding="utf-8"))
    rows = {row["name"]: row for row in lock["files"]}
    assert set(rows) == {name, name + "-license"} and len(lock["files"]) == 2
    row = rows[name]
    adopted = "assets/" + name + ".mjs"
    assert (row["package"], row["version"], row["path"], row["destination"]) == (package, version, member, adopted)
    assert row["license"] == rows[name + "-license"]["license"] == license_id
    assert row["tarball_integrity"] == rows[name + "-license"]["tarball_integrity"]
    data = (output / adopted).read_bytes()
    assert len(data) == row["bytes"]
    assert hashlib.sha256(data).hexdigest() == row["sha256"]
    module = "site/" + name + ".mjs"
    assert built["native"] and built["module"]["sha256"] == row["sha256"]
    assert (output / module).read_bytes() == data and (output / "site" / (name + ".LICENSE.txt")).is_file()
    assert row["tarball_integrity"] == builder["ADOPTED"][name]["origin"]["tarball_integrity"]
    if name == "fflate":
        assert row["tarball_integrity"] == "sha512-tbZNuJrLwGUp3zshBtdy4W+ORxZuIh8a5ilyIEQDC5rY1f3U20JMry0Ll3WBzU58EZKsEuJFXhb5gwv8CsPvgA=="
    cases = globals()["check_" + name.replace("-", "_") + "_browser"](output, module)
    (output / "browser.json").write_text(json.dumps({
        "schema": "makimono-native-browser/1", "module": name,
        "sha256": row["sha256"], "cases": cases,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def check_fflate_browser(output, module):
    files = {"日本語/🧬.txt": "核酸\n".encode(), "bytes.bin": bytes(range(256)), "empty": b""}
    with io.BytesIO() as stream:
        with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, data in files.items():
                archive.writestr(name, data)
        original = base64.b64encode(stream.getvalue()).decode("ascii")
    source = entry_module(
        {"./" + module: ("zipSync", "unzipSync")},
        js.Object.assign(js.window, {"receipt": {"read": js.read, "archive": js.to64(js.archive)}}),
        data={"archive": original, "files": {name: base64.b64encode(data).decode("ascii")
                                             for name, data in files.items()}},
        consts={
            "from64": JSExpr("text => Uint8Array.from(atob(text), c => c.charCodeAt(0))"),
            "to64": JSExpr("data => btoa(String.fromCharCode(...data))"),
            "restored": js.unzipSync(js.from64(js.input.archive)),
            "read": js.Object.fromEntries(js.Object.entries(js.restored).map(
                JSExpr("([key, value]) => [key, to64(value)]"))),
            "archive": js.zipSync(js.Object.fromEntries(js.Object.entries(js.input.files).map(
                JSExpr("([key, value]) => [key, from64(value)]")))),
        },
    )
    cases = observe_module(output, module, source, "<main>ZIP</main>")
    for row in cases:
        assert {name: base64.b64decode(data) for name, data in row.pop("read").items()} == files
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(row.pop("archive")))) as archive:
            assert set(archive.namelist()) == set(files)
            assert archive.testzip() is None
            assert {name: archive.read(name) for name in files} == files
        row.update(files=len(files), exact_roundtrip=True)
    return cases


def check_3dmol_browser(output, module):
    # Explicit synthetic PDB; this is a delivery/render contract, not a force field.
    pdb = (
        "HETATM    1  C1  LIG A   1       0.125   1.250   2.500  1.00  0.00           C  \n"
        "HETATM    2  O1  LIG A   1       1.375   1.250   2.500  1.00  0.00           O  \n"
        "CONECT    1    2\nCONECT    2    1\nEND\n"
    )
    source = entry_module({"./" + module: ("createViewer",)}, """
viewer.setStyle({}, {stick: {}, sphere: {scale: 0.3}});
viewer.zoomTo();
viewer.render();
const atoms = () => model.selectedAtoms({}).map(a => [a.serial, a.elem, a.x, a.y, a.z]);
const before = atoms();
const view = Array.from(viewer.getView());
viewer.rotate(45, 'y');
viewer.render();
const canvas = root.querySelector('canvas');
if (!canvas) throw Error('no molecular canvas');
const rect = canvas.getBoundingClientRect();
window.receipt = {before, after: atoms(), rotated: JSON.stringify(view) !== JSON.stringify(Array.from(viewer.getView())),
    canvas_width: rect.width, canvas_height: rect.height, viewport: innerWidth,
    document_width: document.documentElement.scrollWidth, png: viewer.pngURI()};
""", data={"pdb": pdb}, consts={
        "root": js.document.getElementById("molecule"),
        "viewer": js.createViewer(js.root, {"backgroundColor": "white"}),
        "model": js.viewer.addModel(js.input.pdb, "pdb", {"keepH": True}),
    })
    cases = observe_module(output, module, source, '<main id="molecule" aria-label="Molecule"></main>',
        "#molecule{position:relative;width:100%;height:280px;min-width:0}", software_gl=True)
    expected = [[1, "C", .125, 1.25, 2.5], [2, "O", 1.375, 1.25, 2.5]]
    for row in cases:
        assert row["before"] == row["after"] == expected
        assert row["rotated"]
        assert 0 < row["canvas_width"] <= row["viewport"] and row["canvas_height"] > 0
        assert row["document_width"] <= row["viewport"]
        image = row.pop("png")
        assert image.startswith("data:image/png;base64,")
        png = base64.b64decode(image.split(",", 1)[1])
        assert png.startswith(b"\x89PNG\r\n\x1a\n")
        (output / f"3dmol-{row['width']}-{row['theme']}.png").write_bytes(png)
        row["fixture"] = "synthetic two-atom PDB"
        row["render_mode"] = "software WebGL requested"
    return cases


def node_bridge(output, module, exports, body):
    """🏗 The build-time side of a delivered module: Python writes a small entry beside it and calls its exports in Node."""
    bridge = output / (module.removesuffix(".mjs") + "-bridge.mjs")
    bridge.write_text(entry_module({"./" + Path(module).name: exports}, body), encoding="utf-8")
    return bridge


def check_temml_browser(output, module):
    # 🧮 Build time writes the MathML (Python → Node); the browser lays it out by itself, with no math JS on the page.
    tex = r"x = \frac{-b \pm \sqrt{b^2 - 4ac}}{2a} \text{ （解）}"
    bridge = node_bridge(output, module, {"default": "temml"},
                         "export const mathml = (tex, options) => temml.renderToString(tex, options);")
    built = call_node(bridge, "mathml", [tex, {"displayMode": True}])
    assert built.startswith("<math") and built.endswith("</math>")
    assert all(part in built for part in ("<mfrac>", "<msqrt>", "<msup>", "（解）", 'display="block"'))
    assert call_node(bridge, "mathml", [tex, {"displayMode": True}]) == built
    with pytest.raises(Exception):                                      # a broken formula stops the build when asked to
        call_node(bridge, "mathml", [r"\frac{a", {"throwOnError": True}])
    source = entry_module({"./" + module: {"default": "temml"}}, """
root.innerHTML = input.built;
const rect = selector => root.querySelector(selector).getBoundingClientRect();
const [above, below] = [...root.querySelector('mfrac').children].map(node => node.getBoundingClientRect());
window.receipt = {same: temml.renderToString(input.tex, {displayMode: true}) === input.built, version: temml.version,
    math_width: rect('math').width, math_height: rect('math').height,
    stacked: above.height > 0 && below.height > 0 && above.bottom <= below.top + 1,
    viewport: innerWidth, document_width: document.documentElement.scrollWidth};
""", data={"tex": tex, "built": built}, consts={"root": js.document.getElementById("formula")})
    cases = observe_module(output, module, source, '<main id="formula" aria-label="Formula"></main>')
    for row in cases:
        assert row["same"] and row["version"] == "0.14.0"               # browser and Node: the same MathML text
        assert row["stacked"]                                           # numerator above denominator: a drawn fraction
        assert 0 < row["math_width"] <= row["viewport"] and row["math_height"] > 0
        assert row["document_width"] <= row["viewport"]
    return cases


def check_flechette_browser(output, module):
    # 🏹 A table leaves Node as Arrow IPC bytes, passes through Python untouched, and is read back in the browser.
    table = {"名前": ["巻物", "🧬", None], "値": [3.5, None, -0.25], "数": [1, 2, 3]}
    bridge = node_bridge(output, module, ("tableFromArrays", "tableToIPC", "tableFromIPC"), """
const to64 = bytes => btoa(Array.from(bytes, byte => String.fromCharCode(byte)).join(''));
export const write = (columns, format) => to64(tableToIPC(tableFromArrays(columns), {format}));
export const read = text => tableFromIPC(Uint8Array.from(atob(text), c => c.charCodeAt(0))).toArray();
""")
    stream, file = (call_node(bridge, "write", [table, kind]) for kind in ("stream", "file"))
    raw = base64.b64decode(file)
    assert base64.b64decode(stream)[:4] == b"\xff\xff\xff\xff"          # IPC stream: the continuation marker
    assert raw[:8] == b"ARROW1\0\0" and raw[-6:] == b"ARROW1"            # IPC file: Arrow's magic at both ends
    rows = [dict(zip(table, values)) for values in zip(*table.values())]
    assert call_node(bridge, "read", [stream]) == call_node(bridge, "read", [file]) == rows
    with pytest.raises(Exception):                                      # bytes that are not Arrow are refused
        call_node(bridge, "read", [base64.b64encode(b"not arrow").decode()])
    source = entry_module({"./" + module: ("tableFromIPC", "tableToIPC")}, """
const from64 = text => Uint8Array.from(atob(text), c => c.charCodeAt(0));
const tables = [input.stream, input.file].map(text => tableFromIPC(from64(text)));
const again = tableToIPC(tables[0], {format: 'stream'});
window.receipt = {rows: tables.map(table => table.toArray()), names: tables[0].names, count: tables[0].numRows,
    rewritten: btoa(Array.from(again, byte => String.fromCharCode(byte)).join(''))};
""", data={"stream": stream, "file": file})
    cases = observe_module(output, module, source, "<main>Arrow IPC</main>")
    for row in cases:
        assert row.pop("rows") == [rows, rows] and row["names"] == list(table) and row["count"] == 3
        assert call_node(bridge, "read", [row.pop("rewritten")]) == rows   # and back: browser → Python → Node
        row.update(columns=len(table), exact_roundtrip=True)
    return cases


def check_numpy_ts_browser(output, module):
    # 🔢 The same module computes in Node and in the browser; plain Python arithmetic is the independent witness.
    dice = random.Random()
    value = lambda: dice.choice((-1, 1)) * dice.randint(1, 9) * 10.0 ** -dice.randint(0, 3)   # A×10^-N, drawn per run
    a, b = ([[value() for _ in range(3)] for _ in range(2)] for _ in range(2))
    names = ("array", "matmul", "mean", "sum", "linspace", "zeros", "log")
    calc = """({a, b}) => {
    const A = array(a), B = array(b);
    return {matmul: matmul(A, B.T).tolist(), mean: mean(A), columns: sum(A, 0).tolist(), shape: A.shape,
            reshaped: A.reshape(3, 2).tolist(), ramp: linspace(0, 1, 5).tolist(), zeros: zeros([2, 2]).tolist(),
            log: log(array([1, Math.E * Math.E])).tolist(), dtype: A.dtype};
}"""
    bridge = node_bridge(output, module, names, "export const calc = " + calc + ";")
    flat = [x for row in a for x in row]
    expected = {"matmul": [[sum(x * y for x, y in zip(row, other)) for other in b] for row in a],
                "mean": sum(flat) / 6, "columns": [sum(column) for column in zip(*a)], "shape": [2, 3],
                "reshaped": [flat[0:2], flat[2:4], flat[4:6]], "ramp": [0, .25, .5, .75, 1],
                "zeros": [[0, 0], [0, 0]], "log": [0, 2], "dtype": "float64"}
    def close(got, want):
        if isinstance(want, list):
            return len(got) == len(want) and all(map(close, got, want))
        return got == want if isinstance(want, str) else math.isclose(got, want, rel_tol=1e-12, abs_tol=1e-12)
    built = call_node(bridge, "calc", [{"a": a, "b": b}])
    assert set(built) == set(expected) and all(close(built[key], expected[key]) for key in expected), (a, b, built)
    with pytest.raises(Exception):                                      # shapes that cannot be multiplied are refused
        call_node(bridge, "calc", [{"a": a, "b": [[1.0, 2.0]]}])
    source = entry_module({"./" + module: names}, "window.receipt = (" + calc + ")(input);", data={"a": a, "b": b})
    cases = observe_module(output, module, source, "<main>numpy-ts</main>")
    for row in cases:
        assert all(close(row[key], expected[key]) for key in expected), (a, b, row)
        assert all(row.pop(key) == built[key] for key in expected)      # browser and Node agree to the last bit
        row.update(a=a, b=b, same_as_node=True)
    return cases


def check_transformers_browser(output, module):
    # 🤗 What runs from the delivered module alone: a tokenizer built from a fixture (Python's lookup is the witness).
    # The ONNX Runtime engine is a separate folder (onnxruntime-web, run in test_browser_engines): the page says
    # where it is, and the module asks there and nowhere else. No model runs here.
    vocab = {"[UNK]": 0, "[CLS]": 1, "[SEP]": 2, "巻": 3, "物": 4, "を": 5, "開": 6, "く": 7}
    text = "巻物を開く🧬"
    expected = [vocab["[CLS]"], *(vocab.get(char, vocab["[UNK]"]) for char in text), vocab["[SEP]"]]
    tokenizer = {"version": "1.0", "truncation": None, "padding": None, "added_tokens": [], "normalizer": None,
                 "pre_tokenizer": {"type": "Split", "pattern": {"Regex": ""}, "behavior": "Isolated", "invert": False},
                 "post_processor": {"type": "TemplateProcessing", "pair": [], "single": [
                     {"SpecialToken": {"id": "[CLS]", "type_id": 0}}, {"Sequence": {"id": "A", "type_id": 0}},
                     {"SpecialToken": {"id": "[SEP]", "type_id": 0}}], "special_tokens": {
                     name: {"id": name, "ids": [vocab[name]], "tokens": [name]} for name in ("[CLS]", "[SEP]")}},
                 "decoder": None, "model": {"type": "WordLevel", "vocab": vocab, "unk_token": "[UNK]"}}
    source = entry_module({"./" + module: ("PreTrainedTokenizer", "Tensor", "matmul", "env")}, """
env.allowRemoteModels = false;
env.backends.onnx.wasm.wasmPaths = new URL('./engine/', location.href).href;    // the page names the engine's folder
const tokenizer = new PreTrainedTokenizer(input.tokenizer, {unk_token: '[UNK]', cls_token: '[CLS]', sep_token: '[SEP]'});
const ids = tokenizer.encode(input.text);
const square = new Tensor('float32', [1, 2, 3, 4], [2, 2]);
let engine = 'ran';
try { await matmul(square, square); } catch (error) { engine = 'absent'; }
window.receipt = {ids, decoded: tokenizer.decode(ids), version: env.version,
    dims: square.dims, engine};
""", data={"tokenizer": tokenizer, "text": text})
    cases = observe_module(output, module, source, "<main>Transformers.js</main>", absent="engine/")
    for row in cases:
        assert row["ids"] == expected and row["decoded"].replace(" ", "") == "[CLS]巻物を開く[UNK][SEP]"
        assert row["version"] == "4.3.2" and row["dims"] == [2, 2]
        assert row["engine"] == "absent" and row["absent"]              # asked only below the folder the page named
        assert all(name.startswith("engine/ort-wasm-simd-threaded.") for name in row["absent"]), row["absent"]
        row.update(fixture="synthetic 8-token WordLevel vocabulary", model_ran=False)
    return cases


def test_browser_engines(tmp_path):
    """🦆🤗 The two .wasm engines run for real in Chromium, from exactly the delivered files."""
    tool = os.environ.get("MAKIMONO_JS_ADOPT")
    if not tool:
        pytest.skip("real npm asset lane not requested")
    CLI.run_command(CLI.Command(["npm", "ci", "--prefix", str(BUILDER), "--ignore-scripts"]), cwd=ROOT,
                    timeout=180, check=True, max_output_bytes=4_000_000)
    builder = runpy.run_path(str(BUILDER / "build.py"))
    output, adopt = tmp_path / "site", tmp_path / "adopt"     # 64 MB of .wasm: only the receipt is kept as evidence
    from time import perf_counter

    names = ("duckdb", "duckdb-eh", "flechette", "transformers", "onnxruntime-web")
    built, adoption_seconds = {}, {}
    for name in names:
        started = perf_counter()
        builder["prepare_adopted"](name, adopt, tool)
        adoption_seconds[name] = perf_counter() - started
        built[name] = builder["build_adopted"](name, output, adopt, tool)
    # The temporary adoption root shares CCCC across recipes, not just across files.
    # Bind each actual cache file to the exact upstream integrity from the verified lock.
    rows = json.loads((adopt / "js.lock.json").read_text(encoding="utf-8"))["files"]
    identities = {r["tarball_integrity"] for r in rows if r.get("source") == "npm"}
    assert len(identities) == 4  # DuckDB module and engine share one tarball.
    keys = {hashlib.sha256(identity.encode("utf-8")).hexdigest() + ".ccz" for identity in identities}
    cache_files = {path.name: path.stat().st_size for path in (adopt / ".js-adopt-cache").glob("*.ccz")}
    assert set(cache_files) == keys
    duckdb_rows = [r for r in rows if r.get("package") == "@duckdb/duckdb-wasm"]
    assert len(duckdb_rows) == 3 and len({r["tarball_integrity"] for r in duckdb_rows}) == 1
    duckdb_key = hashlib.sha256(duckdb_rows[0]["tarball_integrity"].encode("utf-8")).hexdigest() + ".ccz"
    # Same recipe again: no new cache file, unchanged adopted bytes and receipt.
    started = perf_counter()
    builder["prepare_adopted"]("duckdb", adopt, tool)
    warm_seconds = perf_counter() - started
    assert {path.name: path.stat().st_size for path in (adopt / ".js-adopt-cache").glob("*.ccz")} == cache_files
    after = json.loads((adopt / "js.lock.json").read_text(encoding="utf-8"))["files"]
    assert sorted(after, key=lambda r: r["name"]) == sorted(rows, key=lambda r: r["name"])
    builder["build_adopted"]("duckdb", tmp_path / "repeat", adopt, tool)     # the stubbed bundle is reproducible
    assert (output / "duckdb.mjs").read_bytes() == (tmp_path / "repeat/duckdb.mjs").read_bytes()
    for name in ("duckdb", "duckdb-eh", "onnxruntime-web"):                  # the license adopted from the release commit
        assert "Permission is hereby granted" in (output / (name + ".LICENSE.txt")).read_text(encoding="utf-8")
    cases = {"duckdb": check_duckdb_engine(output, built), "onnxruntime-web": check_onnx_engine(output, built),
             "all-MiniLM-L6-v2": check_pretrained_model(output, built)}
    evidence = ROOT / "test-results/browser-modules/engines"
    evidence.mkdir(parents=True, exist_ok=True)
    (evidence / "browser.json").write_text(json.dumps({
        "schema": "makimono-engines-browser/1", "cases": cases,
        "files": {name: built[name]["files"] for name in ("duckdb-eh", "onnxruntime-web")},
        "duckdb_sha256": built["duckdb"]["bundle"]["sha256"],
        "npm_cache": {"entries": len(cache_files), "stored_bytes": sum(cache_files.values()),
                      "duckdb_stored_bytes": cache_files[duckdb_key], "duckdb_members": len(duckdb_rows),
                      "adoption_seconds": adoption_seconds, "duckdb_repeat_seconds": warm_seconds},
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def check_duckdb_engine(output, built):
    # 🦆 One SQL statement in DuckDB's Worker → Arrow IPC bytes → Flechette. SQLite (stdlib) runs the same statement.
    import sqlite3
    dice = random.Random()
    values = [dice.choice((-1, 1)) * dice.randint(1, 9) * 10.0 ** -dice.randint(0, 3) for _ in range(3)]   # A×10^-N
    sql = ("WITH 測定(名前, 値) AS (VALUES ('巻物', %r), ('巻物', %r), ('🧬', NULL), ('🧬', %r)) "
           "SELECT 名前, sum(値) AS 合計, count(値) AS 件数 FROM 測定 GROUP BY 名前 ORDER BY 件数 DESC" % tuple(values))
    expected = [dict(zip(("名前", "合計", "件数"), row)) for row in sqlite3.connect(":memory:").execute(sql)]
    assert [row["件数"] for row in expected] == [2, 1]
    # SakAnalytics owns this statement. Bind the browser receipt to its locked bytes and commit.
    sql_path = "tests/fixtures/team_season.sql"
    lock = json.loads((ROOT / "vendor.lock.json").read_text(encoding="utf-8"))
    season_pin, = (entry for entry in lock["files"] if entry["destination"] == sql_path)
    assert (season_pin["repository"], season_pin["source"]) == (
        "myon-bioinformatics/SakAnalytics", "sakalib/team_season.sql")
    season_bytes = (ROOT / sql_path).read_bytes()
    assert hashlib.sha256(season_bytes).hexdigest() == season_pin["sha256"]
    season_sql = season_bytes.decode("utf-8")
    create = ("CREATE TABLE team_games (season INTEGER, team VARCHAR, team_name VARCHAR, "
              "league VARCHAR, rf INTEGER, ra INTEGER, is_home BOOLEAN)")
    # Small independent fixture, including all-tie and incomplete-score groups.
    pairs = [(3, 2), (2, 1), (4, 2), (6, 1), (1, 2), (0, 8), (2, 2)]
    games = [(2024, "d", "中日", "C", rf, ra, True) for rf, ra in pairs]
    games += [(2024, "g", "巨人", "C", ra, rf, False) for rf, ra in pairs]
    games += [(2024, "t", "阪神", "C", 1, 0, True), (2024, "t", "阪神", "C", 0, 1, False),
              (2024, "u", "広島", "C", 0, 1, False), (2024, "u", "広島", "C", 1, 0, True),
              (2024, "h", "ソフトバンク", "P", 0, 0, True),
              (2024, "h", "ソフトバンク", "P", None, 1, False),
              (2024, "f", "日本ハム", "P", 1, 0, True),
              (2025, "d", "中日", "C", 0, 2, False)]
    # Fixed test literals only: not a production SQL encoder or a query builder.
    values = ", ".join("(" + ", ".join(
        "NULL" if v is None else repr(v) if isinstance(v, str) else str(v) for v in row
    ) + ")" for row in games)
    insert = "INSERT INTO team_games VALUES " + values
    from contextlib import closing
    with closing(sqlite3.connect(":memory:")) as db:
        db.row_factory = sqlite3.Row
        db.execute(create)
        db.execute(insert)
        season_expected = [dict(row) for row in db.execute(season_sql)]
    d = next(row for row in season_expected if row["season"] == 2024 and row["team"] == "d")
    assert (d["W"], d["L"], d["T"], d["RF"], d["RA"]) == (4, 2, 1, 18, 18)
    assert d["wpct"] == 2 / 3
    # Known score-band values: equal weight per opposing team, not per game.
    columns = ("rf_def_floor", "rf_def_mid", "rf_def_ceiling", "rf_def_k67", "rf_def_total",
               "rf_def_floor_minus_ceiling", "rf_def_floor_minus_k67")
    assert tuple(d[c] for c in columns) == pytest.approx((2/3, 5/7, 0, 1/21, 29/21, 2/3, 13/21))
    for row in season_expected:
        if row["league"] == "P" or row["season"] == 2025:
            assert all(row[c] is None for c in columns)
    source = entry_module({"./duckdb.mjs": ("open", "queryIPC"), "./flechette.mjs": ("tableFromIPC",)}, """
const started = performance.now();
const database = await open();                       // the engine folder beside the module
const engine_open_ms = performance.now() - started;
const connection = await database.connect();
const setupStarted = performance.now();
await queryIPC(connection, input.create);
await queryIPC(connection, input.insert);
const setup_ms = performance.now() - setupStarted;
const measured = async () => {
    const before = performance.now();
    const result = tableFromIPC(await queryIPC(connection, input.season_sql)).toArray();
    // These bounded fixtures have small integers; convert BigInt for JSON receipts only.
    const rows = JSON.parse(JSON.stringify(result, (_, v) => typeof v === "bigint" ? Number(v) : v));
    return {rows, ms: performance.now() - before};
};
const first = await measured();
const repeat = await measured();
const rows = tableFromIPC(await queryIPC(connection, input.sql)).toArray();
const version = tableFromIPC(await queryIPC(connection, 'SELECT version() AS v')).toArray()[0].v;
const refuse = async work => { try { await work(); return null; } catch (error) { return String(error.message ?? error); } };
window.receipt = {rows, version, season: {first, repeat, engine_open_ms, setup_ms},
    bad_sql: await refuse(() => queryIPC(connection, 'SELEC 1')),
    arrow_js: await refuse(() => connection.query('SELECT 1')),
    no_engine: await refuse(() => open(new URL('./nowhere/', location.href)))};
await connection.close();
await database.terminate();
""", data={"sql": sql, "season_sql": season_sql, "create": create, "insert": insert})
    cases = observe_module(output, ("duckdb.mjs", "flechette.mjs", "duckdb-eh/duckdb-browser-eh.worker.js",
                                    "duckdb-eh/duckdb-eh.wasm"), source, "<main>DuckDB</main>", absent="nowhere/")
    for row in cases:
        got = row.pop("rows")
        assert [(r["名前"], r["件数"]) for r in got] == [(r["名前"], r["件数"]) for r in expected]
        assert all(math.isclose(a["合計"], b["合計"], rel_tol=1e-12, abs_tol=1e-12) for a, b in zip(got, expected))
        assert row["version"].startswith("v") and "syntax error" in row["bad_sql"]
        assert "Arrow JS is not part of duckdb.mjs" in row["arrow_js"]     # the left-out import says so
        assert row["no_engine"] and row["absent"] and all(name.startswith("nowhere/duckdb-") for name in row["absent"])
        season = row["season"]
        for phase in ("first", "repeat"):
            result = season[phase].pop("rows")
            assert len(result) == len(season_expected)
            for got, want in zip(result, season_expected, strict=True):
                assert set(got) == set(want)
                for key, value in want.items():
                    if isinstance(value, float):
                        assert got[key] == pytest.approx(value), key
                    else:
                        assert got[key] == value, key
            assert season[phase]["ms"] >= 0
        season.update(rows=len(season_expected), same_as_sqlite=True,
                      sql_sha256=season_pin["sha256"], source_commit=season_pin["commit"],
                      transport="local routed assets; not network download timing")
        row.update(sql=sql, same_as_sqlite=True)
    return cases


def check_onnx_engine(output, built):
    # 🤗 A real ONNX graph (MatMul) runs in ONNX Runtime's .wasm from the folder the page names; plain Python is
    # the witness. Still no pretrained model: models are the host's to acquire.
    a, b = [[1.0, 2.0], [3.0, 4.0]], [[0.5, -1.0], [2.0, 0.25]]
    expected = [sum(x * y for x, y in zip(row, column)) for row in a for column in zip(*b)]
    source = entry_module({"./transformers.mjs": ("Tensor", "matmul", "env")}, """
env.allowRemoteModels = false;
env.backends.onnx.wasm.wasmPaths = new URL('./onnxruntime-web/', location.href).href;
const tensor = rows => new Tensor('float32', rows.flat(), [rows.length, rows[0].length]);
const product = await matmul(tensor(input.a), tensor(input.b));
window.receipt = {dims: product.dims, data: Array.from(product.data), version: env.version};
""", data={"a": a, "b": b})
    engine = sorted(built["onnxruntime-web"]["files"])
    cases = observe_module(output, ("transformers.mjs", *("onnxruntime-web/" + name for name in engine)), source,
                           "<main>ONNX Runtime</main>")
    for row in cases:
        assert row["dims"] == [2, 2] and row["version"] == "4.3.2"
        assert all(math.isclose(got, want, rel_tol=1e-6) for got, want in zip(row["data"], expected, strict=True))
        row.update(graph="MatMul 2×2 (float32)", pretrained_model=False)
    return cases


# 🤗 The lane's one pretrained model: sentence embeddings (BERT, 6 layers, 384 dimensions; Apache-2.0), the 8-bit ONNX
# export Transformers.js publishes. Pinned by Hub commit, byte count and SHA-256; a model is the host's to acquire,
# so this pin is the test's own, not a recipe of the builder.
PRETRAINED = ("Xenova/all-MiniLM-L6-v2", "751bff37182d3f1213fa05d7196b954e230abad9", {
    "config.json": (650, "7135149f7cffa1a573466c6e4d8423ed73b62fd2332c575bf738a0d033f70df7"),
    "tokenizer.json": (711661, "da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0"),
    "tokenizer_config.json": (366, "9261e7d79b44c8195c1cada2b453e55b00aeb81e907a6664974b4d7776172ab3"),
    "onnx/model_quantized.onnx": (22972370, "afdb6f1a0e45b715d0bb9b11772f032c399babd23bfc31fed1c170afc848bdb1"),
})


def check_pretrained_model(output, built):
    # 🤗 A pretrained model answers in the page: tokenizer → ONNX Runtime .wasm → pooled sentence vectors, all from
    # served files (no CDN, no Hub at run time). The questions are worded differently from the sentences they
    # match, so nearest-by-cosine is only right if the weights really ran.
    repo, revision, files = PRETRAINED
    cache = ROOT / "test-results/models" / repo                         # verified on every run, downloaded once
    for path, (size, sha256) in files.items():
        prepare_model_file(f"https://huggingface.co/{repo}/resolve/{revision}/{path}", cache / path,
                           sha256=sha256, size=size)
        served = output / "models" / repo / path
        served.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(cache / path, served)
    sentences = ["DNA is transcribed into messenger RNA inside the cell nucleus.",
                 "The pitcher struck out the batter with a fastball in the ninth inning.",
                 "Water speeds up when a pipe becomes narrower."]
    questions = ["How does a gene turn into RNA?", "Who was throwing in the baseball game?",
                 "Why does fluid flow faster through a thin tube?"]
    source = entry_module({"./transformers.mjs": ("pipeline", "env")}, """
env.allowRemoteModels = false;                                          // nothing may come from the Hub at run time
env.allowLocalModels = true;
env.localModelPath = new URL('./models/', location.href).pathname;      // a path: a full URL here loads nothing
env.backends.onnx.wasm.wasmPaths = new URL('./onnxruntime-web/', location.href).href;
const embed = await pipeline('feature-extraction', input.model, {dtype: 'q8', device: 'wasm'});
const vectors = await embed(input.texts, {pooling: 'mean', normalize: true});
window.receipt = {dims: vectors.dims, vectors: vectors.tolist(), version: env.version};
""", data={"model": repo, "texts": sentences + questions})
    engine = sorted(built["onnxruntime-web"]["files"])
    cases = observe_module(output, ("transformers.mjs", *("onnxruntime-web/" + name for name in engine),
                                    *(f"models/{repo}/{path}" for path in files)), source,
                           "<main>all-MiniLM-L6-v2</main>", absent="models/")
    dot = lambda a, b: sum(x * y for x, y in zip(a, b, strict=True))
    for row in cases:
        vectors = row.pop("vectors")
        assert row["dims"] == [6, 384] and all(math.isclose(dot(v, v), 1, abs_tol=1e-4) for v in vectors)
        table = [[dot(question, sentence) for sentence in vectors[:3]] for question in vectors[3:]]
        for index, scores in enumerate(table):                          # each question is nearest to its own sentence,
            others = [score for other, score in enumerate(scores) if other != index]
            assert scores[index] > max(others) + 0.2, table             # by a clear margin
        assert vectors == cases[0].get("first", vectors)                # and every run gives the same vectors
        cases[0].setdefault("first", vectors)
        row.update(model=f"{repo}@{revision[:7]}", dtype="q8", cosine=[[round(score, 4) for score in scores]
                                                                        for scores in table])
    cases[0].pop("first")
    return cases
