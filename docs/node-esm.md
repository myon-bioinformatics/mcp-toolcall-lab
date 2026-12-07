# Calling a Node ES module from Python

Use the same local ESM source in Node and in browsers when its provider supports
both. Python's optional Node connection uses the already locked `cli_args`
provider for Node 26+ discovery, argv, binary stdin/stdout, timeout and shared
stdout/stderr cap. MAKIMONO owns only the export invocation and JSON boundary.

```python
from makimono.esm import call_node

result = call_node("./analytics.mjs", "aggregate", [[1, 2, 3]])
```

The local file and export are selected by trusted Python code. A named export
or `default` must be a function, and its synchronous or asynchronous result
must be JSON data. Functions receive positional arguments; classes, DOM-only
engines, binary/typed arrays, arbitrary objects, undefined, BigInt and
non-finite or unsafe integer numbers are not covered. Unicode is UTF-8.
Ordinary JSON/JavaScript number semantics apply, not binary floating-point
identity. Console diagnostics go to stderr; direct stdout writes interfere
with the result and are not a supported provider behavior.

The default input cap is 2 MiB, shared output cap 4 MiB and child timeout
15 seconds. No worker, daemon, npm install, module fetching, fallback,
arbitrary request-selected executable or new registry is introduced.
Every call starts one Node process; no claims about warm execution or
performance gains are made. The host remains responsible for trusted pinned
assets and their transitive dependencies. This is not a sandbox.

The existing fixed portable CLI remains unchanged (including its Python
adapter lookup, receipt and recursion protections). The regression test
calls its existing JavaScript trace-summary export and compares the entire
result with the current fixed Python-to-Node bridge.

```sh
uv run --locked --extra test pytest -q tests/test_esm.py
```
