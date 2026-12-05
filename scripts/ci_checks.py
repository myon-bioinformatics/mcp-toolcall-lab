"""CI helper commands for mcp-toolcall-lab declarative workflows."""
from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
from mcp_toolcall_lab.vendor_support import load_cli_args

_cli_args = load_cli_args()
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
PIXIV_URL = "http://127.0.0.1:8765/pixiv?title=NARUTO"


def _append_file(env_name: str, text: str) -> None:
    target = os.environ.get(env_name)
    if target:
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(text)


def _python_in_env() -> str:
    venv_py = ROOT / ".venv" / "bin" / "python"
    if venv_py.exists():
        return str(venv_py)
    return sys.executable


def validate_pages_mcp_url(endpoint: str) -> None:
    if endpoint and not endpoint.startswith("https://"):
        print(
            "::error title=Invalid Wikipedia MCP endpoint::"
            "Optional MCP_TOOLCALL_LAB_PAGES_MCP_URL must be HTTPS; leave it empty for direct Wikipedia access",
            file=sys.stderr,
        )
        raise SystemExit(1)


def cmd_public_resolver_smoke() -> int:
    path = ROOT / "src" / "mcp_toolcall_lab" / "github_public_resolver.py"
    _cli_args.run_command(_cli_args.Command([sys.executable, "-m", "py_compile", str(path)]), check=True, capture=False, cwd=ROOT)
    module = _cli_args.load_vendored("github_public_resolver_smoke", path)

    class Response(BytesIO):
        def __init__(self, url: str) -> None:
            super().__init__(b"")
            self.status = 200
            self._url = url
            self.headers: dict[str, str] = {}

        def getcode(self) -> int:
            return self.status

        def geturl(self) -> str:
            return self._url

    success = module.probe_url("https://example.test/x", opener=lambda req, timeout: Response(req.full_url))
    assert success["status"] == "reachable"
    assert success["checked_at"].endswith("+00:00")

    def error_opener(req, timeout):
        raise HTTPError(req.full_url, 404, "missing", {}, None)

    missing = module.probe_url("https://example.test/missing", opener=error_opener)
    assert missing["status"] == "not_found"
    assert missing["resolved_url"] == "https://example.test/missing"
    print(success["checked_at"], missing["status"])
    return 0


def cmd_check_runtime_requirements() -> int:
    with tempfile.NamedTemporaryFile(prefix="runtime-requirements-", suffix=".txt") as tmp:
        _cli_args.run_command(_cli_args.Command([
            "uv", "export", "--locked", "--no-dev", "--no-emit-project",
            "--no-header", "--no-annotate", "--format", "requirements-txt", "-o", tmp.name,
        ]), check=True, capture=False, cwd=ROOT)
        _cli_args.run_command(_cli_args.Command(["diff", "-u", "docker/runtime-requirements.txt", tmp.name]), check=True, capture=False, cwd=ROOT)
    return 0


def cmd_runtime_build(*, name: str, dockerfile: str, target: str, source_sha: str) -> int:
    image = f"mcp-lab-{name}"
    cmd = ["docker", "build", "--pull", "--no-cache", "--file", dockerfile]
    if target:
        cmd.extend(["--target", target])
    cmd.extend([
        "--build-arg", f"SOURCE_SHA={source_sha}",
        "--build-arg", f"BUILD_RUN={os.environ.get('GITHUB_RUN_ID', '')}",
        "--build-arg", f"BUILD_ATTEMPT={os.environ.get('GITHUB_RUN_ATTEMPT', '')}",
        "--tag", image, ".",
    ])
    _cli_args.run_command(_cli_args.Command(cmd), check=True, capture=False, cwd=ROOT)
    out_dir = ROOT / "test-results"
    out_dir.mkdir(parents=True, exist_ok=True)
    inspect_out = _cli_args.run_command(_cli_args.Command(["docker", "image", "inspect", image]), check=True, cwd=ROOT, capture=True).stdout
    (out_dir / "image-inspect.json").write_text(inspect_out, encoding="utf-8")
    return 0


