"""Compose a browser ES-module entry from Python data and authored JS.

No JavaScript execution, dependency resolution, asset acquisition, or HTML
rendering takes place here. The browser's import() is the loader.
"""
import json


def entry_module(module: str | dict[str, str], source: str, *, data=None) -> str:
    """Expose lazy load() or named load(name) and JSON input to authored JS.

    Resolve module specifiers in the host's native module environment. The
    caller owns the served paths and source; use PSWB for HTML integration.
    Data follows JSON semantics (including JavaScript's number precision).
    """
    def nonempty(value):
        return isinstance(value, str) and bool(value.strip())

    if not isinstance(source, str):
        raise TypeError("expected authored JavaScript source")

    def literal(value):
        return json.dumps(value, ensure_ascii=True, allow_nan=False,
                          separators=(",", ":")).replace("<", "\\u003c")

    if nonempty(module):
        loader = f"const load = () => import({literal(module)});\n"
    elif isinstance(module, dict) and module and all(
            nonempty(name) and nonempty(specifier) for name, specifier in module.items()):
        loader = (f"const modules = JSON.parse({literal(literal(module))});\n"
                  "const load = async name => {\n"
                  "    if (typeof name !== 'string' || !Object.hasOwn(modules, name))\n"
                  "        throw new TypeError('unknown module name');\n"
                  "    return import(modules[name]);\n"
                  "};\n")
    else:
        raise ValueError("expected a module specifier or nonempty named module mapping")

    # Parse JSON rather than use an object literal: preserve "__proto__" keys.
    return (loader + f"const input = JSON.parse({literal(literal(data))});\n"
            f"{source}\n")
