"""Portable JSON host: existing Python adapter + shared browser/Node trace core.

No engine download or inference. Requests never choose executables or filesystem
paths; the caller supplies a local adapter path out of band. See portable-execution.md.
"""
from __future__ import annotations

import argparse, hashlib, json, os, subprocess, sys
from pathlib import Path; from typing import Any

from .adapters.engine_adapter import execute_via_adapter, load_adapter_cache
from .mock.common import append_jsonl
from .esm import NodeArgumentError, call_node

CONTRACT = "lab-execution/1"
MAX_REQUEST_BYTES = 2 * 1024 * 1024
NODE_BRIDGE_TIMEOUT = 15
NODE_RECEIPT_MAX_BYTES = 4 * 1024 * 1024
CORE = Path(__file__).with_name("static") / "portable_cli.mjs"


def failure(code: str, message: str, status: str = "unsupported") -> dict[str, Any]:
    return {"schema": CONTRACT, "status": status, "execution_mode": "unsupported", "model_inference_performed": False, "metrics": None, "confidence": None, "error": {"code": code, "message": message}}


def canonical_request(request: dict[str, Any]) -> str:
    return json.dumps(request, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def request_sha256(request: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_request(request).encode("utf-8")).hexdigest()


def execute(request: Any, *, adapter_path: str | Path | None = None, summary_dir: str | Path | None = None, native_only: bool = False) -> dict[str, Any]:
    if not isinstance(request, dict) or set(request) != {"schema", "operation", "input"} or request.get("schema") != CONTRACT:
        return failure("invalid_input", "Expected schema, operation and input only, with schema lab-execution/1.")
    try:
        encoded = canonical_request(request).encode("utf-8")
    except (TypeError, ValueError, UnicodeError, RecursionError):
        return failure("invalid_input", "Request must be finite JSON with valid Unicode.")
    if len(encoded) > MAX_REQUEST_BYTES:
        return failure("invalid_input", "Request exceeds 2 MiB.")
    operation = request["operation"]
    if summary_dir is not None and (operation != "source_selection" or adapter_path is not None):
        return failure("invalid_input", "--summary-dir requires only source_selection, without --adapter.")
    if operation in ("trace_summary", "source_selection"):
        if native_only:
            return failure("runtime_unavailable", "Python native-only mode does not duplicate the JavaScript analyzers.")
        options = {"nativeOnly": True}
        if summary_dir is not None:
            directory = str(summary_dir)
            if not directory or directory.startswith("--"):
                return failure("invalid_input", "Expected a local summary directory.")
            options["summaryDir"] = directory
        try:
            # Keep the request's 2 MiB budget separate from the ESM argument
            # array framing and the trusted host options.
            overhead = len(canonical_request(options).encode("utf-8")) + 3
            result = call_node(CORE, "execute", [request, options],
                               max_input_bytes=MAX_REQUEST_BYTES + overhead,
                               timeout=NODE_BRIDGE_TIMEOUT, max_output_bytes=NODE_RECEIPT_MAX_BYTES)
            if not isinstance(result, dict) or result.get("schema") not in ({CONTRACT, "lab-summary-receipt/1"} if summary_dir is not None else {CONTRACT}):
                return failure("bridge_failed", "Invalid Node receipt.")
            return result
        except NodeArgumentError:
            return failure("invalid_input", "Request must be safely representable as JSON arguments.")
        except (OSError, subprocess.SubprocessError, ValueError, RuntimeError, TypeError):
            return failure("bridge_failed", "Node log-analysis process failed or exceeded its 15-second / 4-MiB output limits.")
    if operation != "adapter_lookup":
        return failure("invalid_input", "Unknown operation; no execution was performed.")
    data = request["input"]
    if not isinstance(data, dict) or set(data) != {"selector"} or not isinstance(data["selector"], dict):
        return failure("invalid_input", "adapter_lookup requires input.selector.")
    selector = data["selector"]
    if len(selector) > 1 or any(key not in {"query", "position"} or not isinstance(value, str) or not value or len(value.encode("utf-8")) > 4096 for key, value in selector.items()):
        return failure("invalid_input", "Use one nonempty query/position string (max 4096 bytes), or {} for the stored default.")
    if adapter_path is None:
        return failure("adapter_required", "Select a verified local cache with --adapter.")
    try:
        adapter = load_adapter_cache(adapter_path)
        receipt = execute_via_adapter(adapter, selector)
    except (OSError, ValueError, TypeError):
        return failure("invalid_adapter", "Local adapter cache is missing, malformed, or failed integrity verification.")
    result = {
        "schema": CONTRACT, "status": receipt["status"], "execution_mode": receipt["execution_mode"],
        "model_inference_performed": False, "metrics": None, "confidence": None,
        "confidence_reason": "Stored observations are not a calibrated model probability.",
        "adapter_receipt": receipt,
        "provenance": {"request_sha256": request_sha256(request), "adapter_sha256": adapter.sha256, "adapter_id": adapter.adapter_id, "source": "verified_local_adapter", "verification": "Cache checksum verifies content consistency, not producer authenticity."},
    }
    if "error" in receipt:
        result["error"] = receipt["error"]
    return result


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adapter", type=Path)
    parser.add_argument("--summary-dir", type=Path, help="Verify exact local static summary artifacts; no model or network call")
    parser.add_argument("--native-only", action="store_true")
    args = parser.parse_args(argv)
    raw = sys.stdin.buffer.read(MAX_REQUEST_BYTES + 1)
    try:
        if len(raw) > MAX_REQUEST_BYTES:
            raise ValueError("too large")
        request = json.loads(raw.decode("utf-8"))
        result = execute(request, adapter_path=args.adapter, summary_dir=args.summary_dir, native_only=args.native_only)
    except (ValueError, UnicodeError, RecursionError):
        result = failure("invalid_input", "Expected one UTF-8 JSON request no larger than 2 MiB.")
    # Reuse the lab ledger, but do not copy raw user input into it.
    if log := os.environ.get("MAKIMONO_LOG"):
        append_jsonl(log, {"event": "portable/execution", "status": result["status"], "execution_mode": result["execution_mode"], "provenance": result.get("provenance")})
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
