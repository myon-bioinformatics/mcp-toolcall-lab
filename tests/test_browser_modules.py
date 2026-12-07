"""Test the actual optional ESM build in one existing CI lane, not the default runtime."""
import hashlib, json, os, runpy, sys, tempfile
from pathlib import Path

import pytest
from mcp_toolcall_lab.browser_entry import entry_module
from mcp_toolcall_lab.vendor_support import load_cli_args

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "tools/build/browser-modules"
CLI = load_cli_args()


@pytest.mark.parametrize("name", ["exceljs", "plotly"])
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
    if name == "plotly":
        sources = select(name, {"schema": "js-adopt/1", "files": rows})
        for row in rows:
            path = tmp_path / row["destination"]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"changed")
        with pytest.raises(ValueError, match="original Git blob mismatch"):
            module["verify_original_blobs"](name, tmp_path, sources)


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
    provider = ROOT / "src/mcp_toolcall_lab/browser_entry.py"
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


def test_real_browser_modules(tmp_path):
    """The browser distribution runs under Node here; real DOM/audio is consumer CI."""
    tool = os.environ.get("MAKIMONO_JS_ADOPT")
    if not tool:
        pytest.skip("real npm asset lane not requested")
    tool = Path(tool).resolve()
    def run(*argv, cwd=ROOT):
        return CLI.run_command(CLI.Command([str(x) for x in argv]), cwd=cwd,
                               timeout=180, check=True, max_output_bytes=4_000_000).stdout
    run("npm", "ci", "--prefix", BUILDER, "--ignore-scripts")
    adopt = tmp_path / "adopt"
    adopt.mkdir()
    for path, name, filename in [
        ("dist/exceljs.min.js", "exceljs", "exceljs.min.js"),
        ("LICENSE", "exceljs-license", "exceljs.LICENSE.txt"),
    ]:
        run(sys.executable, "-S", tool, "--root", adopt, "add-npm", "exceljs", "4.4.0",
            path, "--name", name, "--as", filename, "--dest", "assets", "--license", "MIT")
    # Official Plotly release; no npm package installation or generated upstream code.
    for path, name in (("dist/plotly.min.js", "plotly"), ("LICENSE", "plotly-license")):
        run(sys.executable, "-S", tool, "--root", adopt, "add", "plotly/plotly.js",
            "bea2af3a45cc1b8753120b00f7f719f03e6ae528", path, "--name", name,
            "--dest", "assets/plotly", "--license", "MIT")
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
    source = entry_module("./exceljs.mjs", """
import assert from 'node:assert/strict';
const {Workbook, default: ExcelJS} = await load();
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
    # The actual Plotly distribution requires a DOM. Do not pretend a Node
    # import or a fake window validates rendering. Existing optional Playwright
    # is enabled for this one CI lane; no browser runtime is imported by Python.
    check_plotly_browser(output)


def check_plotly_browser(output):
    from playwright.sync_api import sync_playwright
    import pysaiyanweboo as ui

    bundle = (output / "plotly.min.mjs").read_bytes()
    traces = [
        {"type": "scatter", "x": ["一", "二"], "y": [2, 4]},
        {"type": "bar", "x": ["一", "二"], "y": [2, 4]},
        {"type": "heatmap", "x": ["一", "二"], "y": ["甲", "乙"], "z": [[1, None], [3, 4]], "showscale": False},
        {"type": "pie", "labels": ["一", "二"], "values": [2, 4], "textinfo": "label"},
        {"type": "waterfall", "x": ["一", "二"], "y": [2, 4], "measure": ["relative", "relative"]},
        {"type": "sankey", "node": {"label": ["一", "二"]}, "link": {"source": [0], "target": [1], "value": [2]}},
    ]
    evidence = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        try:
            for width in (320, 1280):
                for theme in ("modern", "github-like"):
                    page = browser.new_page(viewport={"width": width, "height": 720})
                    errors, external = [], []
                    page.on("pageerror", lambda error: errors.append(str(error)))
                    source = entry_module("./plotly.min.mjs", """
const {default: Plotly, newPlot, react, purge} = await load();
const root = document.getElementById('chart');
const observations = [];
const layout = {height: 280, margin: {l: 45, r: 20, t: 25, b: 40}, showlegend: false};
const config = {displayModeBar: false, responsive: true};
for (const trace of input) {
    await newPlot(root, [trace], layout, config);
    if (!root.querySelector('.main-svg') || root._fullData[0].type !== trace.type)
        throw Error('missing rendered trace ' + trace.type);
    if (trace.type === 'heatmap' && root.data[0].z[0][1] !== null)
        throw Error('missing value changed');
    observations.push(root._fullData[0].type);
    purge(root);
}
await newPlot(root, [input[0]], layout, config);
await react(root, [{...input[0], y: [3, 5]}], layout, config);
if (root.data[0].y.join(',') !== '3,5') throw Error('react did not update');
const bounds = root.getBoundingClientRect();
window.receipt = {version: Plotly.version, types: observations, updated: [...root.data[0].y],
                  chart_width: bounds.width, viewport: innerWidth,
                  document_width: document.documentElement.scrollWidth};
""", data=traces)
                    document = ui.render_document(theme=theme, css=ui.core_css(theme) + "\n#chart{width:100%;min-width:0}",
                        trusted_html='<main id="chart" aria-label="Plotly chart"></main>' + ui.module_script(source))
                    # Real Chromium DOM with exact generated artifact bytes served
                    # by Playwright routing. No CDN requests or fake Plotly object.
                    origin = "http://plotly-fixture.test"
                    def route(request):
                        url = request.request.url
                        if url == origin + "/nested/index.html":
                            request.fulfill(body=document, content_type="text/html; charset=utf-8")
                        elif url == origin + "/nested/plotly.min.mjs":
                            request.fulfill(body=bundle, content_type="text/javascript")
                        elif url == origin + "/favicon.ico":
                            request.fulfill(status=204, body=b"")
                        else:
                            external.append(url)
                            request.abort()
                    page.route("**/*", route)
                    page.goto(origin + "/nested/index.html")
                    page.wait_for_function("window.receipt !== undefined", timeout=30_000)
                    observed = page.evaluate("window.receipt")
                    assert observed["version"] == "4.1.2"
                    assert observed["types"] == [trace["type"] for trace in traces]
                    assert observed["updated"] == [3, 5]
                    assert 0 < observed["chart_width"] <= width
                    assert observed["document_width"] <= width
                    assert not errors and not external, (errors, external)
                    evidence.append({"theme": theme, "width": width, **observed})
                    page.close()
        finally:
            browser.close()
    (output / "plotly.browser.json").write_text(
        json.dumps({"schema": "makimono-plotly-browser/1", "bundle_sha256": hashlib.sha256(bundle).hexdigest(),
                    "cases": evidence}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
