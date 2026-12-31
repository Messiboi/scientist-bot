"""Independent read-only CSV scientific dataset auditor and cell-by-cell comparator.

Guarantees:
- Computes SHA-256 and byte size directly from disk bytes.
- Never silently drops trailing or all-missing columns (explicitly reports them).
- Separates dataset licence from code repository licence and API/service terms.
- Detects missing values, duplicate rows, duplicate IDs, malformed row lengths,
  invalid numeric values, target class balance, and hash mismatches.
"""

from __future__ import annotations

import csv
import io
import math
from collections import Counter
from pathlib import Path

from scientist_bot.core.hashing import sha256_bytes
from scientist_bot.schemas.dataset_audit import (
    ColumnProfile,
    DatasetAuditReport,
    DatasetComparisonReport,
    DatasetLicenseMetadata,
)

DEFAULT_MAX_DATASET_BYTES = 100 * 1024 * 1024
_MISSING_TOKENS = frozenset({"", "na", "n/a", "nan", "null", "none", "?"})


def _is_missing(cell: str) -> bool:
    return cell.strip().lower() in _MISSING_TOKENS


def _try_float(cell: str) -> float | None:
    try:
        val = float(cell.strip())
    except ValueError:
        return None
    return val if math.isfinite(val) else None


def _is_int_string(cell: str) -> bool:
    s = cell.strip()
    if s.startswith(("+", "-")):
        s = s[1:]
    return bool(s) and s.isdigit()


def _profile_column(index: int, name: str, values: list[str]) -> ColumnProfile:
    missing_count = 0
    non_null: list[str] = []
    for v in values:
        if _is_missing(v):
            missing_count += 1
        else:
            non_null.append(v.strip())

    unique_count = len(set(non_null))
    notes: list[str] = []
    if not non_null:
        notes.append("Column is completely empty or all-missing.")
        return ColumnProfile(
            index=index,
            name=name,
            inferred_type="empty",
            non_null_count=0,
            missing_count=missing_count,
            unique_count=0,
            all_missing=True,
            notes=notes,
        )

    floats: list[float] = []
    int_count = 0
    invalid_num = 0
    for v in non_null:
        f = _try_float(v)
        if f is not None:
            floats.append(f)
            if _is_int_string(v):
                int_count += 1
        else:
            invalid_num += 1

    if floats and invalid_num == 0:
        inferred = "integer" if int_count == len(non_null) else "float"
        return ColumnProfile(
            index=index,
            name=name,
            inferred_type=inferred,
            non_null_count=len(non_null),
            missing_count=missing_count,
            unique_count=unique_count,
            all_missing=False,
            numeric_min=min(floats),
            numeric_max=max(floats),
            invalid_numeric_count=0,
            notes=notes,
        )

    if floats and invalid_num > 0:
        notes.append(f"Mixed column: {len(floats)} numeric and {invalid_num} non-numeric entries.")
        return ColumnProfile(
            index=index,
            name=name,
            inferred_type="mixed",
            non_null_count=len(non_null),
            missing_count=missing_count,
            unique_count=unique_count,
            all_missing=False,
            numeric_min=min(floats),
            numeric_max=max(floats),
            invalid_numeric_count=invalid_num,
            notes=notes,
        )

    return ColumnProfile(
        index=index,
        name=name,
        inferred_type="string",
        non_null_count=len(non_null),
        missing_count=missing_count,
        unique_count=unique_count,
        all_missing=False,
        invalid_numeric_count=0,
        notes=notes,
    )


def _read_csv_bytes_and_rows(
    path: Path, *, delimiter: str = ",", max_bytes: int = DEFAULT_MAX_DATASET_BYTES
) -> tuple[str, int, list[list[str]]]:
    """Read raw CSV bytes once, hash them, enforce size limit and strict UTF-8 decoding.

    Reading the bytes once prevents TOCTOU races between hashing and parsing, and
    strict UTF-8 decoding guarantees invalid bytes are rejected rather than silently
    transformed into replacement characters.
    """
    if path.is_symlink():
        raise ValueError(f"Refusing to follow symlink for dataset operation: {path}")
    if not path.is_file():
        raise FileNotFoundError(f"Dataset file does not exist: {path}")
    size_bytes = path.stat().st_size
    if size_bytes > max_bytes:
        raise ValueError(f"Dataset exceeds max_bytes limit ({size_bytes} > {max_bytes}): {path}")
    raw = path.read_bytes()
    if len(raw) > max_bytes:
        raise ValueError(f"Dataset grew beyond max_bytes limit ({len(raw)} > {max_bytes}): {path}")
    actual_sha = sha256_bytes(raw)
    try:
        text = raw.decode("utf-8-sig", errors="strict")
    except UnicodeDecodeError as exc:
        raise ValueError(
            f"Dataset {path.name} (sha256={actual_sha[:12]}...) contains invalid UTF-8 bytes "
            f"at offset {exc.start}: {exc.reason}. Refusing to silently replace bytes."
        ) from exc
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    return actual_sha, len(raw), list(reader)


