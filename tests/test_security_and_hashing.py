"""Tests for safe path handling, secret redaction, and SHA-256 hashing."""

from __future__ import annotations

from pathlib import Path

import pytest

from scientist_bot.core import (
    PathValidationError,
    redact_secrets,
    resolve_safe_path,
    sha256_bytes,
    sha256_canonical_json,
    sha256_file,
    validate_relative_path,
    validate_run_id,
    validate_run_root_path,
    verify_file_sha256,
)


@pytest.mark.parametrize(
    "bad_path",
    [
        "",
        ".",
        "../secret.txt",
        "artifacts/../../secret.txt",
        "/etc/passwd",
        "C:\\Windows\\System32\\cmd.exe",
        "workspace\\repo\\train.py",
        "file\nname.txt",
        "file\x00name.txt",
    ],
)
def test_rejects_unsafe_relative_paths(bad_path: str) -> None:
    with pytest.raises(PathValidationError):
        validate_relative_path(bad_path)


def test_accepts_and_normalizes_safe_relative_path() -> None:
    assert validate_relative_path("./artifacts/metrics.json") == "artifacts/metrics.json"
    assert (
        validate_run_root_path("artifacts/metrics.json", "metric", "artifacts")
        == "artifacts/metrics.json"
    )


def test_rejects_wrong_prefix_or_bare_prefix() -> None:
    with pytest.raises(PathValidationError):
        validate_run_root_path("workspace/metrics.json", "metric", "artifacts")
    with pytest.raises(PathValidationError):
        validate_run_root_path("artifacts", "metric", "artifacts")


def test_rejects_symlink_escape(tmp_path: Path) -> None:
    root = tmp_path / "run"
    root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("sensitive", encoding="utf-8")
    link = root / "escape.txt"
    link.symlink_to(outside)

    with pytest.raises(PathValidationError):
        resolve_safe_path(root, "escape.txt")


@pytest.mark.parametrize("bad_id", ["", ".", "..", "../run", "run/1", "bad id", "-leading"])
def test_rejects_invalid_run_ids(bad_id: str) -> None:
    with pytest.raises(PathValidationError):
        validate_run_id(bad_id)


def test_sha256_hashing_and_verification(tmp_path: Path) -> None:
    data = b"scientist-bot"
    expected = sha256_bytes(data)
    file_path = tmp_path / "sample.bin"
    file_path.write_bytes(data)

    assert sha256_file(file_path) == expected
    assert verify_file_sha256(file_path, expected) is True
    assert verify_file_sha256(file_path, "0" * 64) is False
    assert verify_file_sha256(file_path, "not-a-digest") is False


def test_canonical_json_hash_is_key_order_independent() -> None:
    h1 = sha256_canonical_json({"b": 2, "a": 1})
    h2 = sha256_canonical_json({"a": 1, "b": 2})
    assert h1 == h2


def test_redact_secrets_masks_tokens() -> None:
    fake_sk = "sk" + "-1234567890abcdefghijklmnop"
    fake_gh = "ghp" + "_1234567890abcdefghij"
    sample = f"token=abcdef1234567890 key={fake_sk} gh={fake_gh}"
    redacted = redact_secrets(sample)
    assert fake_sk not in redacted
    assert fake_gh not in redacted
    assert "[REDACTED]" in redacted
