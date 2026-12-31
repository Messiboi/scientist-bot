"""Offline unit tests for scripts/query_ppm_provenance.py (no network calls)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

_SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "query_ppm_provenance.py"
_SPEC = importlib.util.spec_from_file_location("query_ppm_provenance", _SCRIPT_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)


def test_parse_dcf_and_runtime_closure_excludes_suggests() -> None:
    sample_dcf = """
Package: alpha
Version: 1.0.0
License: MIT + file LICENSE
NeedsCompilation: no
Depends: R (>= 4.1), stats
Imports: beta (>= 0.2),
  gamma
LinkingTo: rcpp_stub
Suggests: optional_only

Package: beta
Version: 0.2.1
License: GPL-2
NeedsCompilation: yes
Imports: Matrix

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
    assert list(parsed.keys()) == ["alpha", "beta", "gamma", "optional_only", "rcpp_stub"]

    closure = _MOD.resolve_runtime_closure(parsed, ["alpha"])
    assert set(closure["packages"].keys()) == {"alpha", "beta", "gamma", "rcpp_stub"}
    assert "optional_only" not in closure["packages"]
    assert closure["suggests_excluded_count"] == 1
    assert closure["suggests_excluded_sample"] == ["optional_only"]
    assert closure["missing_non_base"] == ["missing_pkg"]
    assert closure["compiled_count"] == 2
    assert closure["license_counts"] == {
        "GPL (>= 2)": 1,
        "GPL-2": 1,
        "MIT + file LICENSE": 2,
    }


def test_resolve_nearest_earlier_snapshot_distinguishes_exact_vs_fallback() -> None:
    tx_dates = [
        {"date": "2025-12-12T00:00:00Z", "id": 100},
        {"date": "2025-12-16T00:00:00Z", "id": 104},
        {"date": "2026-01-29T00:00:00Z", "id": 150},
        {"date": "2026-07-27T00:00:00Z", "id": 300},
    ]
    r1 = _MOD.resolve_nearest_earlier_snapshot("2025-12-15", tx_dates)
    assert r1 is not None
    assert r1["resolved_date"] == "2025-12-12"
    assert r1["exact_match"] is False
    assert r1["transaction_id"] == 100

    r2 = _MOD.resolve_nearest_earlier_snapshot("2026-01-29", tx_dates)
    assert r2 is not None
    assert r2["resolved_date"] == "2026-01-29"
    assert r2["exact_match"] is True
    assert r2["transaction_id"] == 150

    r3 = _MOD.resolve_nearest_earlier_snapshot("2026-07-28", tx_dates)
    assert r3 is not None
    assert r3["resolved_date"] == "2026-07-27"
    assert r3["exact_match"] is False
    assert r3["transaction_id"] == 300

    assert _MOD.resolve_nearest_earlier_snapshot("2020-01-01", tx_dates) is None


def test_sha256_bytes_deterministic() -> None:
    data = b"Package: demo\nVersion: 1.0\n"
    assert _MOD.sha256_bytes(data) == _MOD.sha256_bytes(data)
    assert len(_MOD.sha256_bytes(data)) == 64
