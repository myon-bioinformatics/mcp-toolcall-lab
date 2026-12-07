"""Offline model preparation regressions against the locked CCCC verifier."""
import hashlib
import io

import pytest

from makimonolib import _cacherecycle, model_prepare as models

RAW = b"small model fixture"
SHA = hashlib.sha256(RAW).hexdigest()
URL = "https://example.invalid/model"


def test_verified_download_and_cache_hit(tmp_path, monkeypatch):
    target = tmp_path / "model.onnx"
    calls = []
    class Response(io.BytesIO):
        def read(self, n=-1):
            assert n > 0
            assert not target.exists()
            return super().read(n)
    def fetch(*args, **kwargs):
        calls.append(1)
        return Response(RAW)
    monkeypatch.setattr(models.urllib.request, "urlopen", fetch)
    result = models.prepare_model_file(URL, target, sha256=SHA, size=len(RAW))
    assert result == {"bytes": len(RAW), "sha256": SHA, "cache_hit": False,
                      "sha256_verified_against_pin": True}
    assert target.read_bytes() == RAW
    assert models.prepare_model_file(URL, target, sha256=SHA, size=len(RAW))["cache_hit"]
    assert calls == [1]
    assert list(tmp_path.iterdir()) == [target]
    assert models.verify_stream is _cacherecycle.verify_stream


@pytest.mark.parametrize("raw", [RAW[:-1], RAW + b"!", b"x" * len(RAW)])
def test_invalid_download_never_publishes(tmp_path, monkeypatch, raw):
    target = tmp_path / "model.gguf"
    monkeypatch.setattr(models.urllib.request, "urlopen", lambda *a, **kw: io.BytesIO(raw))
    with pytest.raises(_cacherecycle.IntegrityError):
        models.prepare_model_file(URL, target, sha256=SHA, size=len(RAW))
    assert list(tmp_path.iterdir()) == []


def test_corrupt_cache_rejected_without_network(tmp_path, monkeypatch):
    target = tmp_path / "model.gguf"
    target.write_bytes(b"x" * len(RAW))
    def no_network(*a, **kw):
        pytest.fail("corrupt cache must not trigger a download")
    monkeypatch.setattr(models.urllib.request, "urlopen", no_network)
    with pytest.raises(_cacherecycle.IntegrityError):
        models.prepare_model_file(URL, target, sha256=SHA, size=len(RAW))


def test_interruption_cleans_staging(tmp_path, monkeypatch):
    class Interrupted(io.BytesIO):
        def read(self, n=-1):
            raise OSError("interrupted")
    monkeypatch.setattr(models.urllib.request, "urlopen", lambda *a, **kw: Interrupted(RAW))
    with pytest.raises(RuntimeError, match="failed after 1 attempts"):
        models.prepare_model_file(URL, tmp_path / "model.gguf", sha256=SHA,
                                  size=len(RAW), retries=1)
    assert list(tmp_path.iterdir()) == []


def test_unpinned_is_explicit_and_not_reported_as_verified(tmp_path, monkeypatch):
    target = tmp_path / "model.onnx"
    monkeypatch.setattr(models.urllib.request, "urlopen", lambda *a, **kw: io.BytesIO(RAW))
    with pytest.raises(ValueError, match="pinned"):
        models.prepare_model_file(URL, target, sha256=None)
    result = models.prepare_model_file(URL, target, sha256=None, allow_unverified=True)
    assert result["sha256"] == SHA and not result["sha256_verified_against_pin"]


def test_max_bytes_is_enforced(tmp_path, monkeypatch):
    monkeypatch.setattr(models.urllib.request, "urlopen", lambda *a, **kw: io.BytesIO(RAW))
    with pytest.raises(_cacherecycle.IntegrityError):
        models.prepare_model_file(URL, tmp_path / "model.gguf", sha256=SHA,
                                  max_bytes=len(RAW) - 1)
    assert list(tmp_path.iterdir()) == []
