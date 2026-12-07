"""Compose a browser ES-module entry from Python data and authored JS.

No JavaScript execution, dependency resolution, asset acquisition, or HTML
rendering takes place here. The browser's import() is the loader.
"""
import json


def entry_module(module: str, source: str, *, data=None) -> str:
    """Expose lazy load() and JSON input to an explicitly authored module body.

    Resolve module specifiers in the host's native module environment. The
    caller owns the served paths and source; use PSWB for HTML integration.
    Data follows JSON semantics (including JavaScript's number precision).
    """
    if not isinstance(module, str) or not module.strip():
        raise ValueError("expected a module specifier")
    if not isinstance(source, str):
        raise TypeError("expected authored JavaScript source")

    def literal(value):
        return json.dumps(value, ensure_ascii=True, allow_nan=False,
                          separators=(",", ":")).replace("<", "\\u003c")

    # Parse JSON rather than use an object literal: preserve "__proto__" keys.
    return (f"const load = () => import({literal(module)});\n"
            f"const input = JSON.parse({literal(literal(data))});\n"
            f"{source}\n")