def cmd_runtime_trust(*, name: str, trust_args: str) -> int:
    image = f"mcp-lab-{name}"
    extra = shlex.split(trust_args) if trust_args else []
    _cli_args.run_command(_cli_args.Command([
        "docker", "run", "--rm",
        "--mount", f"type=bind,source={ROOT / 'scripts' / 'check_runtime_trust.py'},target=/check_runtime_trust.py,readonly",
        "--mount", f"type=bind,source={ROOT / 'test-results'},target=/evidence",
        image, "python", "/check_runtime_trust.py", "--live", *extra, "--output", "/evidence/runtime-trust.json",
    ]), check=True, capture=False, cwd=ROOT)
    return 0


def cmd_check_galleria_imports() -> int:
    import fastmcp
    import gradio
    print(gradio.__version__, fastmcp.__version__)
    return 0


def cmd_check_python_exact(*, expected: str) -> int:
    actual = ".".join(map(str, sys.version_info[:3]))
    assert actual == expected, f"{actual} != {expected}: {sys.version}"
    print(sys.version)
    return 0


def cmd_docker_smoke_up(*, compose: str, overlay: str, build_mode: str, clean_stub: bool) -> int:
    results_dir = ROOT / "test-results"
    results_dir.mkdir(parents=True, exist_ok=True)
    if clean_stub:
        for png in results_dir.glob("*.png"):
            png.unlink(missing_ok=True)
        for name in ("evidence.json", "live-evidence.json"):
            (results_dir / name).unlink(missing_ok=True)
    base = ["docker", "compose", "-f", compose]
    if overlay:
        base.extend(shlex.split(overlay))
    if build_mode == "parallel":
        pull_proc = subprocess.Popen([*base, "pull", "--quiet", "--ignore-buildable"], cwd=str(ROOT))
        _cli_args.run_command(_cli_args.Command([*base, "build", "--quiet"]), check=True, capture=False, cwd=ROOT)
        if pull_proc.wait() != 0:
            raise SystemExit(pull_proc.returncode)
        _cli_args.run_command(_cli_args.Command([*base, "up", "-d", "--no-build"]), check=True, capture=False, cwd=ROOT)
    else:
        _cli_args.run_command(_cli_args.Command([*base, "up", "--build", "-d"]), check=True, capture=False, cwd=ROOT)
    return 0


def cmd_wait_health(*, urls: list[str], attempts: int, sleep_seconds: float) -> int:
    for _ in range(attempts):
        all_ok = True
        for url in urls:
            try:
                with urllib.request.urlopen(url, timeout=5) as resp:
                    if resp.status >= 400:
                        all_ok = False
                        break
            except (urllib.error.URLError, OSError):
                all_ok = False
                break
        if all_ok:
            return 0
        time.sleep(sleep_seconds)
    for url in urls:
        _cli_args.run_command(_cli_args.Command(["curl", "-sf", url]), check=True, capture=False, cwd=ROOT)
    return 1


def cmd_docker_logs(*, compose: str, use_browser_extra: bool) -> int:
    prefix = ["uv", "run", "--locked", "--extra", "test", "--extra", "browser-test", "python"] if use_browser_extra else [_python_in_env()]
    env = {} if use_browser_extra else {"PYTHONPATH": str(ROOT / "src")}
    _cli_args.run_command(_cli_args.Command([*prefix, "-m", "mcp_toolcall_lab.docker_logs", "capture", "--compose", compose, "--out", "test-results/docker-logs"]), check=True, capture=False, cwd=ROOT, env=_cli_args.build_env(env))
    _cli_args.run_command(_cli_args.Command([*prefix, "-m", "mcp_toolcall_lab.docker_logs", "timeline", "--dir", "test-results", "--out", "test-results/timeline.jsonl"]), check=True, capture=False, cwd=ROOT, env=_cli_args.build_env(env))
    return 0


def cmd_docker_dump_logs(*, compose_dir: str, services: list[str]) -> int:
    cwd = ROOT / compose_dir
    groups = [("compose ps", ["docker", "compose", "ps", "-a"])]
    groups.extend((svc, ["docker", "compose", "logs", "--no-color", svc]) for svc in services)
    for title, cmd in groups:
        print(f"::group::{title}", flush=True)
        _cli_args.run_command(_cli_args.Command(cmd), capture=False, cwd=cwd, check=False)
        print("::endgroup::", flush=True)
    return 0