def audit_csv_dataset(
    path: Path,
    *,
    has_header: bool = True,
    column_names: list[str] | None = None,
    id_column: str | None = None,
    target_column: str | None = None,
    expected_sha256: str | None = None,
    delimiter: str = ",",
    version_note: str | None = None,
    license_metadata: DatasetLicenseMetadata | None = None,
    max_bytes: int = DEFAULT_MAX_DATASET_BYTES,
) -> DatasetAuditReport:
    """Audit a CSV dataset independently for schema, integrity, hashes, and balance."""
    actual_sha, size_bytes, rows = _read_csv_bytes_and_rows(
        path, delimiter=delimiter, max_bytes=max_bytes
    )
    errors: list[str] = []
    warnings: list[str] = []

    if expected_sha256 is not None and actual_sha.lower() != expected_sha256.lower():
        errors.append(
            f"SHA-256 mismatch: expected {expected_sha256[:12]}..., got {actual_sha[:12]}..."
        )

    if not rows:
        errors.append("CSV file is empty.")
        return DatasetAuditReport(
            file_name=path.name,
            sha256=actual_sha,
            size_bytes=size_bytes,
            header_present=has_header,
            row_count=0,
            column_count=0,
            missing_total=0,
            duplicate_row_count=0,
            schema_consistent=False,
            version_note=version_note,
            license_metadata=license_metadata,
            is_valid=False,
            warnings=warnings,
            errors=errors,
        )

    if has_header:
        header = [h.strip() for h in rows[0]]
        data_rows = rows[1:]
    else:
        max_len = len(rows[0])
        if column_names is not None:
            header = list(column_names)
            if len(header) < max_len:
                header.extend([f"col_{i}" for i in range(len(header), max_len)])
        else:
            header = [f"col_{i}" for i in range(max_len)]
        data_rows = rows

    expected_cols = len(header)
    row_length_mismatches = sum(1 for r in data_rows if len(r) != expected_cols)
    schema_consistent = row_length_mismatches == 0
    if not schema_consistent:
        errors.append(
            f"Schema inconsistency: {row_length_mismatches} row(s) do not have "
            f"{expected_cols} columns."
        )

    # Profile columns across rows (pad short rows with "" for profiling without hiding mismatch).
    profiles: list[ColumnProfile] = []
    missing_total = 0
    for idx, col_name in enumerate(header):
        col_vals = [r[idx] if idx < len(r) else "" for r in data_rows]
        prof = _profile_column(idx, col_name, col_vals)
        profiles.append(prof)
        missing_total += prof.missing_count

    # Explicitly detect trailing empty/unnamed columns (never silently drop them!).
    trailing_empty: list[str] = []
    for prof in reversed(profiles):
        is_unnamed = prof.name == "" or prof.name.lower().startswith("unnamed")
        if prof.all_missing or (is_unnamed and prof.non_null_count == 0):
            label = prof.name if prof.name else f"<empty_col_{prof.index}>"
            trailing_empty.append(label)
        else:
            break
    trailing_empty.reverse()
    if trailing_empty:
        warnings.append(
            f"Detected {len(trailing_empty)} trailing empty/unnamed column(s): "
            f"{', '.join(trailing_empty)}"
        )

    # Duplicate full rows.
    seen_rows: Counter[tuple[str, ...]] = Counter(tuple(r) for r in data_rows)
    duplicate_row_count = sum(c - 1 for c in seen_rows.values() if c > 1)
    if duplicate_row_count > 0:
        warnings.append(f"Detected {duplicate_row_count} duplicate full row(s).")

    # Duplicate ID check.
    duplicate_id_count: int | None = None
    if id_column is not None:
        if id_column in header:
            id_idx = header.index(id_column)
            ids = [r[id_idx].strip() for r in data_rows if id_idx < len(r)]
            id_counts = Counter(ids)
            duplicate_id_count = sum(c - 1 for c in id_counts.values() if c > 1)
            if duplicate_id_count > 0:
                warnings.append(
                    f"Detected {duplicate_id_count} duplicate value(s) in ID column {id_column!r}."
                )
        else:
            warnings.append(f"Requested id_column {id_column!r} not found in CSV header.")

    # Target distribution and class balance.
    target_dist: dict[str, int] = {}
    class_balance_ratio: float | None = None
    if target_column is not None:
        if target_column in header:
            t_idx = header.index(target_column)
            targets = [r[t_idx].strip() for r in data_rows if t_idx < len(r)]
            target_dist = dict(sorted(Counter(targets).items()))
            counts = [c for c in target_dist.values() if c > 0]
            if len(counts) >= 2:
                class_balance_ratio = round(min(counts) / max(counts), 6)
        else:
            warnings.append(f"Requested target_column {target_column!r} not found in CSV header.")

    is_valid = not errors
    return DatasetAuditReport(
        file_name=path.name,
        sha256=actual_sha,
        size_bytes=size_bytes,
        header_present=has_header,
        row_count=len(data_rows),
        column_count=expected_cols,
        trailing_empty_columns=trailing_empty,
        columns=profiles,
        missing_total=missing_total,
        duplicate_row_count=duplicate_row_count,
        id_column=id_column,
        duplicate_id_count=duplicate_id_count,
        target_column=target_column,
        target_distribution=target_dist,
        class_balance_ratio=class_balance_ratio,
        schema_consistent=schema_consistent,
        row_length_mismatches=row_length_mismatches,
        version_note=version_note,
        license_metadata=license_metadata,
        is_valid=is_valid,
        warnings=warnings,
        errors=errors,
    )


