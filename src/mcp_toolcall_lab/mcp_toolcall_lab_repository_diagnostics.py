"""Static repository diagnostics for GitHub Pages.

This module is the mcp-toolcall-lab consumer of gh_identity's repository
metadata v1 contract and PySaiyanWeBoo's RepositoryDiagnostics renderer. It reuses
this repository's anonymous GitHub resolver for observations rather than
duplicating resolver semantics.
"""
from __future__ import annotations

import os, sys
from pathlib import Path; from types import ModuleType; from typing import Any, Mapping

from .github_public_resolver import write_diagnostics

REPO_ROOT = Path(__file__).resolve().parents[2]
GH_IDENTITY_PATH = REPO_ROOT / "vendor" / "gh_identity.py"
REPOSITORY = "myon-bioinformatics/mcp-toolcall-lab"
_TOOLING_COMMANDS = ("git", "gh", "node", "npm", "npx")


def _load_gh_identity() -> ModuleType:
    """Load the checkout-only provider through the existing shared bootstrap."""
    from .vendor_support import load_cli_args

    return load_cli_args().load_vendored("mcp_toolcall_lab_vendor_gh_identity", GH_IDENTITY_PATH)


def build_record(
    env: Mapping[str, str] | None = None,
    *,
    now: str | None = None,
    working_tree_bytes: int | None = None,
) -> dict[str, Any]:
    """The gh_identity repository-metadata record for this checkout's HEAD."""
    gh = _load_gh_identity()
    root = str(REPO_ROOT)
    wtb = gh.git_tracked_file_bytes(REPO_ROOT) if working_tree_bytes is None else working_tree_bytes
    tooling = gh.tool_versions(_TOOLING_COMMANDS, include_python=True)
    return gh.repository_metadata(
        root,
        repository=REPOSITORY,
        env=os.environ if env is None else env,
        measurements={"working_tree_bytes": wtb},
        tooling=tooling,
        generated_at=now,
    )


def panel_html() -> str:
    """🩺 The lab page's ``#diagnostics`` panel: PySaiyanWeBoo's diagnostics card (its CSS and renderer embedded, nothing
    from a CDN), filled from ``repository-diagnostics.json`` beside the page; one page, not a page of its own."""
    import pysaiyanweboo  # the pinned git dependency (pages group / test extra)

    body = pysaiyanweboo.repository_diagnostics_body(REPOSITORY, icon=None,
                                                     description="Canonical public metadata plus anonymous GitHub URL observations.")
    return (body.replace("<h1 ", "<h2 ", 1).replace("</h1>", "</h2>", 1)   # 🔢 the page keeps its one h1
            + f"<style>{pysaiyanweboo.css_source('repository-diagnostics.css')}</style>"
            + pysaiyanweboo.classic_script(pysaiyanweboo.js_source("repository-diagnostics.js"))
            + pysaiyanweboo.classic_script('RepositoryDiagnostics.mount(document, "./repository-diagnostics.json");'))


def write_pages(
    out_dir: Path,
    *,
    probe: bool = True,
    env: Mapping[str, str] | None = None,
) -> dict[str, Any]:
    """Write the JSON and JSONL the lab page's ``#diagnostics`` panel reads into a Pages tree."""
    return write_diagnostics(out_dir, build_record(env), probe=probe)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    target = Path(argv[0]) if len(argv) > 0 else REPO_ROOT / "_site"
    write_pages(target)


if __name__ == "__main__":
    raise SystemExit(main())