def cmd_docker_smoke_down(*, compose: str, overlay: str) -> int:
    cmd = ["docker", "compose", "-f", compose]
    if overlay:
        cmd.extend(shlex.split(overlay))
    cmd.extend(["down", "-v"])
    _cli_args.run_command(_cli_args.Command(cmd), check=True, capture=False, cwd=ROOT)
    return 0


def cmd_verify_pages_outputs() -> int:
    required = [
        ROOT / "site" / "tools" / "index.html",
        ROOT / "site" / "tools" / "repository-diagnostics.json",
        ROOT / "site" / "lab" / "execution" / "index.html",
    ]
    missing = [str(p.relative_to(ROOT)) for p in required if not p.is_file() or p.stat().st_size == 0]
    if missing:
        raise SystemExit(f"missing or empty pages outputs: {missing}")
    return 0


def cmd_stub_build_pages(*, endpoint: str) -> int:
    validate_pages_mcp_url(endpoint)
    py = _python_in_env()
    env = {"PYTHONPATH": str(ROOT / "src")}
    _cli_args.run_command(_cli_args.Command([
        py, "-m", "mcp_toolcall_lab.stub_front", "pages", "--out", "_site",
        "--last-run", "test-results/last-run.json", "--observations", "test-results/antipatterns.jsonl",
    ]), check=True, capture=False, cwd=ROOT, env=_cli_args.build_env(env))
    _cli_args.run_command(_cli_args.Command([py, "-m", "mcp_toolcall_lab.mcp_toolcall_lab_repository_diagnostics", "_site"]), check=True, capture=False, cwd=ROOT, env=_cli_args.build_env(env))
    return 0


def _check_png_magic(path: Path) -> None:
    if not path.is_file() or path.stat().st_size == 0:
        raise SystemExit(f"missing or empty screenshot: {path}")
    if path.read_bytes()[:8] != PNG_MAGIC:
        raise SystemExit(f"invalid PNG header in {path}")


def cmd_stub_capture_static() -> int:
    results = ROOT / "test-results"
    results.mkdir(parents=True, exist_ok=True)
    log_handle = open(results / "pages-http.log", "w", encoding="utf-8")
    server = subprocess.Popen(
        [_python_in_env(), "-m", "http.server", "4173", "--directory", "_site"],
        cwd=str(ROOT), stdout=log_handle, stderr=subprocess.STDOUT,
    )
    try:
        cmd_wait_health(urls=["http://127.0.0.1:4173/"], attempts=20, sleep_seconds=1.0)
        _cli_args.run_command(_cli_args.Command(["npx", "--yes", "playwright@1.64.1", "install", "--with-deps", "--only-shell", "chromium", "webkit"]), check=True, capture=False, cwd=ROOT)
        _cli_args.run_command(_cli_args.Command(["npx", "--yes", "playwright@1.64.1", "screenshot", "--browser=chromium", "--device=Desktop Chrome",
              "--full-page", "http://127.0.0.1:4173/#pixiv", "test-results/pixiv-pages-desktop.png"]), check=True, capture=False, cwd=ROOT)
        _cli_args.run_command(_cli_args.Command(["npx", "--yes", "playwright@1.64.1", "screenshot", "--browser=chromium", "--device=Desktop Chrome",
              "--full-page", "http://127.0.0.1:4173/#diagnostics", "test-results/repository-diagnostics-desktop.png"]), check=True, capture=False, cwd=ROOT)
        with open(results / "pixiv-pages-webkit.log", "w", encoding="utf-8") as wlog:
            proc = subprocess.run([
                "npx", "--yes", "playwright@1.64.1", "screenshot", "--browser=webkit", "--device=iPhone 13",
                "--full-page", "http://127.0.0.1:4173/#pixiv", "test-results/pixiv-pages-mobile.png",
            ], cwd=str(ROOT), stdout=wlog, stderr=subprocess.STDOUT)
        log_text = (results / "pixiv-pages-webkit.log").read_text(encoding="utf-8", errors="replace")
        sys.stdout.write(log_text)
        print(f"static WebKit exit status: {proc.returncode}")
        _check_png_magic(results / "pixiv-pages-mobile.png")
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
        log_handle.close()
    return 0


