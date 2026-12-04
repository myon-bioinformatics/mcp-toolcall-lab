"""Check the MCP package's advertised tool schemas."""

from __future__ import annotations

from pathlib import Path

from mcp_toolcall_lab.catalog import AVAILABLE_TOOLS, TOOL_DESCRIPTIONS
from mcp_toolcall_lab.server import create_mcp


ROOT = Path(__file__).resolve().parents[1]

EXPECTED_TOOL_SPECS = [
    {
        "name": "fetch_pixiv_dictionary_article",
        "description": TOOL_DESCRIPTIONS["fetch_pixiv_dictionary_article"],
        "inputSchema": {
            "additionalProperties": False,
            "properties": {"title": {"type": "string"}},
            "required": ["title"],
            "type": "object",
        },
    },
    {
        "name": "fetch_pixiv_dictionary_section",
        "description": TOOL_DESCRIPTIONS["fetch_pixiv_dictionary_section"],
        "inputSchema": {
            "additionalProperties": False,
            "properties": {
                "title": {"type": "string"},
                "heading": {"type": "string", "default": ""},
            },
            "required": ["title"],
            "type": "object",
        },
    },
    {
        "name": "fetch_wikipedia_article",
        "description": TOOL_DESCRIPTIONS["fetch_wikipedia_article"],
        "inputSchema": {
            "additionalProperties": False,
            "properties": {
                "title": {"type": "string"},
                "lang": {"type": "string", "default": "en"},
            },
            "required": ["title"],
            "type": "object",
        },
    },
    {
        "name": "fetch_wikipedia_section",
        "description": TOOL_DESCRIPTIONS["fetch_wikipedia_section"],
        "inputSchema": {
            "additionalProperties": False,
            "properties": {
                "title": {"type": "string"},
                "heading": {"type": "string", "default": ""},
            },
            "required": ["title"],
            "type": "object",
        },
    },
    {
        "name": "find_municipalities",
        "description": TOOL_DESCRIPTIONS["find_municipalities"],
        "inputSchema": {
            "additionalProperties": False,
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
            "type": "object",
        },
    },
    {
        "name": "find_stations",
        "description": TOOL_DESCRIPTIONS["find_stations"],
        "inputSchema": {
            "additionalProperties": False,
            "properties": {"municipality_code": {"type": "string"}},
            "required": ["municipality_code"],
            "type": "object",
        },
    },
    {
        "name": "find_transaction_prices",
        "description": TOOL_DESCRIPTIONS["find_transaction_prices"],
        "inputSchema": {
            "additionalProperties": False,
            "properties": {
                "municipality_code": {"type": "string"},
                "year": {"type": "integer"},
            },
            "required": ["municipality_code", "year"],
            "type": "object",
        },
    },
]


def advertised_specs_from_list_tools(tools) -> list[dict]:
    """Normalize FastMCP or MCP SDK tool objects to the Open WebUI-visible surface."""
    specs = []
    for tool in sorted(tools, key=lambda item: item.name):
        schema = (
            getattr(tool, "parameters", None)
            or getattr(tool, "input_schema", None)
            or getattr(tool, "inputSchema", None)
        )
        if hasattr(schema, "model_dump"):
            schema = schema.model_dump(mode="json")
        specs.append(
            {
                "name": tool.name,
                "description": tool.description,
                "inputSchema": schema,
            }
        )
    return specs


async def _advertised_specs(mcp) -> list[dict]:
    return advertised_specs_from_list_tools(await mcp.list_tools())


def test_product_named_copies_are_retired():
    assert not list(ROOT.glob("*mcp_mock.py"))


async def test_package_advertises_the_expected_tool_specs():
    package_specs = await _advertised_specs(create_mcp())
    assert package_specs == EXPECTED_TOOL_SPECS
    assert tuple(spec["name"] for spec in package_specs) == tuple(sorted(AVAILABLE_TOOLS))


def test_retired_ascii_html_document_adapter_is_absent_in_all_surfaces():
    """Keep the canonical Markdown adapter as the package's document provider."""
    from mcp_toolcall_lab import markdown_lib

    for name in ("to_web_ui_v1_html", "load_ascii_artist", "ascii_artist_py_path"):
        assert not hasattr(markdown_lib, name)
    assert callable(markdown_lib.load_markdown)
