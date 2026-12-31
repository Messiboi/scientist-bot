"""Immutable run-specific execution input snapshots and comparison-report verification.

Security honesty:
- Filesystem read-only permissions (``0o400``/``0o500``) prevent *accidental* writes
  after snapshot preparation. They do NOT protect against a privileged host attacker
  or a same-user process that calls ``chmod``.
- Snapshots are strictly single-write: attempting to prepare into an existing snapshot
  directory is rejected rather than silently overwriting approved inputs.
- Only explicitly declared files (script, dataset, and declared additional inputs) are
  copied into the snapshot; the original repository is never recursively copied or
  mounted into real-run containers.
"""

from __future__ import annotations

import json
import math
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

DEFAULT_MAX_REPORT_BYTES = 10 * 1024 * 1024
_SNAPSHOT_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$")

InputFileRole = Literal["helper_script", "config", "asset", "lookup_table"]


class SnapshotInputFile(BaseModel):
    """One explicitly declared additional input file copied into a read-only snapshot."""

    model_config = ConfigDict(extra="forbid")

    source_rel_path: str = Field(..., min_length=1)
    dest_rel_path: str = Field(..., min_length=1)
    sha256: SHA256Str
    size_bytes: int = Field(..., ge=0)
    role: InputFileRole
    provenance_ref: str = Field(..., min_length=1)


class AdditionalInputDeclaration(BaseModel):
    """Caller declaration of one additional input file to include in a snapshot."""

    model_config = ConfigDict(extra="forbid")

    source_rel_path: str = Field(..., min_length=1)
    dest_name: str = Field(..., min_length=1)
    expected_sha256: SHA256Str
    role: InputFileRole
    provenance_ref: str = Field(..., min_length=1)