def _classify_pixiv(curl_status: int, http_status: str, stage: str, upstream: str) -> str:
    if curl_status != 0:
        return "stub-unreachable"
    if http_status == "200":
        return "ok"
    if http_status == "503":
        return f"upstream-rate-limited-{upstream or 'unknown'}"
    if http_status == "502" and stage == "upstream_http":
        return f"upstream-http-{upstream or 'unknown'}"
    if http_status == "502":
        return "upstream-network"
    if http_status == "500":
        return f"stub-internal-{stage or 'internal'}"
    if http_status == "400":
        return "bad-request"
    return f"unexpected-http-{http_status or 'none'}"


def _header_value(headers_text: str, name: str) -> str:
    prefix = f"{name.lower()}:"
    value = ""
    for line in headers_text.splitlines():
        if line.lower().startswith(prefix):
            value = line.split(":", 1)[1].strip()
    return value


def _fail_live(reason: str, message: str, *, curl_status: int, http_status: str, stage: str, upstream: str) -> None:
    print(f"::error title=Pixiv live: {reason}::{message}", file=sys.stderr)
    _append_file(
        "GITHUB_STEP_SUMMARY",
        "### Pixiv live: failed\n"
        f"- classification: {reason}\n"
        f"- curl: {curl_status}\n"
        f"- HTTP: {http_status or 'none'}\n"
        f"- stage: {stage or 'none'}\n"
        f"- upstream: {upstream or 'none'}\n",
    )
    _cli_args.run_command(_cli_args.Command(["docker", "compose", "-f", "docker/stub-pages/docker-compose.yml", "logs", "--tail=200", "stub-front"]), capture=False,
         cwd=ROOT, check=False)
    raise SystemExit(1)


def cmd_stub_pixiv_live() -> int:
    results = ROOT / "test-results"
    results.mkdir(parents=True, exist_ok=True)
    headers_path = results / "pixiv-live.headers"
    html_path = results / "pixiv-live.html"
    time.sleep(3)
    classification = ""
    curl_status = 0
    http_status = ""
    stage = ""
    upstream = ""
    cache = ""
    for attempt in (1, 2, 3):
        print(f"Pixiv live fetch attempt {attempt}/3: {PIXIV_URL}")
        proc = _cli_args.run_command(_cli_args.Command([
            "curl", "--silent", "--show-error", "--max-time", "30",
            "--dump-header", str(headers_path), "--output", str(html_path),
            "--write-out", "%{http_code}", PIXIV_URL,
        ]), cwd=ROOT, check=False, capture=True)
        curl_status = proc.returncode
        http_status = (proc.stdout or "").strip()
        headers_text = headers_path.read_text(encoding="utf-8", errors="replace") if headers_path.is_file() else ""
        stage = _header_value(headers_text, "X-Pixiv-Stage")
        upstream = _header_value(headers_text, "X-Pixiv-Upstream-Status")
        cache = _header_value(headers_text, "X-Pixiv-Cache")
        classification = _classify_pixiv(curl_status, http_status, stage, upstream)
        print(f"curl exit status: {curl_status}; HTTP status: {http_status}; stage: {stage or 'none'}; upstream: {upstream or 'none'}")
        print(f"classification: {classification}")
        logs_proc = _cli_args.run_command(_cli_args.Command([
            "docker", "compose", "-f", "docker/stub-pages/docker-compose.yml",
            "logs", "--tail=200", "stub-front",
        ]), cwd=ROOT, check=False, capture=True)
        for line in [ln for ln in (logs_proc.stdout or "").splitlines() if "pixiv request" in ln][-3:]:
            print(line)
        html_text = html_path.read_text(encoding="utf-8", errors="replace") if html_path.is_file() else ""
        if classification in ("ok", "upstream-http-403"):
            break
        if classification in ("stub-unreachable", "upstream-network") or classification.startswith("upstream-rate-limited-"):
            if attempt < 3:
                time.sleep(attempt * 3)
                continue
        break

    html_text = html_path.read_text(encoding="utf-8", errors="replace") if html_path.is_file() else ""
    print("--- pixiv-live.html (first 120 lines) ---")
    for line in html_text.splitlines()[:120]:
        print(line)
    print()

    if classification in ("upstream-http-403", "upstream-rate-limited-429"):
        detail = f"curl={curl_status} HTTP={http_status or 'none'} stage={stage or 'none'} upstream={upstream or 'none'}"
        print(f"::warning title=Pixiv live skipped: {classification}::{detail}")
        _append_file(
            "GITHUB_STEP_SUMMARY",
            f"### Pixiv live: skipped\n- classification: {classification}\n- {detail}\n",
        )
        _append_file("GITHUB_OUTPUT", "live=skipped\n")
        return 0

    if classification != "ok":
        _fail_live(classification, "live Pixiv fetch did not succeed",
                   curl_status=curl_status, http_status=http_status, stage=stage, upstream=upstream)
    if 'data-testid="pixiv-result"' not in html_text:
        _fail_live("result-marker-missing", "missing pixiv-result marker",
                   curl_status=curl_status, http_status=http_status, stage=stage, upstream=upstream)
    if "https://dic.pixiv.net/a/NARUTO" not in html_text:
        _fail_live("source-url-missing", "missing expected Pixiv source URL",
                   curl_status=curl_status, http_status=http_status, stage=stage, upstream=upstream)

    _append_file(
        "GITHUB_STEP_SUMMARY",
        f"### Pixiv live: ok\n- classification: ok\n- cache: {cache or 'unknown'}\n",
    )
    _append_file("GITHUB_OUTPUT", "live=ok\n")
    return 0


