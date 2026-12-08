"""MAKIMONO's public Python API. No runtime is started by importing this module."""

from importlib import import_module as _import_module

# Explicit public symbols; lazily return the owning implementation object.
# The implementation package is not an alternative public import surface.
_EXPORTS = {
    "JSExpr": "browser_entry",
    "await_": "browser_entry",
    "entry_module": "browser_entry",
    "js": "browser_entry",
    "new": "browser_entry",
    "NodeArgumentError": "esm",
    "call_node": "esm",
    "python_room_source": "pyodide",
    "invoke_json": "pyodide",
    "prepare_model_file": "model_prepare",
    "verify_model_file": "model_prepare",
    "IntegrityError": "model_prepare",
    "Section": "markdown_lib",
    "parse_sections": "markdown_lib",
    "lookup_heading": "markdown_lib",
    "slugify": "markdown_lib",
    "load_markdown": "markdown_lib",
    "assert_markdown_provenance": "markdown_lib",
    "Registry": "source_access",
    "default_registry": "source_access",
    "fetch_snapshot": "source_access",
    "make_snapshot": "source_access",
    "extract_snapshot": "source_access",
    "extract": "adapters.html_snapshot",
    "inspect_css": "adapters.css_inspect",
    "inspect_html_styles": "adapters.css_inspect",
    "execute": "portable_execution",
    "canonical_request": "portable_execution",
    "request_sha256": "portable_execution",
    "Session": "mcp_inprocess",
    "browser_tools": "mcp_inprocess",
    "KeywordBackend": "jev_backend",
    "decide_route": "jev_router",
    "fetch_wikipedia_article": "wikipedia_tool",
    "fetch_wikipedia_section": "wikipedia_tool",
    "fetch_pixiv_dictionary_article": "pixiv_dictionary_tool",
    "fetch_pixiv_dictionary_section": "pixiv_dictionary_tool",
    "create_mcp": "server",
    "run_server": "server",
}
__all__ = tuple(_EXPORTS)


def __getattr__(name):
    try:
        owner = _EXPORTS[name]
    except KeyError:
        raise AttributeError(name) from None
    return getattr(_import_module(f"makimonolib.{owner}"), name)


def __dir__():
    return sorted(set(globals()) | set(__all__))


if __name__ == "__main__":
    from makimonolib.server import mcp, run_server

    run_server(mcp)
