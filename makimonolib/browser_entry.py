"""Compose a browser ES-module entry from Python data and symbolic JS calls.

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


def _identifier(value):
    return isinstance(value, str) and _IDENTIFIER.fullmatch(value) is not None


def _literal(value):
    return json.dumps(value, ensure_ascii=True, allow_nan=False,
                      separators=(",", ":")).replace("<", "\\u003c")


def _json_value(value):
    # Parse JSON rather than use an object literal: preserve "__proto__" keys.
    return f"JSON.parse({_literal(_literal(value))})"


def _group(value):
    # Newlines also terminate any trailing authored line comment.
    return f"(\n{value.source}\n)"


def _argument(value):
    if isinstance(value, JSExpr):
        return _group(value)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(map(_argument, value)) + "]"
    if isinstance(value, dict):
        if not all(isinstance(key, str) for key in value):
            raise ValueError("expected string keys in JavaScript argument")
        # Computed properties preserve __proto__ as an ordinary own key.
        return "{" + ", ".join(f"[{_literal(key)}]: {_argument(item)}"
                               for key, item in value.items()) + "}"
    return _literal(value)


@dataclass(frozen=True, slots=True, eq=False)
class JSExpr:
    """A symbolic JavaScript expression; raw source must be explicitly trusted."""
    source: str

    def __post_init__(self):
        if not isinstance(self.source, str) or not self.source.strip():
            raise ValueError("expected a nonempty JavaScript expression")
        if "</script" in self.source.lower() or "<!--" in self.source:
            raise ValueError("inline script markup in JavaScript expression")

    def __getattr__(self, name):
        if name.startswith("__") or not _identifier(name):
            raise AttributeError(name)
        return JSExpr(f"{_group(self)}.{name}")

    def __getitem__(self, key):
        return JSExpr(f"{_group(self)}[{_argument(key)}]")

    def __call__(self, *args):
        return JSExpr(f"{_group(self)}({', '.join(map(_argument, args))})")

    def __bool__(self):
        raise TypeError("a JavaScript expression is not a Python truth value")

    def __eq__(self, other):
        raise TypeError("JavaScript expressions cannot be compared in Python")

    def __ne__(self, other):
        raise TypeError("JavaScript expressions cannot be compared in Python")

    def __iter__(self):
        raise TypeError("a JavaScript expression is not a Python iterable")


class _JSNames:
    __slots__ = ()

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return self[name]

    def __getitem__(self, name):
        if not _identifier(name) or name in _RESERVED - {"input", "JSON"}:
            raise ValueError("expected a JavaScript reference name")
        return JSExpr(name)


js = _JSNames()


def new(constructor: JSExpr, *args) -> JSExpr:
    """Generate a native constructor call without instantiating in Python."""
    if not isinstance(constructor, JSExpr):
        raise TypeError("expected a symbolic constructor")
    return JSExpr(f"new {_group(constructor)}({', '.join(map(_argument, args))})")


def await_(expression: JSExpr) -> JSExpr:
    """Generate native await without running an event loop in Python."""
    if not isinstance(expression, JSExpr):
        raise TypeError("expected a symbolic expression")
    return JSExpr(f"await {_group(expression)}")


def entry_module(module: str | dict[str, str | list[str] | tuple[str, ...] | dict[str, str]],
                 source: str | JSExpr | list[JSExpr] | tuple[JSExpr, ...], *,
                 data=None, consts: dict[str, object] | None = None) -> str:
    """Generate native imports, JSON input and ordered consts for authored JS.

    A specifier or name-to-specifier mapping uses lazy load()/load(name).
    A specifier-to-exports mapping emits static imports: sequences bind the
    original names, dictionaries map exported names to local aliases.
    Const values are JSON data unless explicitly wrapped in trusted JSExpr;
    initializers execute in dictionary order after imports and input.
    Source may be authored text or an expression (or sequence of expressions).
    The caller owns the served paths and source; use PSWB for HTML integration.
    Data follows JSON semantics (including JavaScript's number precision).
    """
    def nonempty(value):
        return isinstance(value, str) and bool(value.strip())

    seen = set(_RESERVED)

    def claim(name):
        if not _identifier(name) or name in seen:
            raise ValueError("invalid or duplicate JavaScript binding")
        seen.add(name)

    if isinstance(source, JSExpr):
        source = _group(source) + ";"
    elif isinstance(source, (list, tuple)) and all(isinstance(expr, JSExpr) for expr in source):
        source = "\n".join(_group(expr) + ";" for expr in source)
    elif not isinstance(source, str):
        raise TypeError("expected authored JavaScript source or symbolic expressions")

    if nonempty(module):
        seen.add("load")
        loader = f"const load = () => import({_literal(module)});\n"
    elif isinstance(module, dict) and module and all(
            nonempty(name) and nonempty(specifier) for name, specifier in module.items()):
        seen.update(("load", "modules", "Object", "TypeError"))
        loader = (f"const modules = {_json_value(module)};\n"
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
                name = exported if _identifier(exported) else _literal(exported)
                names.append(name if name == local else f"{name} as {local}")
            statements.append(f"import {{ {', '.join(names)} }} from {_literal(specifier)};\n")
        loader = "".join(statements)
    else:
        raise ValueError("expected a module specifier, named module mapping, or static import mapping")

    if consts is not None and not isinstance(consts, dict):
        raise ValueError("expected a dictionary of const bindings")
    declarations = []
    for name, value in (consts or {}).items():
        claim(name)
        initializer = _group(value) if isinstance(value, JSExpr) else _json_value(value)
        declarations.append(f"const {name} = {initializer};\n")
    return loader + f"const input = {_json_value(data)};\n" + "".join(declarations) + f"{source}\n"
