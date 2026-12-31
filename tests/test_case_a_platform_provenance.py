"""Offline unit tests for scripts/query_case_a_platform_provenance.py (no network calls)."""

from __future__ import annotations

import importlib.util
import urllib.request
from pathlib import Path

import pytest

_SCRIPT_PATH = (
    Path(__file__).resolve().parents[1] / "scripts" / "query_case_a_platform_provenance.py"
)
_SPEC = importlib.util.spec_from_file_location("query_case_a_platform_provenance", _SCRIPT_PATH)
assert _SPEC is not None and _SPEC.loader is not None
_MOD = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(_MOD)


def test_classify_ppm_head_confirmed_binary_and_source() -> None:
    status, reason = _MOD.classify_ppm_head_result(
        http_status=200,
        headers={
            "X-Package-Type": "binary",
            "X-Package-Binary-Tag": "4.5-noble-arm64",
        },
    )
    assert status == "confirmed_binary"
    assert "4.5-noble-arm64" in reason

    src_status, _ = _MOD.classify_ppm_head_result(
        http_status=200,
        headers={"x-package-type": "source"},
    )
    assert src_status == "confirmed_source"


@pytest.mark.parametrize(
    ("bad_tag", "expected_substr"),
    [
        ("4.4-noble-arm64", "r_minor="),
        ("4.5-jammy-arm64", "distro="),
        ("4.5-noble-amd64", "arch="),
        ("noble-arm64", "malformed"),
        ("4.5-noble-arm64-extra", "malformed"),
    ],
)
def test_classify_ppm_head_rejects_incorrect_binary_tags(
    bad_tag: str, expected_substr: str
) -> None:
    status, reason = _MOD.classify_ppm_head_result(
        http_status=200,
        headers={"x-package-type": "binary", "x-package-binary-tag": bad_tag},
    )
    assert status == "unknown"
    assert expected_substr in reason


def test_classify_ppm_head_missing_headers_errors_and_http_status() -> None:
    # Missing X-Package-Type
    s1, r1 = _MOD.classify_ppm_head_result(http_status=200, headers={})
    assert s1 == "unknown"
    assert "X-Package-Type" in r1

    # Binary without X-Package-Binary-Tag
    s2, r2 = _MOD.classify_ppm_head_result(http_status=200, headers={"x-package-type": "binary"})
    assert s2 == "unknown"
    assert "X-Package-Binary-Tag" in r2

    # 404, 302, 500 must NEVER be treated as source fallback
    for code in (301, 302, 404, 500, 503):
        sc, rc = _MOD.classify_ppm_head_result(
            http_status=code,
            headers={"x-package-type": "source"},
        )
        assert sc == "unknown"
        assert str(code) in rc

    # Network / timeout error with no status
    se, re_ = _MOD.classify_ppm_head_result(
        http_status=None, headers={}, error="TimeoutError: timed out"
    )
    assert se == "unknown"
    assert "TimeoutError" in re_


def test_redirect_handler_records_chain_preserves_head_and_rejects_http() -> None:
    handler = _MOD._RedirectRecordingHandler()
    req = urllib.request.Request(
        "https://packagemanager.posit.co/cran/2026-01-29/bin/linux/noble-aarch64/4.5/src/contrib/a_1.0.tar.gz",
        method="HEAD",
        headers={"User-Agent": "R/4.5.0"},
    )
    new_req = handler.redirect_request(
        req,
        None,
        302,
        "Found",
        {},
        "https://cdn.example.org/a_1.0.tar.gz",
    )
    assert new_req is not None
    assert new_req.get_method() == "HEAD"
    assert len(handler.redirects) == 1
    assert handler.redirects[0]["status"] == 302
    assert handler.redirects[0]["to_url"] == "https://cdn.example.org/a_1.0.tar.gz"

    with pytest.raises(ValueError, match="Only HTTPS"):
        handler.redirect_request(req, None, 302, "Found", {}, "http://insecure.example.org/a")


