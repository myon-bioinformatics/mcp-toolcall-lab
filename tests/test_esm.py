"""Real Node ESM calls, using the existing pinned cli_args process boundary."""
import json, subprocess
from pathlib import Path

import pytest

from makimonolib.esm import NodeArgumentError, call_node
from makimonolib.portable_execution import execute

CORE = Path(__file__).resolve().parents[1] / "makimonolib/static/portable_execution.mjs"


@pytest.fixture
def module(tmp_path):
    path = tmp_path / "日本語 # module.mjs"
    path.write_text("""
export const constant = 2;
export function echo(a) { console.log('diagnostic'); return a; }
export async function sum(a, b) { return a + b; }
export default (a) => ({value: a});
export function fail() { throw new Error('intentional failure'); }
export function undefinedResult() {}
export const unsafe = () => 9007199254740992;
export const notFinite = () => Infinity;
export const big = () => 1n;
export const typed = () => new Uint8Array([1, 2]);
export const date = () => new Date(0);
export const noisy = () => { process.stdout.write('noise'); return 2; };
export const noReceipt = () => process.exit(0);
export const tooMuch = () => 'x'.repeat(10000);
export async function never() { await new Promise(resolve => setTimeout(resolve, 30000)); }
""", encoding="utf-8")
    return path


def test_named_default_async_and_unicode(module):
    value = {"日本語": ["🧪", None, True, -1, 2.5, 2**53 - 1]}
    assert call_node(module, "echo", [value]) == value
    assert call_node(module, "sum", [3, 5]) == 8
    assert call_node(module, "default", [value]) == {"value": value}


def test_portable_host_matches_shared_trace_export():
    request = {"schema": "lab-execution/1", "operation": "trace_summary",
               "input": {"jsonl": json.dumps({"event": "tools/call", "outcome": "success"})}}
    direct = call_node(CORE, "executeTrace", [request])
    assert direct["status"] == "ok"
    assert direct == execute(request)


@pytest.mark.parametrize("export", [
    "missing", "constant", "fail", "undefinedResult", "unsafe",
    "notFinite", "big", "typed", "date",
])
def test_invalid_exports_and_non_json_results_fail(module, export):
    with pytest.raises(subprocess.CalledProcessError):
        call_node(module, export)


@pytest.mark.parametrize("export", ["noisy", "noReceipt"])
def test_invalid_receipt_never_succeeds(module, export):
    with pytest.raises(ValueError):
        call_node(module, export)


@pytest.mark.parametrize("args", [
    "not an argument list", [2**53], [float("nan")], [{1: "non-string key"}],
])
def test_invalid_input_is_rejected_before_node(module, args):
    with pytest.raises(NodeArgumentError):
        call_node(module, "echo", args, node="/nonexistent/node")


def test_process_and_input_limits(module):
    with pytest.raises(NodeArgumentError, match="input exceeds"):
        call_node(module, "echo", ["too long"], max_input_bytes=1, node="/nonexistent/node")
    with pytest.raises(subprocess.SubprocessError, match="output byte limit"):
        call_node(module, "tooMuch", max_output_bytes=1024)
    with pytest.raises(subprocess.TimeoutExpired):
        call_node(module, "never", timeout=0.5)
