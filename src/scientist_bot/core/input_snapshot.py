"""Immutable run-specific execution input snapshots and comparison-report verification.

Security honesty:
- Filesystem read-only permissions (``0o444``/``0o555``) prevent *accidental* writes
  after snapshot preparation. They do NOT protect against a privileged host attacker
  or a same-user process that calls ``chmod``.
- Snapshots are strictly single-write: attempting to prepare into an existing snapshot
  directory is rejected rather than silently overwriting approved inputs.
"""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from scientist_bot.core.hashing import sha256_bytes
from scientist_bot.core.security import resolve_safe_path, validate_relative_path
from scientist_bot.schemas.common import SHA256Str
from scientist_bot.schemas.dataset_audit import DatasetComparisonReport
from scientist_bot.schemas.execution import (
    DatasetComparisonEvidence,
    ExecutionManifest,
    hash_execution_manifest,
)

_SNAPSHOT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")


class ExecutionInputSnapshot(BaseModel):
    """Provenance record for a frozen, read-only per-run execution input snapshot."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    snapshot_id: str = Field(..., min_length=1)
    run_id: str = Field(..., min_length=1)
    manifest_sha256: SHA256Str
    prepared_at_utc: str = Field(..., min_length=1)
    snapshot_root_rel_path: str = Field(..., min_length=1)
    script_rel_path: str = Field(..., min_length=1)
    script_sha256: SHA256Str
    script_size_bytes: int = Field(..., ge=0)
    dataset_rel_path: str = Field(..., min_length=1)
    dataset_sha256: SHA256Str
    dataset_size_bytes: int = Field(..., ge=0)
    read_only_applied: bool = True


def _assert_no_symlink_components(root: Path, rel_path: str, *, label: str) -> Path:
    """Walk every path segment under ``root`` BEFORE ``.resolve()`` to block symlinks."""
    rel = validate_relative_path(rel_path, label)
    cur = root
    for part in rel.split("/"):
        cur = cur / part
        if cur.is_symlink():
            raise ValueError(f"refusing to follow symlink component in {label}: {rel}")
    return resolve_safe_path(root, rel, field_name=label)


def _read_regular_bytes(path: Path, *, label: str) -> bytes:
    if path.is_symlink():
        raise ValueError(f"refusing to follow symlink for {label}: {path}")
    if not path.is_file():
        raise FileNotFoundError(f"{label} does not exist or is not a regular file: {path}")
    return path.read_bytes()


def prepare_execution_input_snapshot(
    run_dir: Path,
    *,
    manifest: ExecutionManifest,
    source_script_path: Path,
    source_dataset_path: Path,
    expected_dataset_sha256: str,
    snapshot_id: str | None = None,
) -> ExecutionInputSnapshot:
    """Copy verified script & dataset bytes into a unique read-only snapshot directory."""
    if manifest.script_sha256 is None:
        raise ValueError("manifest.script_sha256 is required to prepare an input snapshot")

    computed_manifest_sha = hash_execution_manifest(manifest)
    snap_id = snapshot_id or f"snap-{computed_manifest_sha[:16]}"
    if not _SNAPSHOT_ID_RE.match(snap_id):
        raise ValueError(f"unsafe snapshot_id: {snap_id!r}")

    snap_root_rel = validate_relative_path(f"snapshots/{snap_id}", "snapshot_root_rel_path")
    snap_root = resolve_safe_path(run_dir, snap_root_rel, field_name="snapshot_root_rel_path")
    if snap_root.exists():
        raise FileExistsError(
            f"snapshot directory already exists (never overwrite approved inputs): {snap_root_rel}"
        )

    # Read and verify exact source bytes before writing anything.
    script_bytes = _read_regular_bytes(source_script_path, label="source_script_path")
    script_sha = sha256_bytes(script_bytes)
    if script_sha != manifest.script_sha256:
        raise ValueError(
            f"source script SHA-256 ({script_sha[:12]}...) != "
            f"manifest.script_sha256 ({manifest.script_sha256[:12]}...)"
        )

    ds_bytes = _read_regular_bytes(source_dataset_path, label="source_dataset_path")
    ds_sha = sha256_bytes(ds_bytes)
    if ds_sha != expected_dataset_sha256:
        raise ValueError(
            f"source dataset SHA-256 ({ds_sha[:12]}...) != "
            f"expected_dataset_sha256 ({expected_dataset_sha256[:12]}...)"
        )

    script_dir = snap_root / "script"
    data_dir = snap_root / "data"
    script_dir.mkdir(parents=True, exist_ok=False)
    data_dir.mkdir(parents=True, exist_ok=False)

    snap_script = script_dir / source_script_path.name
    snap_data = data_dir / source_dataset_path.name
    snap_script.write_bytes(script_bytes)
    snap_data.write_bytes(ds_bytes)

    # Verify copied bytes immediately after writing.
    if sha256_bytes(snap_script.read_bytes()) != manifest.script_sha256:
        raise RuntimeError("snapshot script copy hash verification failed")
    if sha256_bytes(snap_data.read_bytes()) != expected_dataset_sha256:
        raise RuntimeError("snapshot dataset copy hash verification failed")

    # Best-effort read-only owner-only permissions to prevent accidental post-prep edits.
    os.chmod(snap_script, 0o400)
    os.chmod(snap_data, 0o400)
    os.chmod(script_dir, 0o500)
    os.chmod(data_dir, 0o500)

    script_rel = validate_relative_path(
        f"{snap_root_rel}/script/{source_script_path.name}", "script_rel_path"
    )
    data_rel = validate_relative_path(
        f"{snap_root_rel}/data/{source_dataset_path.name}", "dataset_rel_path"
    )
    return ExecutionInputSnapshot(
        snapshot_id=snap_id,
        run_id=manifest.run_id,
        manifest_sha256=computed_manifest_sha,
        prepared_at_utc=datetime.now(timezone.utc).isoformat(),
        snapshot_root_rel_path=snap_root_rel,
        script_rel_path=script_rel,
        script_sha256=script_sha,
        script_size_bytes=len(script_bytes),
        dataset_rel_path=data_rel,
        dataset_sha256=ds_sha,
        dataset_size_bytes=len(ds_bytes),
        read_only_applied=True,
    )


def verify_execution_input_snapshot(
    run_dir: Path,
    snapshot: ExecutionInputSnapshot,
    *,
    manifest: ExecutionManifest,
    expected_dataset_sha256: str,
) -> tuple[Path, Path, str, str]:
    """Re-verify snapshot binding, non-symlink status, sizes, and SHA-256 before launch."""
    computed_manifest_sha = hash_execution_manifest(manifest)
    if snapshot.run_id != manifest.run_id:
        raise PermissionError(
            f"snapshot run_id ({snapshot.run_id!r}) != manifest.run_id ({manifest.run_id!r})"
        )
    if snapshot.manifest_sha256 != computed_manifest_sha:
        raise PermissionError(
            "stale snapshot rejected: snapshot.manifest_sha256 does not match "
            "canonical hash of ExecutionManifest"
        )

    snap_script = _assert_no_symlink_components(
        run_dir, snapshot.script_rel_path, label="snapshot.script"
    )
    snap_data = _assert_no_symlink_components(
        run_dir, snapshot.dataset_rel_path, label="snapshot.data"
    )

    script_bytes = _read_regular_bytes(snap_script, label="snapshot script")
    script_sha = sha256_bytes(script_bytes)
    if len(script_bytes) != snapshot.script_size_bytes or script_sha != snapshot.script_sha256:
        raise ValueError("snapshot script has been modified since preparation")
    if script_sha != manifest.script_sha256:
        raise ValueError("snapshot script SHA-256 does not match manifest.script_sha256")

    ds_bytes = _read_regular_bytes(snap_data, label="snapshot dataset")
    ds_sha = sha256_bytes(ds_bytes)
    if len(ds_bytes) != snapshot.dataset_size_bytes or ds_sha != snapshot.dataset_sha256:
        raise ValueError("snapshot dataset has been modified since preparation")
    if ds_sha != expected_dataset_sha256:
        raise ValueError("snapshot dataset SHA-256 does not match expected_dataset_sha256")

    return snap_script, snap_data, script_sha, ds_sha


def verify_dataset_comparison_report(
    run_dir: Path,
    evidence: DatasetComparisonEvidence,
    *,
    canonical_dataset_sha256: str,
    execution_dataset_sha256: str,
) -> list[str]:
    """Validate structured DatasetComparisonReport bytes and fields against approved evidence."""
    errors: list[str] = []
    try:
        report_path = _assert_no_symlink_components(
            run_dir,
            evidence.comparison_report_rel_path,
            label="comparison_report_rel_path",
        )
        raw = _read_regular_bytes(report_path, label="dataset comparison report")
    except (FileNotFoundError, ValueError) as exc:
        return [f"dataset comparison report unavailable or unsafe: {exc}"]

    actual_report_sha = sha256_bytes(raw)
    if actual_report_sha != evidence.comparison_report_sha256:
        errors.append(
            "dataset comparison report SHA-256 mismatch: file bytes do not match "
            "approved comparison_report_sha256"
        )

    try:
        report = DatasetComparisonReport.model_validate(json.loads(raw.decode("utf-8")))
    except Exception as exc:
        errors.append(f"dataset comparison report failed schema validation: {exc}")
        return errors

    if report.reference_sha256 != canonical_dataset_sha256:
        errors.append("comparison report reference_sha256 does not match canonical dataset SHA-256")
    if report.candidate_sha256 != execution_dataset_sha256:
        errors.append("comparison report candidate_sha256 does not match execution dataset SHA-256")
    if report.reference_sha256 != evidence.canonical_dataset_sha256:
        errors.append("comparison report reference_sha256 differs from evidence record")
    if report.candidate_sha256 != evidence.execution_dataset_sha256:
        errors.append("comparison report candidate_sha256 differs from evidence record")
    if (
        report.reference_rows != evidence.reference_rows
        or report.candidate_rows != evidence.candidate_rows
        or report.comparable_columns != evidence.comparable_columns
        or report.row_mismatches != evidence.row_mismatches
        or report.cell_mismatches != evidence.cell_mismatches
        or report.identical_substantive_data != evidence.identical_substantive_data
    ):
        errors.append("comparison report counts/verdict disagree with approved evidence record")
    if report.identical_substantive_data and (
        report.row_mismatches != 0
        or report.cell_mismatches != 0
        or report.reference_rows != report.candidate_rows
    ):
        errors.append("comparison report claims identical_substantive_data=True despite mismatches")
    if not report.identical_substantive_data:
        errors.append("comparison report indicates substantive data mismatch")
    return errors
