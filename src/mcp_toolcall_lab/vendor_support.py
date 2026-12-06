"""One locked CLI provider bootstrap for source checkouts and installed packages."""
from pathlib import Path

_PACKAGE = Path(__file__).resolve().parent
_CHECKOUT = _PACKAGE.parent.name == "src"
REPO_ROOT = _PACKAGE.parents[1] if _CHECKOUT else _PACKAGE

def load_cli_args():
    """The locked cli_args as "mcp_toolcall_lab_cli_args", loaded and source-checked by its own load_vendored."""
    import runpy, sys

    source = REPO_ROOT / "vendor/cli_args.py" if _CHECKOUT else _PACKAGE / "cli_args.py"
    load = getattr(sys.modules.get("mcp_toolcall_lab_cli_args"), "load_vendored", None) or runpy.run_path(str(source))["load_vendored"]
    return load("mcp_toolcall_lab_cli_args", source)
