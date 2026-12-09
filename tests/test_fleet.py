"""Fleet contracts through the parent's shared checks (vendor/fleet_check.py): the vendor lock, parent pins,
vendor wiring in CI and the dependency profiles of the small CI lanes."""
from __future__ import annotations
import importlib.util
import sys
from pathlib import Path
import unittest

import json, re, tomllib
from importlib.metadata import entry_points

import pytest
import yaml


from makimonolib.vendor_support import load_cli_args


fleet = load_cli_args().load_vendored("makimono_fleet_check", Path(__file__).resolve().parents[1] / "vendor/fleet_check.py")

ROOT = fleet.repo_root(__file__)
PARENT_WORKFLOW_PIN = "main"  # 🔁 own sources follow main (2026-11-28)
ACCEPTED = {"vendor/fleet_check.py"}  # 🔁 locked destinations; they follow main


# ═══ · vendor lock and parent pins (fleet_check) ════════════════════════════════════════════════════════════

def test_vendor_lock_matches_checked_in_bytes() -> None:
    # Every row, parent tools included: full-SHA ref == commit, blob_sha and sha256 of the placed bytes.
    assert set(json.loads((ROOT / "vendor.lock.json").read_text(encoding="utf-8"))) == {"schema", "files"}
    rows = fleet.check_lock(ROOT)
    assert (rows["vendor/fleet_check.py"]["repository"], rows["vendor/fleet_check.py"]["source"]) == (fleet.PARENT, "tools/fleet_check.py")


def test_parent_workflow_references_use_reviewed_rollout_commit():
    # Local rollout contract; adopted vendor locks are deliberately independent.
    pins = fleet.parent_refs(ROOT, skip=(".vendor-sync-tools",))
    assert pins, "shared parent references must remain observable"
    assert set(pins) == {PARENT_WORKFLOW_PIN}, pins


def test_pysaiyanweboo_is_one_pin_and_not_vendored():
    """📦 The pages group and the test extra pin the same PySaiyanWeBoo commit; no vendored copy drifts beside them."""
    import tomllib

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    pins = [d for d in project["project"]["optional-dependencies"]["test"] if d.startswith("pysaiyanweboo @")]
    assert pins == project["dependency-groups"]["pages"], pins


# ═══ · retired vendor refs ════════════════════════════════════════════════════════════
# Retired upstream source paths must not remain in the vendor lock.

def test_ironmate_sources_are_not_locked_anymore():
    entries = json.loads((ROOT / "vendor.lock.json").read_text(encoding="utf-8"))["files"]
    ironmate = [e for e in entries if e["repository"] == "myon-bioinformatics/Ironmate"]
    assert ironmate == []


# ═══ · vendor automation ════════════════════════════════════════════════════════════
# Regression checks for vendor.lock.json CI wiring.

WORKFLOW = ROOT / ".github/workflows/ci.yml"
VENDOR_SYNC_PIN = "main"  # 🔁 own sources follow main (2026-11-28)