def cmd_stub_capture_live() -> int:
    results = ROOT / "test-results"
    results.mkdir(parents=True, exist_ok=True)
    _cli_args.run_command(_cli_args.Command(["npx", "--yes", "playwright@1.64.1", "screenshot", "--browser=chromium", "--device=Desktop Chrome",
          "--full-page", PIXIV_URL, "test-results/pixiv-live-desktop.png"]), check=True, capture=False, cwd=ROOT)
    with open(results / "pixiv-live-webkit.log", "w", encoding="utf-8") as wlog:
        proc = subprocess.run([
            "npx", "--yes", "playwright@1.64.1", "screenshot", "--browser=webkit", "--device=iPhone 13",
            "--full-page", PIXIV_URL, "test-results/pixiv-live-mobile.png",
        ], cwd=str(ROOT), stdout=wlog, stderr=subprocess.STDOUT)
    sys.stdout.write((results / "pixiv-live-webkit.log").read_text(encoding="utf-8", errors="replace"))
    print(f"live WebKit exit status: {proc.returncode}")
    _check_png_magic(results / "pixiv-live-mobile.png")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("public-resolver-smoke", help="Compile and exercise the standalone public resolver without dependencies.")
    sub.add_parser("check-runtime-requirements", help="Diff uv export output against docker/runtime-requirements.txt.")

    rb = sub.add_parser("runtime-build", help="Build pinned Docker runtime image and capture inspect output.")
    rb.add_argument("--name", required=True, help="Matrix image suffix.")
    rb.add_argument("--dockerfile", required=True, help="Dockerfile path.")
    rb.add_argument("--target", default="", help="Optional Dockerfile target.")
    rb.add_argument("--source-sha", required=True, help="Commit SHA build argument.")

    rt = sub.add_parser("runtime-trust", help="Verify container runtime trust inside built Docker image.")
    rt.add_argument("--name", required=True, help="Matrix image suffix.")
    rt.add_argument("--trust-args", default="", help="Extra arguments for check_runtime_trust.py.")

    sub.add_parser("check-galleria-imports", help="Import gradio and fastmcp and print versions.")

    cp = sub.add_parser("check-python-exact", help="Assert exact Python major.minor.patch.")
    cp.add_argument("--expected", required=True, help="Expected X.Y.Z version.")

    du = sub.add_parser("docker-smoke-up", help="Start Docker compose stack for smoke tests.")
    du.add_argument("--compose", required=True, help="Path to docker-compose.yml.")
    du.add_argument("--overlay", default="", help="Optional overlay flags.")
    du.add_argument("--build-mode", choices=("parallel", "up-build"), default="parallel", help="Build strategy.")
    du.add_argument("--clean-stub", action="store_true", help="Remove stale stub-pages PNG/evidence artifacts.")

    wh = sub.add_parser("wait-health", help="Poll one or more health URLs until HTTP <400.")
    wh.add_argument("--url", action="append", required=True, dest="urls", help="Health URL to check.")
    wh.add_argument("--attempts", type=int, default=60, help="Maximum polling attempts.")
    wh.add_argument("--sleep", type=float, default=2.0, help="Seconds between attempts.")

    dl = sub.add_parser("docker-logs", help="Capture Docker logs and timeline.")
    dl.add_argument("--compose", required=True, help="Path to docker-compose.yml.")
    dl.add_argument("--browser-extra", action="store_true", help="Run via uv --extra test --extra browser-test.")

    ddl = sub.add_parser("docker-dump-logs", help="Print docker compose ps and service logs.")
    ddl.add_argument("--compose-dir", required=True, help="Directory holding docker-compose.yml.")
    ddl.add_argument("--service", action="append", required=True, dest="services", help="Service name.")

    dd = sub.add_parser("docker-smoke-down", help="Tear down Docker compose stack with volumes.")
    dd.add_argument("--compose", required=True, help="Path to docker-compose.yml.")
    dd.add_argument("--overlay", default="", help="Optional overlay flags.")

    sub.add_parser("verify-pages-outputs", help="Ensure generated Pages files exist and are non-empty.")

    sb = sub.add_parser("stub-build-pages", help="Validate MCP endpoint URL and build _site pages.")
    sb.add_argument("--endpoint", default=os.environ.get("MCP_TOOLCALL_LAB_PAGES_MCP_URL", ""), help="Optional HTTPS MCP URL.")

    sub.add_parser("stub-capture-static", help="Capture static stub Pages screenshots in Chromium and WebKit.")
    sub.add_parser("stub-pixiv-live", help="Probe live Pixiv proxy endpoint with strict classification.")
    sub.add_parser("stub-capture-live", help="Capture live Pixiv screenshots in Chromium and WebKit.")

    args = parser.parse_args(argv)
    if args.command == "public-resolver-smoke":
        return cmd_public_resolver_smoke()
    if args.command == "check-runtime-requirements":
        return cmd_check_runtime_requirements()
    if args.command == "runtime-build":
        return cmd_runtime_build(name=args.name, dockerfile=args.dockerfile, target=args.target, source_sha=args.source_sha)
    if args.command == "runtime-trust":
        return cmd_runtime_trust(name=args.name, trust_args=args.trust_args)
    if args.command == "check-galleria-imports":
        return cmd_check_galleria_imports()
    if args.command == "check-python-exact":
        return cmd_check_python_exact(expected=args.expected)
    if args.command == "docker-smoke-up":
        return cmd_docker_smoke_up(compose=args.compose, overlay=args.overlay, build_mode=args.build_mode, clean_stub=args.clean_stub)
    if args.command == "wait-health":
        return cmd_wait_health(urls=args.urls, attempts=args.attempts, sleep_seconds=args.sleep)
    if args.command == "docker-logs":
        return cmd_docker_logs(compose=args.compose, use_browser_extra=args.browser_extra)
    if args.command == "docker-dump-logs":
        return cmd_docker_dump_logs(compose_dir=args.compose_dir, services=args.services)
    if args.command == "docker-smoke-down":
        return cmd_docker_smoke_down(compose=args.compose, overlay=args.overlay)
    if args.command == "verify-pages-outputs":
        return cmd_verify_pages_outputs()
    if args.command == "stub-build-pages":
        return cmd_stub_build_pages(endpoint=args.endpoint)
    if args.command == "stub-capture-static":
        return cmd_stub_capture_static()
    if args.command == "stub-pixiv-live":
        return cmd_stub_pixiv_live()
    if args.command == "stub-capture-live":
        return cmd_stub_capture_live()
    raise SystemExit(2)


if __name__ == "__main__":
    raise SystemExit(main())
