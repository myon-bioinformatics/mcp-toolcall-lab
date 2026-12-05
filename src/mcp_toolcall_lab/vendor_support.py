"""One locked CLI provider bootstrap for source checkouts and installed packages."""
from pathlib import Path

_PACKAGE = Path(__file__).resolve().parent
_CHECKOUT = _PACKAGE.parent.name == "src"
REPO_ROOT = _PACKAGE.parents[1] if _CHECKOUT else _PACKAGE

def load_cli_args():
    """Load the single trusted provider without changing the import search path."""
    import importlib.util
    import sys
    key = "mcp_toolcall_lab_cli_args"
    source = (REPO_ROOT / "vendor/cli_args.py" if _CHECKOUT else _PACKAGE / "cli_args.py").resolve(strict=True)
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, source)
        module = importlib.util.module_from_spec(spec)
        sys.modules[key] = module
        try:
            spec.loader.exec_module(module)
        except BaseException:
            sys.modules.pop(key, None)
            raise
    provider = sys.modules[key]
    if Path(provider.__file__).resolve() != source:
        raise ImportError("cli_args already loaded from a different source")
    return provider