class ExecutionInputSnapshot(BaseModel):
    """Provenance record for a frozen, read-only per-run execution input snapshot."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    snapshot_id: str = Field(..., min_length=1)
    run_id: str = Field(..., min_length=1)
    manifest_sha256: SHA256Str
    prepared_at_utc: str = Field(..., min_length=1)
    snapshot_root_rel_path: str = Field(..., min_length=1)
    workspace_rel_path: str = Field(..., min_length=1)
    script_rel_path: str = Field(..., min_length=1)
    script_sha256: SHA256Str
    script_size_bytes: int = Field(..., ge=0)
    dataset_rel_path: str = Field(..., min_length=1)
    dataset_sha256: SHA256Str
    dataset_size_bytes: int = Field(..., ge=0)
    additional_inputs: list[SnapshotInputFile] = Field(default_factory=list)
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


def _assert_within_snapshot_root(snap_root_rel: str, rel_path: str, *, label: str) -> str:
    rel = validate_relative_path(rel_path, label)
    prefix = f"{snap_root_rel}/"
    if not rel.startswith(prefix):
        raise ValueError(f"{label} ({rel!r}) escapes declared snapshot root ({snap_root_rel!r})")
    return rel


def _read_regular_bytes(path: Path, *, label: str, max_bytes: int | None = None) -> bytes:
    if path.is_symlink():
        raise ValueError(f"refusing to follow symlink for {label}: {path}")
    if not path.is_file():
        raise FileNotFoundError(f"{label} does not exist or is not a regular file: {path}")
    if max_bytes is not None:
        size = path.stat().st_size
        if size > max_bytes:
            raise ValueError(f"{label} exceeds max_bytes limit ({size} > {max_bytes}): {path.name}")
    raw = path.read_bytes()
    if max_bytes is not None and len(raw) > max_bytes:
        raise ValueError(
            f"{label} grew beyond max_bytes limit ({len(raw)} > {max_bytes}): {path.name}"
        )
    return raw


def prepare_execution_input_snapshot(
    run_dir: Path,
    *,
    manifest: ExecutionManifest,
    source_script_path: Path,
    source_dataset_path: Path,
    expected_dataset_sha256: str,
    additional_inputs: list[AdditionalInputDeclaration] | None = None,
    snapshot_id: str | None = None,
) -> ExecutionInputSnapshot:
    """Copy ONLY explicitly declared, verified files into a unique read-only snapshot."""
    if manifest.script_sha256 is None:
        raise ValueError("manifest.script_sha256 is required to prepare an input snapshot")

    computed_manifest_sha = hash_execution_manifest(manifest)
    snap_id = snapshot_id or f"snap-{computed_manifest_sha[:16]}"
    if not _SNAPSHOT_ID_RE.match(snap_id):
        raise ValueError(f"unsafe snapshot_id: {snap_id!r}")

    snap_root_rel = validate_relative_path(f"snapshots/{snap_id}", "snapshot_root_rel_path")
    # Ensure neither `snapshots` nor `snapshots/<snap_id>` is a symlink before creating dirs.
    snap_root = _assert_no_symlink_components(
        run_dir, snap_root_rel, label="snapshot_root_rel_path"
    )
    if snap_root.exists():
        raise FileExistsError(
            f"snapshot directory already exists (never overwrite approved inputs): {snap_root_rel}"
        )

    # Read and verify exact source bytes before creating snapshot directories.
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

    # Validate and read all explicitly declared additional input files (no recursive copy).
    staged_extras: list[tuple[AdditionalInputDeclaration, bytes, str, str]] = []
    seen_dests: set[str] = set()
    for decl in additional_inputs or []:
        clean_src = validate_relative_path(decl.source_rel_path, "additional_input.source")
        clean_dest = validate_relative_path(decl.dest_name, "additional_input.dest_name")
        if clean_dest in seen_dests:
            raise ValueError(f"duplicate additional input destination: {clean_dest!r}")
        seen_dests.add(clean_dest)
        src_path = _assert_no_symlink_components(
            run_dir, clean_src, label="additional_input.source"
        )
        raw_extra = _read_regular_bytes(src_path, label=f"additional input {clean_src}")
        extra_sha = sha256_bytes(raw_extra)
        if extra_sha != decl.expected_sha256:
            raise ValueError(
                f"additional input {clean_src!r} SHA-256 ({extra_sha[:12]}...) != "
                f"expected ({decl.expected_sha256[:12]}...)"
            )
        dest_rel = validate_relative_path(
            f"{snap_root_rel}/inputs/{clean_dest}", "additional_input.dest_rel_path"
        )
        staged_extras.append((decl, raw_extra, extra_sha, dest_rel))

    script_dir = snap_root / "script"
    data_dir = snap_root / "data"
    workspace_dir = snap_root / "workspace"
    inputs_dir = snap_root / "inputs"
    script_dir.mkdir(parents=True, exist_ok=False)
    data_dir.mkdir(parents=True, exist_ok=False)
    workspace_dir.mkdir(parents=True, exist_ok=False)
    inputs_dir.mkdir(parents=True, exist_ok=False)

    snap_script = script_dir / source_script_path.name
    snap_data = data_dir / source_dataset_path.name
    snap_script.write_bytes(script_bytes)
    snap_data.write_bytes(ds_bytes)
    if sha256_bytes(snap_script.read_bytes()) != manifest.script_sha256:
        raise RuntimeError("snapshot script copy hash verification failed")
    if sha256_bytes(snap_data.read_bytes()) != expected_dataset_sha256:
        raise RuntimeError("snapshot dataset copy hash verification failed")

    extra_records: list[SnapshotInputFile] = []
    extra_dirs_to_lock: list[Path] = []
    for decl, raw_extra, extra_sha, dest_rel in staged_extras:
        dest_path = run_dir / dest_rel
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        dest_path.write_bytes(raw_extra)
        if sha256_bytes(dest_path.read_bytes()) != extra_sha:
            raise RuntimeError(f"snapshot copy hash verification failed for {dest_rel}")
        os.chmod(dest_path, 0o400)
        if dest_path.parent != inputs_dir:
            extra_dirs_to_lock.append(dest_path.parent)
        extra_records.append(
            SnapshotInputFile(
                source_rel_path=validate_relative_path(
                    decl.source_rel_path, "additional_input.source"
                ),
                dest_rel_path=dest_rel,
                sha256=extra_sha,
                size_bytes=len(raw_extra),
                role=decl.role,
                provenance_ref=decl.provenance_ref,
            )
        )

    # Best-effort owner-only read-only permissions to prevent accidental post-prep edits.
    os.chmod(snap_script, 0o400)
    os.chmod(snap_data, 0o400)
    for d in extra_dirs_to_lock:
        os.chmod(d, 0o500)
    os.chmod(script_dir, 0o500)
    os.chmod(data_dir, 0o500)
    os.chmod(workspace_dir, 0o500)
    os.chmod(inputs_dir, 0o500)

    script_rel = validate_relative_path(
        f"{snap_root_rel}/script/{source_script_path.name}", "script_rel_path"
    )
    data_rel = validate_relative_path(
        f"{snap_root_rel}/data/{source_dataset_path.name}", "dataset_rel_path"
    )
    workspace_rel = validate_relative_path(f"{snap_root_rel}/workspace", "workspace_rel_path")
    return ExecutionInputSnapshot(
        snapshot_id=snap_id,
        run_id=manifest.run_id,
        manifest_sha256=computed_manifest_sha,
        prepared_at_utc=datetime.now(timezone.utc).isoformat(),
        snapshot_root_rel_path=snap_root_rel,
        workspace_rel_path=workspace_rel,
        script_rel_path=script_rel,
        script_sha256=script_sha,
        script_size_bytes=len(script_bytes),
        dataset_rel_path=data_rel,
        dataset_sha256=ds_sha,
        dataset_size_bytes=len(ds_bytes),
        additional_inputs=extra_records,
        read_only_applied=True,
    )


def verify_execution_input_snapshot(
    run_dir: Path,
    snapshot: ExecutionInputSnapshot,
    *,
    manifest: ExecutionManifest,
    expected_dataset_sha256: str,
) -> tuple[Path, Path, Path, list[tuple[SnapshotInputFile, Path]], str, str]:
    """Re-verify snapshot containment, no symlinks, no extra files, sizes, and SHA-256."""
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

    snap_root_rel = validate_relative_path(
        snapshot.snapshot_root_rel_path, "snapshot_root_rel_path"
    )
    if not snap_root_rel.startswith("snapshots/"):
        raise ValueError(
            f"snapshot_root_rel_path must reside under 'snapshots/': {snap_root_rel!r}"
        )
    snap_root = _assert_no_symlink_components(
        run_dir, snap_root_rel, label="snapshot_root_rel_path"
    )
    if not snap_root.is_dir():
        raise FileNotFoundError(f"snapshot root missing: {snap_root_rel}")

    ws_rel = _assert_within_snapshot_root(
        snap_root_rel, snapshot.workspace_rel_path, label="snapshot.workspace"
    )
    script_rel = _assert_within_snapshot_root(
        snap_root_rel, snapshot.script_rel_path, label="snapshot.script"
    )
    data_rel = _assert_within_snapshot_root(
        snap_root_rel, snapshot.dataset_rel_path, label="snapshot.data"
    )

    snap_ws = _assert_no_symlink_components(run_dir, ws_rel, label="snapshot.workspace")
    snap_script = _assert_no_symlink_components(run_dir, script_rel, label="snapshot.script")
    snap_data = _assert_no_symlink_components(run_dir, data_rel, label="snapshot.data")
    if not snap_ws.is_dir():
        raise FileNotFoundError(f"snapshot workspace directory missing: {ws_rel}")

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

    expected_files: set[str] = {script_rel, data_rel}
    verified_extras: list[tuple[SnapshotInputFile, Path]] = []
    for extra in snapshot.additional_inputs:
        extra_rel = _assert_within_snapshot_root(
            snap_root_rel, extra.dest_rel_path, label="snapshot.additional_input"
        )
        extra_path = _assert_no_symlink_components(
            run_dir, extra_rel, label="snapshot.additional_input"
        )
        extra_bytes = _read_regular_bytes(extra_path, label=f"snapshot input {extra_rel}")
        extra_sha = sha256_bytes(extra_bytes)
        if len(extra_bytes) != extra.size_bytes or extra_sha != extra.sha256:
            raise ValueError(f"snapshot additional input modified since preparation: {extra_rel}")
        expected_files.add(extra_rel)
        verified_extras.append((extra, extra_path))

    # Detect any unexpected files or symlinks injected into the snapshot tree.
    for item in snap_root.rglob("*"):
        if item.is_symlink():
            raise ValueError(f"unexpected symlink detected inside snapshot: {item.name}")
        if item.is_file():
            rel_posix = item.relative_to(run_dir).as_posix()
            if rel_posix not in expected_files:
                raise ValueError(f"unexpected undeclared file inside snapshot: {rel_posix}")

    return snap_ws, snap_script, snap_data, verified_extras, script_sha, ds_sha


def verify_dataset_comparison_report(
    run_dir: Path,
    evidence: DatasetComparisonEvidence,
    *,
    canonical_dataset_sha256: str,
    execution_dataset_sha256: str,
    max_bytes: int = DEFAULT_MAX_REPORT_BYTES,
) -> list[str]:
    """Validate structured DatasetComparisonReport bytes, encoding, and fields."""
    errors: list[str] = []
    try:
        report_path = _assert_no_symlink_components(
            run_dir,
            evidence.comparison_report_rel_path,
            label="comparison_report_rel_path",
        )
        raw = _read_regular_bytes(
            report_path, label="dataset comparison report", max_bytes=max_bytes
        )
    except (FileNotFoundError, ValueError) as exc:
        return [f"dataset comparison report unavailable or unsafe: {exc}"]

    actual_report_sha = sha256_bytes(raw)
    if actual_report_sha != evidence.comparison_report_sha256:
        errors.append(
            "dataset comparison report SHA-256 mismatch: file bytes do not match "
            "approved comparison_report_sha256"
        )

    try:
        decoded = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        return [
            f"dataset comparison report contains invalid UTF-8 at offset {exc.start}: {exc.reason}"
        ]

    try:
        report = DatasetComparisonReport.model_validate(json.loads(decoded))
    except Exception as exc:
        errors.append(f"dataset comparison report failed schema validation: {exc}")
        return errors

    if report.schema_version != evidence.comparison_report_schema_version:
        errors.append(
            f"comparison report schema_version ({report.schema_version}) != "
            f"evidence schema_version ({evidence.comparison_report_schema_version})"
        )
    if not math.isfinite(report.max_abs_numeric_diff) or report.max_abs_numeric_diff < 0.0:
        errors.append("comparison report max_abs_numeric_diff is invalid or non-finite")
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
    if report.structural_differences != evidence.structural_differences:
        errors.append(
            "comparison report structural_differences do not match approved evidence record"
        )
    if report.identical_substantive_data and (
        report.row_mismatches != 0
        or report.cell_mismatches != 0
        or report.reference_rows != report.candidate_rows
    ):
        errors.append("comparison report claims identical_substantive_data=True despite mismatches")
    if not report.identical_substantive_data:
        errors.append("comparison report indicates substantive data mismatch")
    return errors