def test_ppm_manifest_canonical_hash_ignores_volatile_metadata() -> None:
    base_kwargs = {
        "snapshot_date": "2026-01-29",
        "binary_endpoint_base": _MOD.DEFAULT_PPM_BINARY_BASE,
        "source_packages_sha256": "a" * 64,
        "source_canonical_sha256": "b" * 64,
        "package_versions": {"glmnet": "4.1-10", "pROC": "1.19.0.1"},
    }
    m1 = _MOD.build_ppm_binary_manifest(
        **base_kwargs,
        head_results={
            "glmnet": {
                "http_status": 200,
                "headers": {
                    "x-package-type": "binary",
                    "x-package-binary-tag": "4.5-noble-arm64",
                    "date": "Thu, 31 Dec 2026 10:00:00 GMT",
                    "etag": '"111"',
                },
                "final_url": f"{_MOD.DEFAULT_PPM_BINARY_BASE}glmnet_4.1-10.tar.gz",
                "redirects": [],
                "retrieved_at_utc": "2026-12-31T10:00:00+00:00",
                "error": None,
            },
            "pROC": {
                "http_status": 404,
                "headers": {"date": "Thu, 31 Dec 2026 10:00:00 GMT"},
                "final_url": f"{_MOD.DEFAULT_PPM_BINARY_BASE}pROC_1.19.0.1.tar.gz",
                "redirects": [],
                "retrieved_at_utc": "2026-12-31T10:00:00+00:00",
                "error": "HTTPError 404: Not Found",
            },
        },
    )
    m2 = _MOD.build_ppm_binary_manifest(
        **base_kwargs,
        head_results={
            "glmnet": {
                "http_status": 200,
                "headers": {
                    "x-package-type": "binary",
                    "x-package-binary-tag": "4.5-noble-arm64",
                    "date": "Fri, 01 Jan 2027 00:00:00 GMT",
                    "etag": '"999"',
                },
                "final_url": f"{_MOD.DEFAULT_PPM_BINARY_BASE}glmnet_4.1-10.tar.gz",
                "redirects": [],
                "retrieved_at_utc": "2027-01-01T00:00:00+00:00",
                "error": None,
            },
            "pROC": {
                "http_status": 404,
                "headers": {"date": "Fri, 01 Jan 2027 00:00:00 GMT"},
                "final_url": f"{_MOD.DEFAULT_PPM_BINARY_BASE}pROC_1.19.0.1.tar.gz",
                "redirects": [],
                "retrieved_at_utc": "2027-01-01T00:00:00+00:00",
                "error": "HTTPError 404: Not Found",
            },
        },
    )
    assert m1["canonical_sha256"] == m2["canonical_sha256"]
    assert m1["canonical_data"] == m2["canonical_data"]
    assert m1["canonical_data"]["counts"] == {
        "confirmed_binary": 1,
        "confirmed_source": 0,
        "unknown": 1,
    }
    assert m1["retrieval_metadata"] != m2["retrieval_metadata"]


def test_deb_version_selection_and_epoch_tilde_ordering() -> None:
    assert _MOD.compare_deb_versions("8.5.0-2ubuntu10.6", "8.5.0-2ubuntu10") == 1
    assert _MOD.compare_deb_versions("1:1.0", "9.9.9") == 1
    assert _MOD.compare_deb_versions("1.0~rc1", "1.0") == -1
    assert _MOD.compare_deb_versions("4:13.2.0-7ubuntu1", "13.2.0-7ubuntu1") == 1

    indexes = [
        {
            "suite": "noble",
            "component": "main",
            "stanzas": [
                {
                    "Package": "libssl-dev",
                    "Architecture": "arm64",
                    "Version": "3.0.13-0ubuntu3",
                    "Depends": "libssl3t64 (= 3.0.13-0ubuntu3)",
                }
            ],
        },
        {
            "suite": "noble-updates",
            "component": "main",
            "stanzas": [
                {
                    "Package": "libssl-dev",
                    "Architecture": "arm64",
                    "Version": "3.0.13-0ubuntu3.7",
                    "Depends": "libssl3t64 (= 3.0.13-0ubuntu3.7)",
                }
            ],
        },
        {
            "suite": "noble-security",
            "component": "main",
            "stanzas": [
                {
                    "Package": "libssl-dev",
                    "Architecture": "amd64",
                    "Version": "9.9.9-wrongarch",
                }
            ],
        },
    ]
    res = _MOD.resolve_apt_package_candidates(indexes, "libssl-dev", expected_arch="arm64")
    assert res["status"] == "direct"
    assert res["selected"]["version"] == "3.0.13-0ubuntu3.7"
    assert res["selected"]["suite"] == "noble-updates"
    assert len(res["candidates"]) == 2  # amd64 stanza excluded


