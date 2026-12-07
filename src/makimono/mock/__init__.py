"""Shared stdlib helpers for the lab's mocks live in ``mock.common``.

MCP ``record`` / FastMCP ``server`` and ``demos/openai_toolcall_mock.py``
stay separate. They only share JSONL I/O, id mints, well-known chat
headers, and the HTTP/1.1 SSE close. Protocol logic and log schemas
do not live here — force-joining those would couple two wire formats.
"""
