"""Tests for independent CSV dataset auditing, licensing metadata, and comparison."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scientist_bot.analysis.dataset_audit import audit_csv_dataset, compare_csv_datasets
from scientist_bot.cli import main as cli_main
from scientist_bot.core.hashing import sha256_file
from scientist_bot.schemas.dataset_audit import DatasetLicenseMetadata


def test_audit_valid_csv_with_license_separation(tmp_path: Path) -> None:
    csv_path = tmp_path / "study.csv"
    csv_path.write_text(
        "id,diagnosis,radius,texture\n1,M,17.99,10.38\n2,B,11.42,20.38\n3,B,12.01,15.20\n",
        encoding="utf-8",
    )
    lic = DatasetLicenseMetadata(
        dataset_name="Synthetic Study",
        doi="10.0000/synthetic",
        data_license_spdx="CC-BY-4.0",
        code_repo_license_spdx="MIT",
        api_service_terms="Direct anonymous HTTPS download.",
        attribution_requirement="Cite Synthetic Study.",
        redistribution_allowed=True,
    )
    report = audit_csv_dataset(
        csv_path,
        id_column="id",
        target_column="diagnosis",
        expected_sha256=sha256_file(csv_path),
        license_metadata=lic,
    )
    assert report.is_valid is True
    assert report.row_count == 3
    assert report.column_count == 4
    assert report.missing_total == 0
    assert report.duplicate_row_count == 0
    assert report.duplicate_id_count == 0
    assert report.target_distribution == {"B": 2, "M": 1}
    assert report.class_balance_ratio == 0.5
    assert report.license_metadata is not None
    assert report.license_metadata.data_license_spdx == "CC-BY-4.0"
    assert report.license_metadata.code_repo_license_spdx == "MIT"


def test_audit_detects_trailing_empty_col_and_compare(tmp_path: Path) -> None:
    ref = tmp_path / "canonical.data"
    ref.write_text("1,M,1.5,2.5\n2,B,3.0,4.0\n", encoding="utf-8")

    cand = tmp_path / "bundled.csv"
    cand.write_text("id,diagnosis,f1,f2,\n1,M,1.5,2.5\n2,B,3.0,4.0\n", encoding="utf-8")

    cand_audit = audit_csv_dataset(cand, id_column="id", target_column="diagnosis")
    assert cand_audit.trailing_empty_columns == ["<empty_col_4>"]
    assert cand_audit.schema_consistent is False
    assert cand_audit.row_length_mismatches == 2
    assert any("trailing empty" in w.lower() for w in cand_audit.warnings)

    comp = compare_csv_datasets(ref, cand, ref_has_header=False, cand_has_header=True)
    assert comp.identical_substantive_data is True
    assert comp.comparable_columns == 4
    assert comp.row_mismatches == 0
    assert comp.cell_mismatches == 0
    assert comp.max_abs_numeric_diff == 0.0
    assert any(
        "trailing column" in d.lower() and "all_empty=True" in d
        for d in comp.structural_differences
    )


def test_audit_detects_duplicates_missing_mixed_and_hash_mismatch(tmp_path: Path) -> None:
    bad = tmp_path / "bad.csv"
    bad.write_text(
        "id,target,val\n10,A,1.0\n10,A,1.0\n11,B,NA\n12,B,not_a_number\n",
        encoding="utf-8",
    )
    report = audit_csv_dataset(
        bad,
        id_column="id",
        target_column="target",
        expected_sha256="0" * 64,
    )
    assert report.is_valid is False
    assert any("SHA-256 mismatch" in e for e in report.errors)
    assert report.duplicate_row_count == 1
    assert report.duplicate_id_count == 1
    assert report.missing_total == 1
    val_col = next(c for c in report.columns if c.name == "val")
    assert val_col.inferred_type == "mixed"
    assert val_col.invalid_numeric_count == 1


def test_audit_detects_malformed_rows_and_compare_mismatch(tmp_path: Path) -> None:
    ref = tmp_path / "ref.csv"
    ref.write_text("a,b\n1,2.0\n3,4.0\n", encoding="utf-8")
    cand = tmp_path / "cand.csv"
    cand.write_text("a,b\n1,2.5\n3,4.0\n", encoding="utf-8")

    comp = compare_csv_datasets(ref, cand, ref_has_header=True, cand_has_header=True)
    assert comp.identical_substantive_data is False
    assert comp.cell_mismatches == 1
    assert comp.row_mismatches == 1
    assert comp.max_abs_numeric_diff == pytest.approx(0.5)

    malformed = tmp_path / "malformed.csv"
    malformed.write_text("a,b,c\n1,2\n3,4,5\n", encoding="utf-8")
    m_report = audit_csv_dataset(malformed)
    assert m_report.schema_consistent is False
    assert m_report.row_length_mismatches == 1
    assert m_report.is_valid is False


def test_audit_rejects_symlink_and_oversized(tmp_path: Path) -> None:
    real = tmp_path / "real.csv"
    real.write_text("a,b\n1,2\n", encoding="utf-8")
    link = tmp_path / "link.csv"
    link.symlink_to(real)
    with pytest.raises(ValueError, match="symlink"):
        audit_csv_dataset(link)
    with pytest.raises(ValueError, match="max_bytes"):
        audit_csv_dataset(real, max_bytes=3)


def test_cli_audit_dataset_json(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    ds = tmp_path / "ds.csv"
    ds.write_text("id,label\n1,pos\n2,neg\n", encoding="utf-8")
    code = cli_main(["audit-dataset", str(ds), "--id-col", "id", "--target-col", "label", "--json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["audit"]["row_count"] == 2
    assert payload["audit"]["target_distribution"] == {"neg": 1, "pos": 1}


def test_compare_enforces_max_bytes_and_rejects_invalid_utf8(tmp_path: Path) -> None:
    ref = tmp_path / "ref.csv"
    cand = tmp_path / "cand.csv"
    ref.write_text("a,b\n1,2\n3,4\n", encoding="utf-8")
    cand.write_text("a,b\n1,2\n3,4\n", encoding="utf-8")
    with pytest.raises(ValueError, match="max_bytes"):
        compare_csv_datasets(ref, cand, ref_has_header=True, cand_has_header=True, max_bytes=5)

    bad_utf8 = tmp_path / "bad_utf8.csv"
    bad_utf8.write_bytes(b"a,b\n1,\xff\xfe\n")
    with pytest.raises(ValueError, match="invalid UTF-8"):
        audit_csv_dataset(bad_utf8)
    with pytest.raises(ValueError, match="invalid UTF-8"):
        compare_csv_datasets(ref, bad_utf8, ref_has_header=True, cand_has_header=True)