def test_apt_virtual_provides_ambiguous_and_missing_resolution() -> None:
    indexes = [
        {
            "suite": "noble",
            "component": "main",
            "stanzas": [
                {
                    "Package": "libfreetype-dev",
                    "Architecture": "arm64",
                    "Version": "2.13.2+dfsg-1build3",
                    "Provides": "libfreetype6-dev (= 2.13.2+dfsg-1build3)",
                    "Depends": "libfreetype6 (= 2.13.2+dfsg-1build3)",
                },
                {
                    "Package": "provider-a",
                    "Architecture": "arm64",
                    "Version": "1.0",
                    "Provides": "ambig-virtual",
                },
                {
                    "Package": "provider-b",
                    "Architecture": "arm64",
                    "Version": "2.0",
                    "Provides": "ambig-virtual",
                },
            ],
        }
    ]

    v_res = _MOD.resolve_apt_package_candidates(indexes, "libfreetype6-dev")
    assert v_res["status"] == "virtual_provides"
    assert v_res["selected"]["package"] == "libfreetype-dev"
    assert v_res["selected"]["provided_as"]["version"] == "2.13.2+dfsg-1build3"

    a_res = _MOD.resolve_apt_package_candidates(indexes, "ambig-virtual")
    assert a_res["status"] == "ambiguous_virtual"
    assert a_res["selected"] is None
    assert a_res["ambiguous_providers"] == ["provider-a", "provider-b"]

    m_res = _MOD.resolve_apt_package_candidates(indexes, "nonexistent-dev")
    assert m_res["status"] == "missing"
    assert m_res["selected"] is None


def test_deb822_snapshot_translation_and_release_sha256_parsing() -> None:
    assert (
        _MOD.translate_deb822_snapshot_url("http://archive.ubuntu.com/ubuntu", "20260129T000000Z")
        == "https://snapshot.ubuntu.com/ubuntu/20260129T000000Z"
    )
    assert (
        _MOD.translate_deb822_snapshot_url("http://security.ubuntu.com/ubuntu", "20260129T000000Z")
        == "https://snapshot.ubuntu.com/ubuntu/20260129T000000Z"
    )
    with pytest.raises(ValueError, match="Unsupported Ubuntu archive host"):
        _MOD.translate_deb822_snapshot_url("http://evil.example.com/ubuntu", "20260129T000000Z")
    with pytest.raises(ValueError, match="Invalid Ubuntu snapshot timestamp"):
        _MOD.translate_deb822_snapshot_url("http://archive.ubuntu.com/ubuntu", "2026-01-29")

    deb822 = _MOD.render_deb822_sources()
    assert "URIs: http://archive.ubuntu.com/ubuntu" in deb822
    assert "URIs: http://security.ubuntu.com/ubuntu" in deb822
    assert "Snapshot: 20260129T000000Z" in deb822
    assert "Architectures: arm64" in deb822

    rel_text = (
        "Origin: Ubuntu\n"
        "Suite: noble\n"
        "Codename: noble\n"
        "Date: Thu, 25 Apr 2024 15:10:33 UTC\n"
        "SHA256:\n"
        f" {'a' * 64} 12345 main/binary-arm64/Packages.gz\n"
        f" {'b' * 64} 67890 universe/binary-arm64/Packages.gz\n"
    )
    meta, sha_idx = _MOD.parse_release_metadata(rel_text)
    assert meta["Origin"] == "Ubuntu"
    assert meta["Codename"] == "noble"
    assert sha_idx["main/binary-arm64/Packages.gz"] == {"sha256": "a" * 64, "size": 12345}