def _workflow():
    return yaml.load(WORKFLOW.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def test_vendor_lock_lists_expected_sources():
    lock = json.loads((ROOT / "vendor.lock.json").read_text(encoding="utf-8"))
    expected = {
        ("myon-bioinformatics/ascii_artist", "ascii_artist.py", "vendor/ascii_artist.py"),
        ("myon-bioinformatics/myon-bioinformatics", "tools/gh_ops.py", "vendor/gh_ops.py"),
        ("myon-bioinformatics/myon-bioinformatics", "tools/vendor_fleet_plan.py", "vendor/vendor_fleet_plan.py"),
        ("myon-bioinformatics/markdown", "markdown.py", "vendor/markdown.py"),
        ("myon-bioinformatics/ascii_artist", "LICENSE", "vendor/ascii_artist-LICENSE"),
        ("myon-bioinformatics/markdown", "LICENSE", "vendor/markdown-LICENSE"),
        ("myon-bioinformatics/myon-bioinformatics", "LICENSE", "vendor/myon-bioinformatics-LICENSE"),
        ("myon-bioinformatics/gh_identity", "gh_identity.py", "vendor/gh_identity.py"),
        ("myon-bioinformatics/gh_identity", "LICENSE", "vendor/gh_identity-LICENSE"),
        (fleet.PARENT, "tools/fleet_check.py", "vendor/fleet_check.py"),
        (fleet.PARENT, "templates/agents/MAKIMONO.md", "AGENTS.md"),
        ("myon-bioinformatics/cli_args", "cli_args.py", "vendor/cli_args.py"),
        ("myon-bioinformatics/cli_args", "LICENSE", "vendor/cli_args-LICENSE"),
        ("myon-bioinformatics/TalkCompress", "shared/llama_tokenizer.py", "makimonolib/_llama_tokenizer.py"),
        ("myon-bioinformatics/TalkCompress", "LICENSE", "makimonolib/_llama_tokenizer-LICENSE"),
        ("myon-bioinformatics/CaChereCyCle", "cacherecycle.py", "makimonolib/_cacherecycle.py"),
        ("myon-bioinformatics/CaChereCyCle", "LICENSE", "makimonolib/_cacherecycle-LICENSE"),
        ("myon-bioinformatics/SakAnalytics", "sakalib/team_season.sql", "tests/fixtures/team_season.sql"),
        ("myon-bioinformatics/SakAnalytics", "LICENSE", "vendor/SakAnalytics-LICENSE"),
        ("myon-bioinformatics/PySaiyanWeBoo", "tests/fixtures/source/ditto.json", "fixtures/pokeapi/ditto.json"),
        ("myon-bioinformatics/PySaiyanWeBoo", "tests/fixtures/source/pokeapi.spec.json", "fixtures/pokeapi/pokeapi.spec.json"),
        (fleet.PARENT, "tests/fixtures/lean/lean-toolchain", "formal/lean-toolchain"),
    }
    actual = {(e["repository"], e["source"], e["destination"]) for e in lock["files"]}
    assert actual == expected


def test_ci_verifies_vendor_lock_without_auto_update_jobs():
    ci = _workflow()
    assert {"push", "pull_request"} <= set(ci["on"])
    assert "workflow_dispatch" not in ci["on"]
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "vendor_sync.py promote" not in text
    assert "vendor_sync.py update" not in text
    assert "sync_vendor_provenance" not in text
    assert "resolve-vendor" not in text
    assert "test-locked" not in text

    vendor_job = ci["jobs"]["vendor-locked"]
    test_job = ci["jobs"]["test"]
    assert vendor_job["permissions"] == test_job["permissions"] == {"contents": "read"}
    assert "continue-on-error" not in vendor_job
    assert test_job["needs"] == ["changes", "vendor-locked"]

    # Classify the two acquisitions by their purpose and exact checkout path.
    checkouts = [
        step["with"]
        for job in (vendor_job, test_job)
        for step in job["steps"]
        if step.get("with", {}).get("repository") == fleet.PARENT
    ]
    assert [(row["path"], row["ref"]) for row in checkouts] == [
        (".vendor-sync-tools", VENDOR_SYNC_PIN), (".js-adopt-provider", VENDOR_SYNC_PIN),
    ]
    assert checkouts[1]["sparse-checkout"].splitlines() == [
        "tools/js_adopt.py", "tools/repo_cli.py", "vendor/cli_args.py",
    ]
    assert checkouts[1]["persist-credentials"] == "false"

    vendor_commands = [step.get("run", "") for step in vendor_job["steps"]]
    assert not any("vendor_sync.py check" in command for command in vendor_commands)
    assert [command for command in vendor_commands if "vendor_sync.py recreate" in command] == [
        "python -S .vendor-sync-tools/tools/vendor_sync.py recreate --manifest vendor.lock.json"
    ]
    assert not any("vendor_sync.py" in step.get("run", "") for step in test_job["steps"])
    assert any(
        step.get("run") == "uv run --locked --extra test ${{ matrix.python-version == '3.15' && '--extra browser-test' || '' }} pytest -q --junitxml=reports/pytest.xml"
        for step in test_job["steps"]
    )


@pytest.mark.parametrize("path", ["scripts/sync_vendor_provenance.py"])
def test_removed_local_vendor_provenance_helpers(path):
    assert not (ROOT / path).is_file()


# ═══ · vendor staging ════════════════════════════════════════════════════════════
# Vendor evidence staging was removed when vendor.lock.json became the sole record.

def test_workflows_no_longer_invoke_vendor_stage():
    for workflow in (ROOT / ".github/workflows").glob("*.yml"):
        text = workflow.read_text(encoding="utf-8")
        assert "Stage canonical vendor evidence" not in text
        assert "vendor_stage.py" not in text
        assert "vendor-promotion.json" not in text


# ═══ · stdlib-only lane profile ════════════════════════════════════════════════════════════
# Keep stdlib-only CI lanes small without dropping their existing plugins.

def test_archive_group_keeps_runner_and_existing_plugins() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    group = project["dependency-groups"]["ci-stdlib"]
    names = {re.split(r"[<>=!~;\[]", requirement, maxsplit=1)[0] for requirement in group}
    assert names == {"pytest", "pytest-asyncio", "anyio", "platformdirs"}
    assert "ci-stdlib" not in project["tool"]["uv"].get("default-groups", ["dev"])
    # The archive never installs the server; the full test extra explicitly opts in.
    assert project["project"]["dependencies"] == []
    extras = project["project"]["optional-dependencies"]
    assert extras["mcp"] == ["fastmcp>=4.1.3", "mcp>=2.3.0", "pydantic>=2.14.1"]
    assert "makimono[mcp]" in extras["test"]


def test_existing_pytest_plugins_are_available() -> None:
    plugins = {entry.value for entry in entry_points(group="pytest11")}
    assert {"pytest_asyncio.plugin", "anyio.pytest_plugin", "platformdirs.pytest_plugin"} <= plugins


def test_archive_workflow_selects_only_group_without_shadowing_source() -> None:
    workflow = (ROOT / ".github/workflows/jsonl-archive.yml").read_text(encoding="utf-8")
    assert "uv run --locked --only-group ci-stdlib --exact pytest -q tests/test_jsonl_log_archive.py" in workflow
    assert "PYTHONPATH: ." in workflow
    assert "uv run --no-project python -S makimonolib/jsonl_log_archive.py --help" in workflow
    assert "PYTEST_DISABLE_PLUGIN_AUTOLOAD" not in workflow
    # Both PR and main-push path filters must exercise future group/lock changes.
    for path in ("pyproject.toml", "uv.lock", "tests/test_fleet.py"):
        assert workflow.count(f"      - {path}\n") == 2


def test_main_ci_reuses_the_chat_contract_without_a_separate_runner() -> None:
    workflows = ROOT / ".github/workflows"
    workflow = (workflows / "ci.yml").read_text(encoding="utf-8")
    test = workflow.split("\n  test:\n", 1)[1].split("\n  actionlint:\n", 1)[0]
    assert test.count("uses: denoland/setup-deno@") == 1
    assert "run: uv run --locked --extra test ${{ matrix.python-version == '3.15' && '--extra browser-test' || '' }} pytest -q --junitxml=reports/pytest.xml" in test
    for command in ("deno check deploy/wikipedia-mcp/main.ts",
                    "deno test --allow-env --allow-read deploy/wikipedia-mcp",
                    "deno check deploy/chat-stub/main.ts deploy/chat-stub/test_main.ts",
                    "deno test --allow-read deploy/chat-stub/test_main.ts"):
        assert test.count(
            "if: ${{ !cancelled() && steps.deno.outcome == 'success' && matrix.python-version == '3.12.15' }}\n"
            f"        run: {command}\n"
        ) == 1
    assert "pull_request:\n  push:\n    branches: [main]" in workflow
    assert "uses: myon-bioinformatics/myon-bioinformatics/.github/workflows/reusable-change-detection.yml@main" in workflow


# ═══ · screenshot lane profile ════════════════════════════════════════════════════════════
# The screenshot job keeps its real browser while omitting unrelated servers.

def test_screenshot_group_is_optional_and_reuses_locked_browser():
    project = tomllib.loads((ROOT / 'pyproject.toml').read_text(encoding="utf-8"))
    group = project['dependency-groups']['ci-wiki-screenshot']
    assert group == project['project']['optional-dependencies']['browser-test']
    assert group == ['playwright>=1.64.1']
    defaults = project['tool']['uv'].get('default-groups', ['dev'])
    assert isinstance(defaults, list)
    assert all(isinstance(group, str) for group in defaults)
    assert 'ci-wiki-screenshot' not in defaults
    lock = tomllib.loads((ROOT / 'uv.lock').read_text(encoding="utf-8"))
    package = next(p for p in lock['package'] if p['name'] == 'makimono')
    assert package['dev-dependencies']['ci-wiki-screenshot'] == [{'name': 'playwright'}]
    assert not package.get('dependencies')
    mcp_names = {item['name'] for item in package['optional-dependencies']['mcp']}
    assert mcp_names == {'fastmcp', 'mcp', 'pydantic'}
    assert mcp_names <= {item['name'] for item in package['optional-dependencies']['test']}


def test_all_screenshot_commands_use_the_same_exact_group():
    workflow = (ROOT / '.github/workflows/wikipedia-article-screenshot.yml').read_text(encoding="utf-8")
    prefix = 'uv run --locked --only-group ci-wiki-screenshot --exact '
    commands = [line.strip().removeprefix('run: ') for line in workflow.splitlines()
                if line.strip().startswith('run: ')]
    jobs = yaml.safe_load(workflow)['jobs']
    assert len(jobs) == 1
    setup = [step for step in next(iter(jobs.values()))['steps']
             if step.get('uses', '').startswith(
                 f'{fleet.PARENT}/.github/actions/setup-chromium@')]
    assert len(setup) == 1
    assert setup[0]['with']['cli'] == prefix + 'playwright'
    assert setup[0]['with'].get('profile', 'shell') == 'shell'
    assert commands == [
        prefix + 'python scripts/wikipedia_article_screenshot.py --out test-results/wiki-screenshots',
    ]
    assert "workflow_dispatch" not in workflow and "--live" not in workflow
    assert 'MAKIMONO_WIKIPEDIA_FIXTURE: ${{ github.workspace }}/fixtures/wikipedia/exampleville_extract.json' in workflow
    assert 'MAKIMONO_LIVE_WIKIPEDIA' not in workflow
    assert 'if: always()' in workflow
    assert 'if-no-files-found: error' in workflow
    for path in ['pyproject.toml', 'uv.lock', 'tests/test_fleet.py']:
        assert f'      - "{path}"' in workflow
    # The script supplies the same source tree without installing the server package.
    script = (ROOT / 'scripts/wikipedia_article_screenshot.py').read_text(encoding="utf-8")
    assert 'sys.path.insert(0, str(ROOT))' in script
    assert '"--full-page"' in script
    assert 'wiki-title-entered.png' in script and 'wiki-heading-selected.png' in script


# 🧰 Scripts: 📝 each one describes itself and ⌨️ one that reads sys.argv declares its arguments (argparse /
# cli_args). Read with ast, never run; the portfolio's script catalog reads the same facts.

class ScriptsDescribeThemselves(unittest.TestCase):
    def test_every_script_has_a_description_and_declared_arguments(self):
        fleet.check_scripts(fleet.repo_root(__file__))

    def test_no_top_level_vendor_package_imports(self):
        # 📦 vendored modules load by path under a repo-unique name (cli_args README: Loading a vendored copy)
        self.assertEqual(fleet.check_no_vendor_package_imports(ROOT), [])

    def test_pull_request_ci_stays_quick(self):
        # ⏱ push limited to branches, superseded PR runs cancelled, every job timed (fleet_check.check_ci)
        fleet.check_ci(fleet.repo_root(__file__))
