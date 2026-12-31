"""Deterministic SHA-256 hashing utilities for inputs and generated artifacts."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$")
_CHUNK_SIZE = 1024 * 1024


def sha256_bytes(data: bytes) -> str:
    """Return the lowercase hexadecimal SHA-256 digest of raw bytes."""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    """Return the lowercase hexadecimal SHA-256 digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(_CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_canonical_json(payload: Any) -> str:
    """Return a deterministic SHA-256 digest of JSON-serializable data."""
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    ).encode("utf-8")
    return sha256_bytes(encoded)


def verify_file_sha256(path: Path, expected_digest: str) -> bool:
    """Return True if ``path`` exists, is a regular file, and matches ``expected_digest``."""
    if not SHA256_PATTERN.fullmatch(expected_digest):
        return False
    if not path.is_file():
        return False
    return sha256_file(path) == expected_digest
