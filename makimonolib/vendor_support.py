"""One locked CLI provider bootstrap for source checkouts and installed packages."""
from pathlib import Path

_PACKAGE = Path(__file__).resolve().parent
_CHECKOUT = (_PACKAGE.parent / "vendor" / "cli_args.py").is_file()
REPO_ROOT = _PACKAGE.parent if _CHECKOUT else _PACKAGE

def load_cli_args():
    """The locked cli_args as "makimono_cli_args", loaded and source-checked by its own load_vendored."""
    import runpy, sys

    source = REPO_ROOT / "vendor/cli_args.py" if _CHECKOUT else _PACKAGE / "cli_args.py"
    load = getattr(sys.modules.get("makimono_cli_args"), "load_vendored", None) or runpy.run_path(str(source))["load_vendored"]
    return load("makimono_cli_args", source)
