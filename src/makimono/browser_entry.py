"""Compose a browser ES-module entry from Python data and authored JS.

No JavaScript execution, dependency resolution, asset acquisition, or HTML
rendering takes place here. Native static import or import() loads modules.
"""
import json, re
from dataclasses import dataclass


# ASCII JavaScript identifiers; module bindings use strict-mode restrictions.
_IDENTIFIER = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*\Z")
_RESERVED = frozenset((
    "arguments await break case catch class const continue debugger default delete do else enum eval "
    "export extends false finally for function if implements import in instanceof interface let new "
    "null package private protected public return static super switch this throw true try typeof "
    "var void while with yield input JSON"
).split())


@dataclass(frozen=True, slots=True)
class JSExpr:
    """An explicitly trusted JavaScript initializer, not a JSON string."""
    source: str

    def __post_init__(self):
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("expected a nonempty JavaScript expression")
        if "</script" in self.source.lower() or "<!--" in self.source:
            raise ValueError("inline script markup in JavaScript expression")


def entry_module(module: str | dict[str, str | list[str] | tuple[str, ...] | dict[str, str]],
                 source: str, *, data=None, consts: dict[str, object] | None = None) -> str:
    """Generate native imports, JSON input and ordered consts for authored JS.

    A specifier or name-to-specifier mapping uses lazy load()/load(name).
    A specifier-to-exports mapping emits static imports: sequences bind the
    original names, dictionaries map exported names to local aliases.
    Const values are JSON data unless explicitly wrapped in trusted JSExpr;
    initializers execute in dictionary order after imports and input.
    The caller owns the served paths and source; use PSWB for HTML integration.
    Data follows JSON semantics (including JavaScript's number precision).
    """
    def nonempty(value):
        return isinstance(value, str) and bool(value.strip())

    def identifier(value):
        return isinstance(value, str) and _IDENTIFIER.fullmatch(value) is not None

    seen = set(_RESERVED)

    def claim(name):
        if not identifier(name) or name in seen:
            raise ValueError("invalid or duplicate JavaScript binding")
        seen.add(name)

    if not isinstance(source, str):
        raise TypeError("expected authored JavaScript source")

    def literal(value):
        return json.dumps(value, ensure_ascii=True, allow_nan=False,
                          separators=(",", ":")).replace("<", "\\u003c")

    def json_value(value):
        # Parse JSON rather than use an object literal: preserve "__proto__" keys.
        return f"JSON.parse({literal(literal(value))})"

    if nonempty(module):
        seen.add("load")
        loader = f"const load = () => import({literal(module)});\n"
    elif isinstance(module, dict) and module and all(
            nonempty(name) and nonempty(specifier) for name, specifier in module.items()):
        seen.update(("load", "modules", "Object", "TypeError"))
        loader = (f"const modules = {json_value(module)};\n"
                  "const load = async name => {\n"
                  "    if (typeof name !== 'string' || !Object.hasOwn(modules, name))\n"
                  "        throw new TypeError('unknown module name');\n"
                  "    return import(modules[name]);\n"
                  "};\n")
    elif isinstance(module, dict) and module and all(
            nonempty(specifier) and isinstance(exports, (list, tuple, dict)) and exports
            for specifier, exports in module.items()):
        statements = []
        for specifier, exports in module.items():
            bindings = exports.items() if isinstance(exports, dict) else ((name, name) for name in exports)
            names = []
            for exported, local in bindings:
                if not nonempty(exported):
                    raise ValueError("invalid JavaScript export name")
                claim(local)
                # ES2022 also permits quoted export names, e.g. "a-b" as alias.
                name = exported if identifier(exported) else literal(exported)
                names.append(name if name == local else f"{name} as {local}")
            statements.append(f"import {{ {', '.join(names)} }} from {literal(specifier)};\n")
        loader = "".join(statements)
    else:
        raise ValueError("expected a module specifier, named module mapping, or static import mapping")

    if consts is not None and not isinstance(consts, dict):
        raise ValueError("expected a dictionary of const bindings")
    declarations = []
    for name, value in (consts or {}).items():
        claim(name)
        initializer = f"(\n{value.source}\n)" if isinstance(value, JSExpr) else json_value(value)
        declarations.append(f"const {name} = {initializer};\n")
    return loader + f"const input = {json_value(data)};\n" + "".join(declarations) + f"{source}\n"