def compare_csv_datasets(
    reference_path: Path,
    candidate_path: Path,
    *,
    ref_has_header: bool = False,
    cand_has_header: bool = True,
    ref_columns: list[str] | None = None,
    numeric_tol: float = 1e-12,
    max_bytes: int = DEFAULT_MAX_DATASET_BYTES,
) -> DatasetComparisonReport:
    """Cell-by-cell comparison between a canonical dataset and a candidate copy."""
    ref_sha, _ref_size, ref_rows_all = _read_csv_bytes_and_rows(reference_path, max_bytes=max_bytes)
    cand_sha, _cand_size, cand_rows_all = _read_csv_bytes_and_rows(
        candidate_path, max_bytes=max_bytes
    )

    structural_diffs: list[str] = []
    notes: list[str] = []

    if ref_has_header and ref_rows_all:
        ref_header = [h.strip() for h in ref_rows_all[0]]
        ref_rows = ref_rows_all[1:]
    else:
        ref_rows = ref_rows_all
        ref_header = list(ref_columns) if ref_columns else []

    if cand_has_header and cand_rows_all:
        cand_header = [h.strip() for h in cand_rows_all[0]]
        cand_rows = cand_rows_all[1:]
    else:
        cand_rows = cand_rows_all
        cand_header = []

    if ref_has_header != cand_has_header:
        structural_diffs.append(
            f"Header presence differs (reference={ref_has_header}, candidate={cand_has_header})."
        )

    ref_col_count = max(len(ref_header), len(ref_rows[0]) if ref_rows else 0)
    cand_col_count = max(len(cand_header), len(cand_rows[0]) if cand_rows else 0)
    if cand_col_count > ref_col_count:
        extra_labels = [
            (cand_header[i] if i < len(cand_header) and cand_header[i] else f"<empty_col_{i}>")
            for i in range(ref_col_count, cand_col_count)
        ]
        # Verify whether extra columns are completely empty.
        extra_all_empty = all(
            (i >= len(r) or _is_missing(r[i]))
            for r in cand_rows
            for i in range(ref_col_count, cand_col_count)
        )
        structural_diffs.append(
            f"Candidate has {cand_col_count - ref_col_count} extra trailing column(s) "
            f"{extra_labels} (all_empty={extra_all_empty})."
        )
    elif ref_col_count > cand_col_count:
        structural_diffs.append(
            f"Reference has {ref_col_count - cand_col_count} more column(s) than candidate."
        )

    comparable_cols = min(ref_col_count, cand_col_count)
    n_rows = min(len(ref_rows), len(cand_rows))
    row_mismatches = abs(len(ref_rows) - len(cand_rows))
    cell_mismatches = 0
    max_abs_diff = 0.0

    for r_idx in range(n_rows):
        rr = ref_rows[r_idx]
        cr = cand_rows[r_idx]
        row_had_mismatch = False
        for c_idx in range(comparable_cols):
            rv = rr[c_idx].strip() if c_idx < len(rr) else ""
            cv = cr[c_idx].strip() if c_idx < len(cr) else ""
            if rv == cv:
                continue
            rf = _try_float(rv)
            cf = _try_float(cv)
            if rf is not None and cf is not None:
                diff = abs(rf - cf)
                if diff > max_abs_diff:
                    max_abs_diff = diff
                if diff <= numeric_tol:
                    continue
            cell_mismatches += 1
            row_had_mismatch = True
        if row_had_mismatch:
            row_mismatches += 1

    identical = row_mismatches == 0 and cell_mismatches == 0 and ref_col_count <= cand_col_count
    if identical and structural_diffs:
        notes.append(
            "Substantive cell values match identically, though structural differences "
            "(header / trailing empty column) exist."
        )
    elif identical:
        notes.append("All substantive rows and columns match identically.")

    return DatasetComparisonReport(
        reference_name=reference_path.name,
        reference_sha256=ref_sha,
        candidate_name=candidate_path.name,
        candidate_sha256=cand_sha,
        reference_rows=len(ref_rows),
        candidate_rows=len(cand_rows),
        comparable_columns=comparable_cols,
        row_mismatches=row_mismatches,
        cell_mismatches=cell_mismatches,
        max_abs_numeric_diff=max_abs_diff,
        structural_differences=structural_diffs,
        identical_substantive_data=identical,
        notes=notes,
    )
