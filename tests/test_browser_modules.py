"""Test the actual optional ESM build in one existing CI lane, not the default runtime."""
import hashlib, json, os, runpy, sys, tempfile
from pathlib import Path

import pytest
from mcp_toolcall_lab.vendor_support import load_cli_args

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "tools/build/browser-modules"
CLI = load_cli_args()


def test_exceljs_receipt_contract():
    module = runpy.run_path(str(BUILDER / "build.py"))
    select = module["exceljs_sources"]
    rows = [
        {"name": name, "source": "npm", "package": "exceljs", "version": module["EXCELJS_VERSION"],
         "tarball_integrity": module["EXCELJS_INTEGRITY"], "path": path, "destination": destination}
        for name, path, destination in [
            ("exceljs", "dist/exceljs.min.js", "assets/exceljs.min.js"),
            ("exceljs-license", "LICENSE", "assets/exceljs.LICENSE.txt"),
        ]
    ]
    assert set(select({"schema": "js-adopt/1", "files": rows})) == {"exceljs", "exceljs-license"}
    for bad in (rows[:1], rows + rows[:1], [{**rows[0], "version": "4.4.1"}, rows[1]],
                [{**rows[0], "tarball_integrity": "changed"}, rows[1]],
                [{**rows[0], "destination": "wrong.js"}, rows[1]]):
        with pytest.raises(ValueError):
            select({"schema": "js-adopt/1", "files": bad})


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
    # Rebuild twice from the same installed/verified inputs, without downloading again.
    output = ROOT / "test-results/browser-modules"
    repeat = tmp_path / "repeat"
    for out in (output, repeat):
        for name in ("tone", "exceljs"):
            extra = ("--adopt-root", adopt, "--adopt-tool", tool) if name == "exceljs" else ()
            run(sys.executable, "-S", BUILDER / "build.py", name, out, *extra)
    for name in ("tone-studio.min.js", "tone-studio.LICENSE.txt", "tone-studio.build.json",
                 "exceljs.mjs", "exceljs.LICENSE.txt", "exceljs.build.json"):
        assert (output / name).read_bytes() == (repeat / name).read_bytes(), name
    for stem, filename, field in [
        ("tone-studio", "tone-studio.min.js", "subset"), ("exceljs", "exceljs.mjs", "bundle"),
    ]:
        receipt = json.loads((output / (stem + ".build.json")).read_text())
        data = (output / filename).read_bytes()
        assert receipt[field]["bytes"] == len(data)
        assert receipt[field]["sha256"] == hashlib.sha256(data).hexdigest()
        print(stem, json.dumps(receipt[field]))
    # Import the actual emitted ESM, not a stand-in or installed Node ExcelJS.
    # Check Japanese text, numeric values, a formula, formatting and a merge.
    run("node", "--input-type=module", "-e", """
import assert from 'node:assert/strict';
import {Workbook} from './exceljs.mjs';
import ExcelJS from './exceljs.mjs';
assert.equal(Workbook, ExcelJS.Workbook);
const book = new Workbook();
const sheet = book.addWorksheet('売上');
sheet.addRow(['日本語', 42, {formula: 'B1*2', result: 84}]);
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
""", cwd=output)
