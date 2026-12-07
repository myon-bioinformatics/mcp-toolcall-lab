"""Prepare selected model bytes; CCCC owns stream integrity."""
from __future__ import annotations

import re
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from ._cacherecycle import IntegrityError, verify_stream


def verify_model_file(path: Path, *, sha256: str, size: int | None = None) -> dict:
    """Recheck local bytes using the canonical CCCC streaming verifier."""
    with Path(path).open("rb") as stream:
        return verify_stream(stream, sha256=sha256, size=size)


def prepare_model_file(url: str, dest: Path, *, sha256: str | None,
                       size: int | None = None, max_bytes: int | None = None,
                       timeout: float = 120, retries: int = 4,
                       allow_unverified: bool = False) -> dict:
    """Stage and verify before publication; recheck pinned cache hits.

    Reject corrupt cache hits without silently downloading replacements.
    The caller owns the cache directory and serializes writes to each destination.
    Unpinned exploration requires opt-in and is never reported verified.
    """
    if sha256 is None and not allow_unverified:
        raise ValueError("a pinned SHA-256 is required")
    if sha256 is not None and (not isinstance(sha256, str) or
                               re.fullmatch(r"[0-9a-f]{64}", sha256) is None):
        raise ValueError("expected SHA-256 must be 64 lowercase hexadecimal characters")
    for name, value in (("size", size), ("max_bytes", max_bytes)):
        if value is not None and (type(value) is not int or value < 0):
            raise ValueError(f"{name} must be a nonnegative integer")
    if size is not None and max_bytes is not None and size > max_bytes:
        raise ValueError("size exceeds max_bytes")
    if type(retries) is not int or retries < 1 or timeout <= 0:
        raise ValueError("positive retries and timeout required")
    dest = Path(dest)
    if dest.is_symlink() or (dest.exists() and not dest.is_file()):
        raise ValueError("model destination must be a regular file")
    if sha256 is not None and dest.is_file():
        with dest.open("rb") as stream:
            receipt = verify_stream(stream, sha256=sha256, size=size, max_bytes=max_bytes)
        return {**receipt, "cache_hit": True, "sha256_verified_against_pin": True}
    dest.parent.mkdir(parents=True, exist_ok=True)
    last_error = None
    for _ in range(retries):
        part = None
        try:
            with tempfile.NamedTemporaryFile(dir=dest.parent, prefix=dest.name + ".",
                                             suffix=".part", delete=False) as stage:
                part = Path(stage.name)
                with urllib.request.urlopen(urllib.request.Request(url), timeout=timeout) as response:
                    receipt = verify_stream(response, sha256=sha256, size=size,
                                            destination=stage, max_bytes=max_bytes)
            part.replace(dest)
            return {**receipt, "cache_hit": False,
                    "sha256_verified_against_pin": sha256 is not None}
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
        finally:
            if part is not None:
                part.unlink(missing_ok=True)
    raise RuntimeError(f"download failed after {retries} attempts: {last_error}") from last_error
