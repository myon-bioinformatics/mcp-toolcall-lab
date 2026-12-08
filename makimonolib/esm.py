"""Call a trusted local ES-module export from Python through the locked CLI runner."""
import json, math
from pathlib import Path

from .vendor_support import load_cli_args

MAX_SAFE_INTEGER = 2**53 - 1
_ENTRY = """
import {Console} from 'node:console';
import {readFileSync} from 'node:fs';
const [url, name] = process.argv.slice(1);
globalThis.console = new Console({stdout: process.stderr, stderr: process.stderr});
const args = JSON.parse(readFileSync(0, 'utf8'));
const mod = await import(url);
if (!Object.hasOwn(mod, name) || typeof mod[name] !== 'function') {
  throw new TypeError('ES module export is not callable: ' + name);
}
const result = await Reflect.apply(mod[name], undefined, args);
const output = JSON.stringify({result}, function(key, value) {
  const raw = this[key];
  if (raw !== null && typeof raw === 'object' &&
      (raw !== value || (!Array.isArray(raw) &&
       ![Object.prototype, null].includes(Object.getPrototypeOf(raw))))) {
    throw new TypeError('ES module result must be plain JSON data');
  }
  if (typeof value === 'number' &&
      (!Number.isFinite(value) || (Number.isInteger(value) && !Number.isSafeInteger(value)))) {
    throw new RangeError('ES module result number is not safely representable in JSON');
  }
  if (['undefined', 'function', 'symbol', 'bigint'].includes(typeof value)) {
    throw new TypeError('ES module result must be JSON data');
  }
  return value;
});
process.stdout.write(output);
"""


def _validate_json(value):
    if value is None or isinstance(value, bool):
        return
    if isinstance(value, str):
        value.encode("utf-8")
    elif isinstance(value, int):
        if abs(value) > MAX_SAFE_INTEGER:
            raise ValueError("integer exceeds JavaScript safe integer range")
    elif isinstance(value, float):
        if not math.isfinite(value) or (value.is_integer() and abs(value) > MAX_SAFE_INTEGER):
            raise ValueError("number is not safely representable in JSON")
    elif isinstance(value, (list, tuple)):
        for item in value:
            _validate_json(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError("JSON object keys must be strings")
            key.encode("utf-8")
            _validate_json(item)
    else:
        raise TypeError("ES module arguments and result must be JSON data")


class NodeArgumentError(ValueError):
    """The caller's positional JSON arguments were rejected before Node launch."""


def call_node(module, export, args=(), *, node=None, timeout=15,
              max_input_bytes=2 * 1024 * 1024, max_output_bytes=4 * 1024 * 1024):
    """Await a named/default function export of a trusted local .mjs or ESM .js file.

    The host selects the file, export and Node executable; never expose those
    choices to an untrusted request. One process per call; JSON positional
    arguments/result only. This is not a sandbox, resolver or browser runtime.
    """
    path = Path(module).resolve(strict=True)
    if path.suffix not in (".mjs", ".js") or not path.is_file():
        raise ValueError("expected a local ES module file")
    if not isinstance(export, str) or not export or "\0" in export:
        raise ValueError("expected a nonempty export name")
    if type(max_input_bytes) is not int or max_input_bytes < 0:
        raise ValueError("max_input_bytes must be a nonnegative integer")
    if type(max_output_bytes) is not int or max_output_bytes < 0:
        raise ValueError("max_output_bytes must be a nonnegative integer")
    try:
        if not isinstance(args, (tuple, list)):
            raise TypeError("args must be a list or tuple of positional arguments")
        _validate_json(args)
        payload = json.dumps(args, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError, RecursionError) as exc:
        raise NodeArgumentError(str(exc)) from exc
    if len(payload) > max_input_bytes:
        raise NodeArgumentError("ES module input exceeds byte limit")
    cli = load_cli_args()
    command = cli.node_command("-e", _ENTRY, "--", path.as_uri(), export,
                               node=node, node_flags=("--input-type=module",))
    completed = cli.run_command_bytes(command, stdin=payload, timeout=timeout,
                                      max_output_bytes=max_output_bytes)
    receipt = json.loads(completed.stdout.decode("utf-8"))
    if not isinstance(receipt, dict) or set(receipt) != {"result"}:
        raise ValueError("invalid ES module result envelope")
    _validate_json(receipt["result"])
    return receipt["result"]
