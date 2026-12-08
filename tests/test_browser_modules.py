"""Test the actual optional ESM build in one existing CI lane, not the default runtime."""
import base64, hashlib, io, json, os, runpy, shutil, sys, tempfile, zipfile
from pathlib import Path

import pytest
from makimonolib.browser_entry import JSExpr, await_, entry_module, js, new
from makimonolib.vendor_support import load_cli_args

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "tools/build/browser-modules"
CLI = load_cli_args()


@pytest.mark.parametrize("name", ["exceljs", "plotly", "3dmol", "fflate", "guitar-acoustic"])
def test_adopted_receipt_contract(name, tmp_path):
    module = runpy.run_path(str(BUILDER / "build.py"))
    provider = module["ADOPTED"][name]
    select = module["adopted_sources"]
    rows = [
        {"name": key, **provider["origin"], "path": path, "destination": destination}
        for key, (path, destination) in provider["files"].items()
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
    ("3dmol", "add-npm", "BSD-3-Clause"),
    ("fflate", "add-npm", "MIT"),
    ("guitar-acoustic", "add", "CC-BY-3.0"),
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
        origin = provider["origin"]
        identity = (origin["package"], origin["version"]) if command == "add-npm" else (origin["repository"], origin["ref"])
        rename = ("--as", target.name) if command == "add-npm" else ()
        assert call.args[0].argv == (
            sys.executable, "-S", str(tool.resolve()), "--root", str(root.resolve()),
            command, *identity, source, "--name", key, *rename,
            "--dest", target.parent.as_posix(), "--license", license_id,
            *(("--allow-license",) if origin.get("license_reviewed") else ()))   # 🎸 CC-BY 3.0: reviewed, so allowed
        assert call.kwargs == {"cwd": root.resolve(), "timeout": 180, "check": True, "max_output_bytes": 4_000_000}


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
    prepare = runpy.run_path(str(BUILDER / "build.py"))["prepare_adopted"]
    for name in ("exceljs", "plotly"):
        prepare(name, adopt, tool)
    # Rebuild twice from the same installed/verified inputs, without downloading again.
    output = ROOT / "test-results/browser-modules"
    repeat = tmp_path / "repeat"
    for out in (output, repeat):
        for name in ("tone", "exceljs", "plotly"):
            extra = ("--adopt-root", adopt, "--adopt-tool", tool) if name != "tone" else ()
            run(sys.executable, "-S", BUILDER / "build.py", name, out, *extra)
    for name in ("tone-studio.min.js", "tone-studio.LICENSE.txt", "tone-studio.build.json",
                 "exceljs.mjs", "exceljs.LICENSE.txt", "exceljs.build.json",
                 "plotly.min.mjs", "plotly.LICENSE.txt", "plotly.build.json"):
        assert (output / name).read_bytes() == (repeat / name).read_bytes(), name
    for stem, filename, field in [
        ("tone-studio", "tone-studio.min.js", "subset"), ("exceljs", "exceljs.mjs", "bundle"),
        ("plotly", "plotly.min.mjs", "bundle"),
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
    # 🎸 guitar is a Sampler of the adopted recordings, built into the same folder; its urls are exactly those files.
    voices = json.loads((output / "tone-studio.build.json").read_text())["voices"]
    assert voices["guitar"]["instrument"] == "Sampler" and voices["sine"]["instrument"] == "Synth"
    prepare("guitar-acoustic", adopt, tool)
    guitar = runpy.run_path(str(BUILDER / "build.py"))["build_adopted"]("guitar-acoustic", output, adopt, tool)
    samples = sorted(name for name in guitar["files"] if name.endswith(".mp3"))
    octave = ["C4", "Cs4", "D4", "Ds4", "E4", "F4", "Fs4", "G4", "Gs4", "A4", "As4", "B4"]   # 🎹 one octave, black keys too
    assert samples == sorted(voices["guitar"]["options"]["urls"].values()) == sorted(n + ".mp3" for n in octave)
    assert list(voices["guitar"]["options"]["urls"]) == [n.replace("s", "#") for n in octave]
    for name in samples:
        data = (output / "guitar-acoustic" / name).read_bytes()
        assert data[:3] == b"ID3" or data[:2] == b"\xff\xfb", name            # 🎵 MP3 bytes, as recorded
        assert hashlib.sha256(data).hexdigest() == guitar["files"][name]["sha256"]
    assert "CC-BY 3.0" in (output / "guitar-acoustic.LICENSE.txt").read_text() and "Iowa" in (
        output / "guitar-acoustic" / "sample-source-info.txt").read_text()
    entry = output / "tone-voices.mjs"
    entry.write_text(entry_module({"tone": "./tone-studio.min.js"}, """
import assert from 'node:assert/strict';
const tone = await load('tone');
assert.deepEqual(tone.voices, input);
for (const {instrument} of Object.values(tone.voices)) assert.equal(typeof tone[instrument], 'function');
assert.equal(typeof tone.loaded, 'function');
""", data={**voices, "guitar": {**voices["guitar"], "options": {**voices["guitar"]["options"],
           "baseUrl": (output / "guitar-acoustic").as_uri() + "/"}}}), encoding="utf-8")
    run("node", str(entry), cwd=output)
    entry.unlink()
    # The actual Plotly distribution requires a DOM. Do not pretend a Node
    # import or a fake window validates rendering. Existing optional Playwright
    # is enabled for this one CI lane; no browser runtime is imported by Python.
    check_plotly_browser(output)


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


def observe_module(output, module, source, markup, css="", *, software_gl=False):
    """Observe the exact delivered module in the existing Chromium test lane."""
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
                errors, external = [], []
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
                        request.fulfill(body=bundles[url], content_type="text/javascript")
                    elif url == origin + "/favicon.ico":
                        request.fulfill(status=204, body=b"")
                    else:
                        external.append(url)
                        request.abort()
                page.route("**/*", route)
                page.goto(origin + "/nested/index.html")
                page.wait_for_function("window.receipt !== undefined || window.__makimonoModuleError !== undefined", timeout=30_000)
                module_error = page.evaluate("window.__makimonoModuleError ?? null")
                assert module_error is None and not errors and not external, (module_error, errors, external)
                observed = page.evaluate("window.receipt")
                cases.append({"theme": theme, "width": width, **observed})
                page.close()
    return cases


@pytest.mark.parametrize("name,version,member,license_id", [
    ("fflate", "0.8.3", "esm/browser.js", "MIT"),
    ("3dmol", "2.5.5", "build/3Dmol.es6-min.js", "BSD-3-Clause"),
])
def test_native_browser_modules(name, version, member, license_id, monkeypatch):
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
    assert (row["package"], row["version"], row["path"], row["destination"]) == (name, version, member, adopted)
    assert row["license"] == rows[name + "-license"]["license"] == license_id
    assert row["tarball_integrity"] == rows[name + "-license"]["tarball_integrity"]
    data = (output / adopted).read_bytes()
    assert len(data) == row["bytes"]
    assert hashlib.sha256(data).hexdigest() == row["sha256"]
    module = "site/" + name + ".mjs"
    assert built["native"] and built["module"]["sha256"] == row["sha256"]
    assert (output / module).read_bytes() == data and (output / "site" / (name + ".LICENSE.txt")).is_file()
    if name == "fflate":
        assert row["tarball_integrity"] == "sha512-tbZNuJrLwGUp3zshBtdy4W+ORxZuIh8a5ilyIEQDC5rY1f3U20JMry0Ll3WBzU58EZKsEuJFXhb5gwv8CsPvgA=="
        cases = check_fflate_browser(output, module)
    else:
        cases = check_3dmol_browser(output, module)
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
