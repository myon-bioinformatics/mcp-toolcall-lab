"""Connect MAKIMONO's locked Markdown provider to PSWB's RenderMarket.

The result is a complete document accepted by PSWB's existing ``views``
component. Authored content, view routes and optional figure providers belong
to the caller; Markdown parsing and rendering remain with their providers.
"""
from __future__ import annotations

from . import markdown_lib

__all__ = ["render_document"]


def render_document(source: str, *, ascii_artist=None, dragowing=None,
                    theme: str = "github-like", interactive: bool = False,
                    title: str = "RenderMarket", cards=()) -> str:
    """Render with the packaged Markdown and the optional installed PSWB.

    Use the existing locked ``pages`` group or ``test`` extra for PSWB.
    Optional providers, cards and interactive Plotly rendering follow
    ``pswlib.render_market.render_document``; no providers are discovered.
    Importing this module neither imports PSWB nor loads the Markdown source.
    """
    from pswlib import render_market

    markdown_lib.assert_markdown_provenance()
    markdown = markdown_lib.load_markdown()
    if markdown is None:
        raise FileNotFoundError("vendor/markdown.py is required to render rich Markdown")
    return render_market.render_document(
        source, markdown=markdown, ascii_artist=ascii_artist, dragowing=dragowing,
        theme=theme, interactive=interactive, title=title, cards=cards,
    )
