"""Build rich HTML with the locked Markdown provider, then embed it with PSWB.

The result is a complete document accepted by PSWB's existing ``views``
component. Authored content, view routes and optional figure providers belong
to the caller. Markdown owns document assembly; PSWB owns the HTML host.
"""
from __future__ import annotations

from . import markdown_lib

__all__ = ["render_document"]


def render_document(source: str, *, ascii_artist=None, dragowing=None,
                    theme: str = "github-like", interactive: bool = False,
                    title: str = "RenderMarket", raw_html: bool = False,
                    attr_list: bool = False) -> str:
    """Build Markdown first and pass only completed HTML to the optional PSWB.

    Use the existing locked ``pages`` group or ``test`` extra for PSWB.
    ``raw_html`` and ``attr_list`` opt in to Markdown's trusted authoring modes.
    Author sections and containers in the source; no host-side card assembly
    or provider discovery occurs. Specialist fences use explicit callbacks.
    Importing this module neither imports PSWB nor loads the Markdown source.
    """
    import pysaiyanweboo as ui
    from pswlib import render_market

    markdown_lib.assert_markdown_provenance()
    markdown = markdown_lib.load_markdown()
    if markdown is None:
        raise FileNotFoundError("vendor/markdown.py is required to render rich Markdown")
    renderers = render_market.fence_renderers(
        ascii_artist=ascii_artist, dragowing=dragowing, interactive=interactive,
    )
    fragment = markdown.markdown_to_html(
        source, raw_html=raw_html, attr_list=attr_list, fence_renderers=renderers,
    )
    css = ui.core_css(theme) + ui.page_fragment_css(fragment)
    if ascii_artist is not None:
        css += ascii_artist.flow_fragment_css(theme=theme)
    return ui.render_document(
        title=title, theme=theme, css=css,
        trusted_html='<main class="ui-page">' + fragment + '</main>',
        remote_scripts=ui.remote_scripts("plotly.js") if interactive else (),
    )
