"""The MAKIMONO identifiers (package, console scripts, MAKIMONO_* variables) as users meet them."""
from __future__ import annotations

import importlib
import importlib.util
import io
import json
import sys
import tomllib
from pathlib import Path

import pytest

from makimono.vendor_support import load_cli_args

ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))


def test_project_and_console_scripts_use_the_makimono_names():
    assert PYPROJECT["project"]["name"] == "makimono"
    scripts = PYPROJECT["project"]["scripts"]
    assert scripts and all(name.startswith("makimono-") for name in scripts)
    assert PYPROJECT["tool"]["hatch"]["build"]["targets"]["wheel"]["packages"] == ["src/makimono"]
    for target in scripts.values():
        module, _, function = target.partition(":")
        assert module.startswith("makimono.")
        assert callable(getattr(importlib.import_module(module), function))


def test_the_previous_package_name_is_not_importable_and_the_directory_is_gone():
    assert importlib.util.find_spec("mcp_toolcall_lab") is None
    assert not (ROOT / "src" / "mcp_toolcall_lab").exists()
    assert (ROOT / "src" / "makimono" / "__init__.py").is_file()


def test_browser_entry_import_does_not_load_application_modules():
    script = """
import json, sys
sys.path.insert(0, sys.argv[1])
import makimono
from makimono.browser_entry import entry_module
assert entry_module('./provider.mjs', '').startswith('const load = ')
for name in ('AVAILABLE_TOOLS', 'TOOL_DESCRIPTIONS', 'create_mcp', 'mcp', 'run_server'):
    assert not hasattr(makimono, name), name
print(json.dumps(sorted(name for name in sys.modules
                        if name == 'makimono' or name.startswith('makimono.'))))
"""
    cli = load_cli_args()
    result = cli.run_command(cli.Command([sys.executable, "-I", "-S", "-c", script,
                                         str(ROOT / "src")]), timeout=10, check=True)
    assert json.loads(result.stdout) == ["makimono", "makimono.browser_entry"]


def test_frontends_help_names_the_new_module(capsys):
    from makimono import frontends

    assert frontends.main(["--help"]) == 0
    assert "usage: python -m makimono.frontends [librechat|openwebui|stub]" in capsys.readouterr().out


@pytest.mark.parametrize("env, expected", [
    ({"MAKIMONO_LOG": "from-env.jsonl"}, "from-env.jsonl"),
    ({}, "test-results/mcp-toolcalls.jsonl"),
])
def test_chat_ui_send_reads_the_mcp_log_default_from_makimono_log(monkeypatch, env, expected):
    from makimono import chat_ui

    monkeypatch.delenv("MAKIMONO_LOG", raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    seen = {}
    monkeypatch.setattr(chat_ui, "send_in_browser", lambda **_: {"send_clicked": False})
    monkeypatch.setattr(chat_ui, "classify_send_result", lambda **kw: seen.update(classified=kw["mcp_log"]) or {})
    monkeypatch.setattr(chat_ui, "snapshot_trace", lambda **kw: seen.update(traced=kw["mcp_log"]) or {})
    monkeypatch.setattr(chat_ui, "write_observation", lambda *a, **kw: {})
    assert chat_ui.main(["send"]) == 1
    assert seen == {"classified": Path(expected), "traced": Path(expected)}


def test_portable_execution_cli_logs_to_makimono_log(monkeypatch, tmp_path):
    from makimono import portable_execution

    log = tmp_path / "ledger.jsonl"
    monkeypatch.setenv("MAKIMONO_LOG", str(log))
    monkeypatch.setattr(sys, "stdin", type("Stdin", (), {"buffer": io.BytesIO(b"not json")})())
    portable_execution.main([])
    rows = [json.loads(line) for line in log.read_text().splitlines()]
    assert rows == [{"event": "portable/execution", "status": "unsupported", "execution_mode": "unsupported", "provenance": None}]


def test_portable_execution_cli_writes_no_ledger_without_makimono_log(monkeypatch, tmp_path, capsys):
    from makimono import portable_execution

    monkeypatch.delenv("MAKIMONO_LOG", raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "stdin", type("Stdin", (), {"buffer": io.BytesIO(b"not json")})())
    portable_execution.main([])
    assert json.loads(capsys.readouterr().out)["error"]["code"] == "invalid_input"
    assert list(tmp_path.iterdir()) == []


def _load_script(name):
    spec = importlib.util.spec_from_file_location(f"scripts_{name}", ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_ci_helper_commands_launch_the_makimono_modules(monkeypatch):
    ci_checks = _load_script("ci_checks")
    launched = []
    monkeypatch.setattr(ci_checks._cli_args, "run_command", lambda command, **_: launched.append(tuple(command.argv)))
    assert ci_checks.cmd_docker_logs(compose="compose.yml", use_browser_extra=False) == 0
    assert ci_checks.cmd_stub_build_pages(endpoint="https://example.test/mcp") == 0
    modules = [argv[argv.index("-m") + 1] for argv in launched]
    assert modules == ["makimono.docker_logs", "makimono.docker_logs", "makimono.stub_front", "makimono.makimono_repository_diagnostics"]
    assert [argv[argv.index("-m") + 2] for argv in launched[:2]] == ["capture", "timeline"]


def test_public_resolver_smoke_compiles_the_renamed_resolver(monkeypatch):
    ci_checks = _load_script("ci_checks")
    compiled = []
    real = ci_checks._cli_args.run_command
    monkeypatch.setattr(ci_checks._cli_args, "run_command", lambda command, **kw: compiled.append(command.argv[-1]) or real(command, **kw))
    assert ci_checks.cmd_public_resolver_smoke() == 0
    assert compiled == [str(ROOT / "src" / "makimono" / "github_public_resolver.py")]
    assert Path(compiled[0]).is_file()


def test_the_screenshot_script_reads_the_live_switch_from_makimono_live_wikipedia():
    screenshot = _load_script("wikipedia_article_screenshot")
    assert screenshot.LIVE_ENV == "MAKIMONO_LIVE_WIKIPEDIA"
