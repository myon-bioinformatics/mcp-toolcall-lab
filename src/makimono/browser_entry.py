"""Compose a browser ES-module entry from Python data and authored JS.

No JavaScript execution, dependency resolution, asset acquisition, or HTML
rendering takes place here. Native static import or import() loads modules.
"""
import json, re


# ASCII JavaScript identifiers; module bindings use strict-mode restrictions.
_IDENTIFIER = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*\Z")
_RESERVED = frozenset((
    "arguments await break case catch class const continue debugger default delete do else enum eval "
    "export extends false finally for function if implements import in instanceof interface let new "
    "null package private protected public return static super switch this throw true try typeof "
    "var void while with yield input"
).split())


def entry_module(module: str | dict[str, str | list[str] | tuple[str, ...] | dict[str, str]],
                 source: str, *, data=None) -> str:
    """Generate native imports and JSON input for authored JS.

    A specifier or name-to-specifier mapping uses lazy load()/load(name).
    A specifier-to-exports mapping emits static imports: sequences bind the
    original names, dictionaries map exported names to local aliases.
    The caller owns the served paths and source; use PSWB for HTML integration.
    Data follows JSON semantics (including JavaScript's number precision).
    """
    def nonempty(value):
        return isinstance(value, str) and bool(value.strip())

    def identifier(value):
        return isinstance(value, str) and _IDENTIFIER.fullmatch(value) is not None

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
    elif isinstance(module, dict) and module and all(
            nonempty(specifier) and isinstance(exports, (list, tuple, dict)) and exports
            for specifier, exports in module.items()):
        seen, statements = set(), []
        for specifier, exports in module.items():
            bindings = exports.items() if isinstance(exports, dict) else ((name, name) for name in exports)
            names = []
            for exported, local in bindings:
                if not nonempty(exported) or not identifier(local) or local in _RESERVED or local in seen:
                    raise ValueError("invalid or duplicate JavaScript import binding")
                seen.add(local)
                # ES2022 also permits quoted export names, e.g. "a-b" as alias.
                name = exported if identifier(exported) else literal(exported)
                names.append(name if name == local else f"{name} as {local}")
            statements.append(f"import {{ {', '.join(names)} }} from {literal(specifier)};\n")
        loader = "".join(statements)
    else:
        raise ValueError("expected a module specifier, named module mapping, or static import mapping")

    # Parse JSON rather than use an object literal: preserve "__proto__" keys.
    return (loader + f"const input = JSON.parse({literal(literal(data))});\n"
            f"{source}\n")
