"""Security helpers for untrusted research paths, run identifiers, and secret redaction."""

from __future__ import annotations

import re
from pathlib import Path, PurePosixPath, PureWindowsPath

_SAFE_RUN_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_CONTROL_CHARS = ("\n", "\r", "\0")
_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)\b(sk-[A-Za-z0-9_-]{16,})\b"),
    re.compile(r"(?i)\b(gh[pousr]_[A-Za-z0-9_]{20,})\b"),
    re.compile(r"(?i)\b(github_pat_[A-Za-z0-9_]{20,})\b"),
    re.compile(r"(?i)\b(AKIA[0-9A-Z]{16})\b"),
    re.compile(r"(?i)\b(AIza[0-9A-Za-z_-]{30,})\b"),
    re.compile(r"(?i)((?:api[_-]?key|token|secret|password)\s*[:=]\s*['\"]?)([^\s'\",;]{8,})"),
)


class PathValidationError(ValueError):
    """Raised when a path or identifier fails safety validation."""


def validate_relative_path(value: str, field_name: str = "path") -> str:
    """Validate that ``value`` is a non-empty, normalized-safe relative POSIX path.

    Rejects absolute paths (POSIX and Windows drive paths), traversal segments (``..``),
    backslashes, empty/dot-only paths, and control characters.
    """
    if not isinstance(value, str):
        raise PathValidationError(f"{field_name} must be a string")
    if value in {"", "."}:
        raise PathValidationError(f"{field_name} must be a non-empty relative path")
    if any(ch in value for ch in _CONTROL_CHARS):
        raise PathValidationError(f"{field_name} contains illegal control characters")
    if "\\" in value:
        raise PathValidationError(f"{field_name} must use POSIX forward slashes only")

    win_path = PureWindowsPath(value)
    if win_path.is_absolute() or win_path.drive:
        raise PathValidationError(f"{field_name} must be a relative path")

    posix_path = PurePosixPath(value)
    if posix_path.is_absolute() or value.startswith("/"):
        raise PathValidationError(f"{field_name} must be a relative path")
    if ".." in posix_path.parts:
        raise PathValidationError(f"{field_name} must not contain path traversal ('..')")
    if posix_path.parts == () or posix_path.as_posix() == ".":
        raise PathValidationError(f"{field_name} must be a non-empty relative path")

    return posix_path.as_posix()


def validate_run_root_path(value: str, field_name: str, prefix: str) -> str:
    """Validate a relative path scoped beneath a specific run-root subdirectory."""
    normalized = validate_relative_path(value, field_name)
    parts = PurePosixPath(normalized).parts
    if parts[0] != prefix or len(parts) < 2:
        raise PathValidationError(
            f"{field_name} must be relative to the run root and nested under {prefix}/"
        )
    return normalized


def resolve_safe_path(root: Path, relative: str, *, field_name: str = "path") -> Path:
    """Resolve ``relative`` inside ``root`` and ensure it cannot escape via symlinks."""
    normalized = validate_relative_path(relative, field_name)
    resolved_root = root.resolve()
    candidate = (resolved_root / normalized).resolve()
    try:
        candidate.relative_to(resolved_root)
    except ValueError as exc:
        raise PathValidationError(f"{field_name} escapes root directory: {relative}") from exc
    return candidate


def validate_run_id(run_id: str) -> str:
    """Validate a run identifier suitable for a single directory name."""
    if not isinstance(run_id, str) or not _SAFE_RUN_ID.fullmatch(run_id):
        raise PathValidationError("run_id must match ^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
    if ".." in run_id:
        raise PathValidationError("run_id must not contain '..'")
    return run_id


def redact_secrets(text: str) -> str:
    """Best-effort redaction of common API token/credential patterns before logging."""
    redacted = text
    for index, pattern in enumerate(_SECRET_PATTERNS):
        if index == len(_SECRET_PATTERNS) - 1:
            redacted = pattern.sub(r"\1[REDACTED]", redacted)
        else:
            redacted = pattern.sub("[REDACTED]", redacted)
    return redacted
