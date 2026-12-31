"""Offline unit tests for scripts/query_ppm_provenance.py (no network calls)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

_SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "query_ppm_provenance.py"
_SPEC = importlib.util.spec_from_file_location("query_ppm_provenance", _SCRIPT_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)


def test_parse_dcf_constraints_compatibility_and_excludes_suggests() -> None:
    sample_dcf = """
Package: alpha
Version: 1.0.0
License: MIT + file LICENSE
NeedsCompilation: no
Depends: R (>= 4.1.0), Matrix (>= 1.5-0)
Imports: beta (>= 0.2.0),
  gamma (>= 1.0.0)
LinkingTo: rcpp_stub (>= 1.0)
Suggests: optional_only

Package: beta
Version: 0.2.1
License: GPL-2
NeedsCompilation: yes
Depends: R (>= 4.6.0)

Package: gamma
Version: 0.3.0
License: MIT + file LICENSE
NeedsCompilation: no
Imports: missing_pkg

Package: rcpp_stub
Version: 1.1.0
License: GPL (>= 2)
NeedsCompilation: yes

Package: optional_only
Version: 9.9.9
License: MIT + file LICENSE
NeedsCompilation: no
"""
    parsed = _MOD.parse_dcf_packages(sample_dcf)
    closure = _MOD.resolve_runtime_closure(parsed, ["alpha"], target_r_version="4.5.0")

    assert set(closure["packages"].keys()) == {"alpha", "beta", "gamma", "rcpp_stub"}
    assert "optional_only" not in closure["packages"]
    assert closure["missing_non_base"] == ["missing_pkg"]
    # alpha requires gamma >= 1.0.0, snapshot has 0.3.0 -> version conflict!
    assert len(closure["version_conflicts"]) == 1
    assert closure["version_conflicts"][0]["dependency"] == "gamma"
    # beta requires R >= 4.6.0 vs target 4.5.0 -> R incompatibility!
    assert len(closure["r_incompatibilities"]) == 1
    assert closure["r_incompatibilities"][0]["owner"] == "beta"
    # Matrix >= 1.5-0 is a base/recommended pkg -> flagged as unverified, NOT silently assumed ok!
    assert len(closure["unverified_base_constraints"]) == 1
    assert closure["unverified_base_constraints"][0]["dependency"] == "Matrix"


def test_parse_dependency_constraints_flags_unsupported_conditions() -> None:
    items, unres = _MOD.parse_dependency_constraints(
        "R (>= 4.1), foo (>= 1.0-2), bar [windows]", field="Depends"
    )
    assert [i["package"] for i in items] == ["R", "foo"]
    assert items[1]["operator"] == ">="
    assert items[1]["required_version"] == "1.0-2"
    assert len(unres) == 1
    assert "bar [windows]" in unres[0]["raw_expression"]


def test_canonical_output_is_byte_identical_across_volatile_metadata() -> None:
    raw = b"Package: demo\nVersion: 1.0.0\nLicense: MIT\nNeedsCompilation: no\n"
    r1 = _MOD.build_snapshot_provenance_record(
        requested_date="2026-01-29",
        resolved_date="2026-01-29",
        exact_match=True,
        raw_packages_bytes=raw,
        target_pkgs=["demo"],
        retrieval_metadata={"retrieved_at_utc": "2026-12-31T01:00:00Z", "etag": "aaa"},
    )
    r2 = _MOD.build_snapshot_provenance_record(
        requested_date="2026-01-29",
        resolved_date="2026-01-29",
        exact_match=True,
        raw_packages_bytes=raw,
        target_pkgs=["demo"],
        retrieval_metadata={"retrieved_at_utc": "2026-12-31T09:59:59Z", "etag": "bbb"},
    )
    assert r1["canonical_data"] == r2["canonical_data"]
    assert r1["canonical_sha256"] == r2["canonical_sha256"]
    assert r1["retrieval_metadata"] != r2["retrieval_metadata"]


def test_classify_binary_head_headers() -> None:
    assert (
        _MOD.classify_binary_head_headers(
            {"x-package-type": "binary", "x-package-binary-tag": "4.5-noble-arm64"},
            http_status=200,
        )
        == "confirmed_binary"
    )
    assert (
        _MOD.classify_binary_head_headers({"x-package-type": "source"}, http_status=200)
        == "confirmed_source_fallback"
    )
    assert _MOD.classify_binary_head_headers({}, http_status=200) == "unknown_unverified"
    assert (
        _MOD.classify_binary_head_headers({"x-package-type": "binary"}, http_status=404)
        == "unknown_unverified"
    )


def test_resolve_nearest_earlier_snapshot() -> None:
    tx = [{"date": "2026-01-28T00:00:00Z", "id": 1}, {"date": "2026-01-30T00:00:00Z", "id": 2}]
    res = _MOD.resolve_nearest_earlier_snapshot("2026-01-29", tx)
    assert res is not None
    assert res["resolved_date"] == "2026-01-28"
    assert res["exact_match"] is False
