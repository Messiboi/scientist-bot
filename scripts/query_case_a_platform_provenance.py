"""Reproducible metadata-only ARM64 platform provenance verifier for Case A.

Guarantees:
- PPM binary check: HTTP HEAD requests ONLY against Posit Package Manager
  ``/cran/2026-01-29/bin/linux/noble-aarch64/4.5/src/contrib/`` — NEVER downloads
  response bodies or ``.tar.gz`` package archives.
- Ubuntu apt metadata check: reads ``Release`` and ``Packages.gz`` index metadata
  ONLY from ``https://snapshot.ubuntu.com/ubuntu/20260129T000000Z/`` (mapped from
  official Deb822 ``http://archive.ubuntu.com/ubuntu`` and
  ``http://security.ubuntu.com/ubuntu`` stanzas with ``Snapshot: 20260129T000000Z``)
  — NEVER downloads ``.deb`` files or executes ``apt``.
- Separates deterministic ``canonical_data`` (+ ``canonical_sha256``) from volatile
  ``retrieval_metadata`` (timestamps, HTTP response Date/ETag/headers).
- Keeps base/recommended R constraints such as ``Matrix (>= 1.0-6)`` explicitly
  unresolved until verified inside an approved image via ``packageVersion("Matrix")``.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import gzip
import hashlib
import importlib.util
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Reuse DCF/closure helpers from sibling scripts/query_ppm_provenance.py cleanly.
_PPM_SCRIPT = Path(__file__).resolve().parent / "query_ppm_provenance.py"
_PPM_SPEC = importlib.util.spec_from_file_location("query_ppm_provenance", _PPM_SCRIPT)
if _PPM_SPEC is None or _PPM_SPEC.loader is None:  # pragma: no cover
    raise RuntimeError(f"Unable to load sibling module: {_PPM_SCRIPT}")
_PPM_MOD = importlib.util.module_from_spec(_PPM_SPEC)
_PPM_SPEC.loader.exec_module(_PPM_MOD)

DEFAULT_SNAPSHOT_DATE = "2026-01-29"
DEFAULT_PPM_BINARY_BASE = (
    "https://packagemanager.posit.co/cran/2026-01-29/bin/linux/noble-aarch64/4.5/src/contrib/"
)
DEFAULT_PPM_USER_AGENT = "R/4.5.0 R (4.5.0 aarch64-unknown-linux-gnu aarch64 linux-gnu)"
EXPECTED_R_MINOR = "4.5"
EXPECTED_DISTRO = "noble"
EXPECTED_ARCH = "arm64"

DEFAULT_UBUNTU_SNAPSHOT_ID = "20260129T000000Z"
UBUNTU_SNAPSHOT_HOST = "snapshot.ubuntu.com"
UBUNTU_COMPONENTS: tuple[str, ...] = ("main", "universe")
UBUNTU_STANZAS: tuple[dict[str, Any], ...] = (
    {
        "name": "archive",
        "uri": "http://archive.ubuntu.com/ubuntu",
        "suites": ("noble", "noble-updates", "noble-backports"),
        "components": UBUNTU_COMPONENTS,
        "architecture": EXPECTED_ARCH,
        "snapshot": DEFAULT_UBUNTU_SNAPSHOT_ID,
    },
    {
        "name": "security",
        "uri": "http://security.ubuntu.com/ubuntu",
        "suites": ("noble-security",),
        "components": UBUNTU_COMPONENTS,
        "architecture": EXPECTED_ARCH,
        "snapshot": DEFAULT_UBUNTU_SNAPSHOT_ID,
    },
)
DEFAULT_TARGET_APT_PACKAGES: tuple[str, ...] = (
    "build-essential",
    "gfortran",
    "libcurl4-openssl-dev",
    "libfontconfig1-dev",
    "libfreetype6-dev",
    "libfribidi-dev",
    "libharfbuzz-dev",
    "libicu-dev",
    "libjpeg-dev",
    "libpng-dev",
    "libssl-dev",
    "libtiff-dev",
    "libxml2-dev",
    "pkg-config",
)

_MAX_DECOMPRESSED_PACKAGES_BYTES = 128 * 1024 * 1024
_PPM_CAPTURE_HEADERS = (
    "date",
    "server",
    "etag",
    "last-modified",
    "content-length",
    "content-type",
    "cache-control",
    "x-package-type",
    "x-package-binary-tag",
    "x-repository-type",
    "x-rspm-snapshot-date",
    "x-package-manager-snapshot",
)
_APT_CAPTURE_HEADERS = (
    "date",
    "server",
    "etag",
    "last-modified",
    "content-length",
    "content-type",
    "cache-control",
)
_RELEASE_META_KEYS = (
    "Origin",
    "Label",
    "Suite",
    "Version",
    "Codename",
    "Date",
    "Architectures",
    "Components",
    "Snapshots",
)
_PROVIDES_ITEM_RE = re.compile(
    r"^([a-z0-9][a-z0-9+.-]*)(?:\s*\(\s*=\s*([^)\s]+)\s*\))?$", re.IGNORECASE
)
_DEB_VERSION_RE = re.compile(r"^(?:(\d+):)?([A-Za-z0-9.+:~-]+?)(?:-([A-Za-z0-9+.~]+))?$")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_canonical_json(payload: Any) -> str:
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    ).encode("utf-8")
    return sha256_bytes(encoded)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _validate_https_url(url: str) -> None:
    if not url.startswith("https://"):
        raise ValueError(f"Only HTTPS metadata URLs are permitted: {url!r}")


class _RedirectRecordingHandler(urllib.request.HTTPRedirectHandler):
    """Record every redirect hop while preserving HTTP method (e.g., HEAD)."""

    def __init__(self) -> None:
        super().__init__()
        self.redirects: list[dict[str, Any]] = []

    def redirect_request(  # type: ignore[override]
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        _validate_https_url(newurl)
        self.redirects.append(
            {
                "status": code,
                "from_url": req.full_url,
                "to_url": newurl,
            }
        )
        new_req = urllib.request.Request(  # noqa: S310
            newurl,
            headers=dict(req.headers),
            method=req.get_method(),
        )
        return new_req


def _filter_headers(headers: Any, allowlist: tuple[str, ...]) -> dict[str, str]:
    result: dict[str, str] = {}
    for k, v in headers.items():
        kl = k.lower()
        if kl in allowlist or kl.startswith("x-package-") or kl.startswith("x-rspm-"):
            result[kl] = v
    return dict(sorted(result.items()))


def _http_head(
    url: str, *, timeout: int = 30, user_agent: str = DEFAULT_PPM_USER_AGENT
) -> dict[str, Any]:
    """Perform a single HTTP HEAD request without reading any response body."""
    _validate_https_url(url)
    handler = _RedirectRecordingHandler()
    opener = urllib.request.build_opener(handler)
    req = urllib.request.Request(  # noqa: S310
        url,
        method="HEAD",
        headers={"User-Agent": user_agent, "Accept": "*/*"},
    )
    retrieved_at = _utc_now_iso()
    try:
        with opener.open(req, timeout=timeout) as resp:
            hdrs = _filter_headers(resp.headers, _PPM_CAPTURE_HEADERS)
            return {
                "http_status": int(resp.status),
                "request_url": url,
                "final_url": resp.geturl(),
                "redirects": handler.redirects,
                "headers": hdrs,
                "retrieved_at_utc": retrieved_at,
                "error": None,
            }
    except urllib.error.HTTPError as exc:
        hdrs = _filter_headers(exc.headers, _PPM_CAPTURE_HEADERS) if exc.headers else {}
        return {
            "http_status": int(exc.code),
            "request_url": url,
            "final_url": exc.geturl() or url,
            "redirects": handler.redirects,
            "headers": hdrs,
            "retrieved_at_utc": retrieved_at,
            "error": f"HTTPError {exc.code}: {exc.reason}",
        }
    except Exception as exc:
        return {
            "http_status": None,
            "request_url": url,
            "final_url": None,
            "redirects": handler.redirects,
            "headers": {},
            "retrieved_at_utc": retrieved_at,
            "error": f"{type(exc).__name__}: {exc}",
        }


def _http_get_bytes(url: str, *, timeout: int = 60) -> dict[str, Any]:
    """Fetch HTTPS metadata bytes (Release or Packages.gz only — never .deb archives)."""
    _validate_https_url(url)
    if url.endswith((".deb", ".udeb", ".tar.gz", ".tgz", ".zip")):
        raise ValueError(f"Archive downloads are forbidden in metadata-only mode: {url!r}")
    handler = _RedirectRecordingHandler()
    opener = urllib.request.build_opener(handler)
    req = urllib.request.Request(  # noqa: S310
        url,
        method="GET",
        headers={
            "User-Agent": "scientist-bot-platform-provenance/0.1 (metadata-only)",
            "Accept": "*/*",
        },
    )
    retrieved_at = _utc_now_iso()
    with opener.open(req, timeout=timeout) as resp:
        data = resp.read()
        hdrs = _filter_headers(resp.headers, _APT_CAPTURE_HEADERS)
        return {
            "http_status": int(resp.status),
            "request_url": url,
            "final_url": resp.geturl(),
            "redirects": handler.redirects,
            "headers": hdrs,
            "retrieved_at_utc": retrieved_at,
            "bytes": data,
        }


# ---------------------------------------------------------------------------
# 1. PPM ARM64 Binary Verification (HTTP HEAD only)
# ---------------------------------------------------------------------------


def parse_ppm_binary_tag(tag: str | None) -> dict[str, str] | None:
    """Parse a PPM binary tag such as ``4.5-noble-arm64`` into components."""
    if not tag:
        return None
    cleaned = tag.strip().lower()
    parts = cleaned.split("-")
    if len(parts) != 3 or not all(parts):
        return None
    return {"r_minor": parts[0], "distro": parts[1], "arch": parts[2]}


def classify_ppm_head_result(
    *,
    http_status: int | None,
    headers: dict[str, str],
    expected_r_minor: str = EXPECTED_R_MINOR,
    expected_distro: str = EXPECTED_DISTRO,
    expected_arch: str = EXPECTED_ARCH,
    error: str | None = None,
) -> tuple[str, str]:
    """Classify PPM HEAD response as confirmed_binary, confirmed_source, or unknown.

    Strict rules:
    - Any error, missing status, or non-200 HTTP status is ``unknown`` (never source).
    - Missing or unrecognized ``X-Package-Type`` is ``unknown``.
    - ``X-Package-Type: binary`` requires a matching ``X-Package-Binary-Tag`` for the
      target R minor version, Ubuntu distro, and architecture (``arm64``/``aarch64``).
    - ``X-Package-Type: source`` returns ``confirmed_source``.
    """
    norm = {k.lower(): v for k, v in headers.items()}
    if error and http_status is None:
        return "unknown", f"request failed: {error}"
    if http_status != 200:
        return "unknown", f"non-200 HTTP status: {http_status}"

    pkg_type = norm.get("x-package-type", "").strip().lower()
    if not pkg_type:
        return "unknown", "missing X-Package-Type header"

    if pkg_type == "source":
        return "confirmed_source", "X-Package-Type is source"

    if pkg_type != "binary":
        return "unknown", f"unrecognized X-Package-Type: {pkg_type}"

    raw_tag = norm.get("x-package-binary-tag", "").strip()
    if not raw_tag:
        return "unknown", "missing X-Package-Binary-Tag header"

    parsed = parse_ppm_binary_tag(raw_tag)
    if parsed is None:
        return "unknown", f"malformed X-Package-Binary-Tag: {raw_tag}"

    expected_arches = {expected_arch.lower()}
    if expected_arch.lower() == "arm64":
        expected_arches.add("aarch64")

    mismatches: list[str] = []
    if parsed["r_minor"] != expected_r_minor.lower():
        mismatches.append(f"r_minor={parsed['r_minor']}!=expected:{expected_r_minor}")
    if parsed["distro"] != expected_distro.lower():
        mismatches.append(f"distro={parsed['distro']}!=expected:{expected_distro}")
    if parsed["arch"] not in expected_arches:
        mismatches.append(f"arch={parsed['arch']}!=expected:{expected_arch}")
    if mismatches:
        return "unknown", f"binary tag mismatch ({', '.join(mismatches)})"

    return "confirmed_binary", f"verified {raw_tag}"


def build_ppm_binary_manifest(
    *,
    snapshot_date: str,
    binary_endpoint_base: str,
    source_packages_sha256: str,
    source_canonical_sha256: str | None,
    package_versions: dict[str, str],
    head_results: dict[str, dict[str, Any]],
    unverified_base_constraints: list[dict[str, Any]] | None = None,
    expected_r_minor: str = EXPECTED_R_MINOR,
    expected_distro: str = EXPECTED_DISTRO,
    expected_arch: str = EXPECTED_ARCH,
) -> dict[str, Any]:
    """Assemble separate deterministic PPM binary manifest and volatile metadata."""
    base = (
        binary_endpoint_base if binary_endpoint_base.endswith("/") else (binary_endpoint_base + "/")
    )
    packages_canonical: dict[str, dict[str, Any]] = {}
    packages_retrieval: dict[str, dict[str, Any]] = {}
    counts = {"confirmed_binary": 0, "confirmed_source": 0, "unknown": 0}

    for pkg in sorted(package_versions):
        ver = package_versions[pkg]
        res = head_results.get(pkg)
        if res is None:
            http_status = None
            headers: dict[str, str] = {}
            err = "no HEAD response recorded"
            req_url = f"{base}{pkg}_{ver}.tar.gz"
            final_url = None
            redirects: list[dict[str, Any]] = []
            retrieved_at = None
        else:
            http_status = res.get("http_status")
            headers = {k.lower(): v for k, v in (res.get("headers") or {}).items()}
            err = res.get("error")
            req_url = res.get("request_url") or f"{base}{pkg}_{ver}.tar.gz"
            final_url = res.get("final_url")
            redirects = list(res.get("redirects") or [])
            retrieved_at = res.get("retrieved_at_utc")

        classification, reason = classify_ppm_head_result(
            http_status=http_status,
            headers=headers,
            expected_r_minor=expected_r_minor,
            expected_distro=expected_distro,
            expected_arch=expected_arch,
            error=err,
        )
        counts[classification] += 1

        packages_canonical[pkg] = {
            "version": ver,
            "request_url": req_url,
            "final_url": final_url,
            "redirect_count": len(redirects),
            "http_status": http_status,
            "x_package_type": headers.get("x-package-type"),
            "x_package_binary_tag": headers.get("x-package-binary-tag"),
            "classification": classification,
            "reason": reason,
        }
        packages_retrieval[pkg] = {
            "retrieved_at_utc": retrieved_at,
            "response_date": headers.get("date"),
            "redirects": redirects,
            "headers": dict(sorted(headers.items())),
            "error": err,
        }

    canonical_data: dict[str, Any] = {
        "schema_version": 1,
        "evidence_category": "ppm_arm64_binary_availability",
        "snapshot_date": snapshot_date,
        "binary_endpoint_base": base,
        "expected_binary_tag": {
            "r_minor": expected_r_minor,
            "distro": expected_distro,
            "arch": expected_arch,
        },
        "source_packages_sha256": source_packages_sha256,
        "source_canonical_sha256": source_canonical_sha256,
        "total_packages": len(packages_canonical),
        "counts": counts,
        "unverified_base_constraints": unverified_base_constraints
        if unverified_base_constraints is not None
        else [
            {
                "owner": "glmnet",
                "dependency": "Matrix",
                "field": "Depends",
                "constraint": "Matrix (>= 1.0-6)",
                "status": "unresolved_until_image_build",
                "required_build_time_check": 'packageVersion("Matrix")',
            }
        ],
        "packages": packages_canonical,
    }
    return {
        "canonical_data": canonical_data,
        "canonical_sha256": sha256_canonical_json(canonical_data),
        "retrieval_metadata": {
            "method": "HTTP_HEAD_ONLY",
            "user_agent": DEFAULT_PPM_USER_AGENT,
            "archive_bytes_downloaded": 0,
            "packages": packages_retrieval,
        },
    }


def verify_ppm_binary_availability(
    *,
    raw_packages_file: Path | None,
    snapshot_date: str = DEFAULT_SNAPSHOT_DATE,
    binary_endpoint_base: str = DEFAULT_PPM_BINARY_BASE,
    max_workers: int = 8,
    timeout: int = 30,
) -> dict[str, Any]:
    """Load the January 29 closure and probe every package via HTTP HEAD only."""
    if raw_packages_file is not None:
        raw_bytes = raw_packages_file.read_bytes()
        source_mode = "offline_cached_source_packages"
    else:
        src_url = f"https://packagemanager.posit.co/cran/{snapshot_date}/src/contrib/PACKAGES"
        resp = _http_get_bytes(src_url, timeout=60)
        raw_bytes = resp["bytes"]
        source_mode = "live_source_packages"

    src_record = _PPM_MOD.build_snapshot_provenance_record(
        requested_date=snapshot_date,
        resolved_date=snapshot_date,
        exact_match=True,
        raw_packages_bytes=raw_bytes,
        target_pkgs=_PPM_MOD.DEFAULT_TARGET_PKGS,
        retrieval_metadata={"mode": source_mode},
    )
    closure = src_record["canonical_data"]["runtime_closure"]
    pkg_versions = {pkg: info["version"] for pkg, info in sorted(closure["packages"].items())}
    unverified_base = [
        {
            **item,
            "status": "unresolved_until_image_build",
            "required_build_time_check": f'packageVersion("{item["dependency"]}")',
        }
        for item in closure["unverified_base_constraints"]
    ]

    base = (
        binary_endpoint_base if binary_endpoint_base.endswith("/") else (binary_endpoint_base + "/")
    )
    urls = {pkg: f"{base}{pkg}_{ver}.tar.gz" for pkg, ver in pkg_versions.items()}
    head_results: dict[str, dict[str, Any]] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        future_map = {
            pool.submit(_http_head, url, timeout=timeout, user_agent=DEFAULT_PPM_USER_AGENT): pkg
            for pkg, url in urls.items()
        }
        for fut in concurrent.futures.as_completed(future_map):
            pkg = future_map[fut]
            head_results[pkg] = fut.result()

    manifest = build_ppm_binary_manifest(
        snapshot_date=snapshot_date,
        binary_endpoint_base=base,
        source_packages_sha256=src_record["canonical_data"]["raw_packages_sha256"],
        source_canonical_sha256=src_record["canonical_sha256"],
        package_versions=pkg_versions,
        head_results=head_results,
        unverified_base_constraints=unverified_base,
    )
    manifest["retrieval_metadata"]["source_packages_mode"] = source_mode
    return manifest


# ---------------------------------------------------------------------------
# 2. Ubuntu Deb822 Snapshot Metadata Verification
# ---------------------------------------------------------------------------


def translate_deb822_snapshot_url(uri: str, snapshot_id: str) -> str:
    """Apply APT's documented ``Acquire::Snapshots::URI::Host`` translation rule.

    APT maps both ``http://archive.ubuntu.com/ubuntu`` and
    ``http://security.ubuntu.com/ubuntu`` to
    ``https://snapshot.ubuntu.com/ubuntu/<SNAPSHOTID>``.
    """
    parsed = urllib.parse.urlparse(uri)
    host = (parsed.hostname or "").lower()
    path = parsed.path.strip("/")
    if host not in {"archive.ubuntu.com", "security.ubuntu.com"}:
        raise ValueError(f"Unsupported Ubuntu archive host for Snapshot translation: {uri!r}")
    if not re.fullmatch(r"\d{8}T\d{6}Z", snapshot_id):
        raise ValueError(f"Invalid Ubuntu snapshot timestamp: {snapshot_id!r}")
    return f"https://{UBUNTU_SNAPSHOT_HOST}/{path}/{snapshot_id}"


def render_deb822_sources(
    stanzas: tuple[dict[str, Any], ...] = UBUNTU_STANZAS,
) -> str:
    """Render official Deb822 ``.sources`` configuration using the ``Snapshot:`` field."""
    blocks: list[str] = []
    for stanza in stanzas:
        lines = [
            "Types: deb",
            f"URIs: {stanza['uri']}",
            f"Suites: {' '.join(stanza['suites'])}",
            f"Components: {' '.join(stanza['components'])}",
            f"Architectures: {stanza['architecture']}",
            "Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg",
            f"Snapshot: {stanza['snapshot']}",
        ]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks) + "\n"


def parse_deb822_stanzas(text: str) -> list[dict[str, str]]:
    """Parse Deb822 stanzas (Release or Packages index) preserving folded fields."""
    stanzas: list[dict[str, str]] = []
    for block in re.split(r"\n\s*\n", text.strip()):
        if not block.strip():
            continue
        entry: dict[str, str] = {}
        last_key: str | None = None
        for line in block.splitlines():
            if not line.strip():
                continue
            if line[0].isspace() and last_key is not None:
                entry[last_key] = f"{entry[last_key]}\n{line.strip()}"
            elif ":" in line:
                key, val = line.split(":", 1)
                last_key = key.strip()
                entry[last_key] = val.strip()
        if entry:
            stanzas.append(entry)
    return stanzas


def parse_release_metadata(text: str) -> tuple[dict[str, str], dict[str, dict[str, Any]]]:
    """Extract key Release headers and SHA256 file entries."""
    stanzas = parse_deb822_stanzas(text)
    if not stanzas:
        return {}, {}
    header = stanzas[0]
    meta = {k: header[k] for k in _RELEASE_META_KEYS if k in header}
    sha256_entries: dict[str, dict[str, Any]] = {}
    raw_sha = header.get("SHA256", "")
    for line in raw_sha.splitlines():
        parts = line.split()
        if len(parts) == 3 and re.fullmatch(r"[0-9a-f]{64}", parts[0]):
            sha256_entries[parts[2]] = {"sha256": parts[0], "size": int(parts[1])}
    return meta, dict(sorted(sha256_entries.items()))


def parse_deb_provides(raw: str | None) -> list[dict[str, str | None]]:
    """Parse Debian/Ubuntu ``Provides`` field preserving versioned virtual aliases."""
    if not raw or not raw.strip():
        return []
    items: list[dict[str, str | None]] = []
    for part in raw.split(","):
        expr = part.strip()
        if not expr:
            continue
        match = _PROVIDES_ITEM_RE.fullmatch(expr)
        if match:
            items.append(
                {
                    "package": match.group(1),
                    "version": match.group(2),
                    "raw": expr,
                }
            )
        else:
            items.append({"package": expr.split()[0], "version": None, "raw": expr})
    items.sort(key=lambda x: (x["package"] or "", x["version"] or "", x["raw"] or ""))
    return items


def _dpkg_cmp_order(ch: str) -> int:
    if ch == "~":
        return -1
    if ch == "":
        return 0
    if ch.isalpha():
        return ord(ch)
    return ord(ch) + 256


def _dpkg_cmp_str(a: str, b: str) -> int:
    i = j = 0
    na, nb = len(a), len(b)
    while i < na or j < nb:
        while (i < na and not a[i].isdigit()) or (j < nb and not b[j].isdigit()):
            ca = a[i] if i < na else ""
            cb = b[j] if j < nb else ""
            if ca != cb:
                oa, ob = _dpkg_cmp_order(ca), _dpkg_cmp_order(cb)
                return -1 if oa < ob else 1
            if i < na:
                i += 1
            if j < nb:
                j += 1
        while i < na and a[i] == "0":
            i += 1
        while j < nb and b[j] == "0":
            j += 1
        da_start, db_start = i, j
        while i < na and a[i].isdigit():
            i += 1
        while j < nb and b[j].isdigit():
            j += 1
        da, db = a[da_start:i], b[db_start:j]
        if len(da) != len(db):
            return -1 if len(da) < len(db) else 1
        if da != db:
            return -1 if da < db else 1
    return 0


def compare_deb_versions(a: str, b: str) -> int:
    """Compare two Debian/Ubuntu version strings (dpkg Policy §5.6.12 ordering)."""
    ma = _DEB_VERSION_RE.fullmatch(a.strip())
    mb = _DEB_VERSION_RE.fullmatch(b.strip())
    if not ma or not mb:
        return -1 if a < b else (1 if a > b else 0)
    ea, ua, ra = int(ma.group(1) or 0), ma.group(2), ma.group(3) or ""
    eb, ub, rb = int(mb.group(1) or 0), mb.group(2), mb.group(3) or ""
    if ea != eb:
        return -1 if ea < eb else 1
    cu = _dpkg_cmp_str(ua, ub)
    if cu != 0:
        return cu
    return _dpkg_cmp_str(ra, rb)


def _split_dep_list(raw: str | None) -> list[str]:
    if not raw or not raw.strip():
        return []
    return [part.strip() for part in raw.split(",") if part.strip()]


def resolve_apt_package_candidates(
    indexes: list[dict[str, Any]],
    target_pkg: str,
    *,
    expected_arch: str = EXPECTED_ARCH,
) -> dict[str, Any]:
    """Resolve direct and virtual ``Provides`` candidates for one apt package."""
    allowed_arches = {expected_arch, "all"}
    direct_candidates: list[dict[str, Any]] = []
    virtual_candidates: list[dict[str, Any]] = []

    for idx in indexes:
        suite = idx["suite"]
        component = idx["component"]
        for stanza in idx["stanzas"]:
            pkg = stanza.get("Package")
            arch = stanza.get("Architecture")
            ver = stanza.get("Version")
            if not pkg or not ver or arch not in allowed_arches:
                continue
            provides = parse_deb_provides(stanza.get("Provides"))
            if pkg == target_pkg:
                direct_candidates.append(
                    {
                        "package": pkg,
                        "version": ver,
                        "architecture": arch,
                        "suite": suite,
                        "component": component,
                        "match_kind": "direct",
                        "provided_as": None,
                        "provides": provides,
                        "depends": _split_dep_list(stanza.get("Depends")),
                        "pre_depends": _split_dep_list(stanza.get("Pre-Depends")),
                    }
                )
            else:
                for p in provides:
                    if p["package"] == target_pkg:
                        virtual_candidates.append(
                            {
                                "package": pkg,
                                "version": ver,
                                "architecture": arch,
                                "suite": suite,
                                "component": component,
                                "match_kind": "virtual_provides",
                                "provided_as": p,
                                "provides": provides,
                                "depends": _split_dep_list(stanza.get("Depends")),
                                "pre_depends": _split_dep_list(stanza.get("Pre-Depends")),
                            }
                        )

    def _sort_key(cand: dict[str, Any]) -> tuple[Any, ...]:
        return (cand["suite"], cand["component"], cand["package"], cand["version"])

    def _pick_highest(cands: list[dict[str, Any]]) -> dict[str, Any]:
        best = cands[0]
        for c in cands[1:]:
            cmp = compare_deb_versions(c["version"], best["version"])
            if cmp > 0 or (cmp == 0 and _sort_key(c) < _sort_key(best)):
                best = c
        return best

    if direct_candidates:
        ordered = sorted(direct_candidates, key=_sort_key)
        selected = _pick_highest(ordered)
        return {
            "status": "direct",
            "selected": selected,
            "candidates": ordered,
            "ambiguous_providers": [],
        }

    if virtual_candidates:
        ordered = sorted(virtual_candidates, key=_sort_key)
        providers = sorted({c["package"] for c in ordered})
        if len(providers) == 1:
            selected = _pick_highest(ordered)
            return {
                "status": "virtual_provides",
                "selected": selected,
                "candidates": ordered,
                "ambiguous_providers": [],
            }
        return {
            "status": "ambiguous_virtual",
            "selected": None,
            "candidates": ordered,
            "ambiguous_providers": providers,
        }

    return {
        "status": "missing",
        "selected": None,
        "candidates": [],
        "ambiguous_providers": [],
    }


def _decompress_packages_gz(data: bytes) -> bytes:
    decompressed = gzip.decompress(data)
    if len(decompressed) > _MAX_DECOMPRESSED_PACKAGES_BYTES:
        raise ValueError(f"Decompressed Packages index exceeds limit ({len(decompressed)} bytes)")
    return decompressed


def build_apt_provenance_manifest(
    *,
    snapshot_id: str,
    target_packages: tuple[str, ...],
    suite_records: dict[str, dict[str, Any]],
    indexes: list[dict[str, Any]],
    retrieval_suites: dict[str, Any],
    stanzas: tuple[dict[str, Any], ...] = UBUNTU_STANZAS,
    architecture: str = EXPECTED_ARCH,
) -> dict[str, Any]:
    """Assemble separate deterministic Ubuntu apt manifest and volatile metadata."""
    resolved_packages: dict[str, dict[str, Any]] = {}
    counts = {
        "requested": len(target_packages),
        "direct": 0,
        "virtual_provides": 0,
        "ambiguous_virtual": 0,
        "missing": 0,
    }
    for pkg in sorted(target_packages):
        res = resolve_apt_package_candidates(indexes, pkg, expected_arch=architecture)
        counts[res["status"]] += 1
        resolved_packages[pkg] = res

    all_release_hashes_verified = all(
        comp["release_hash_verified"] is True
        for suite in suite_records.values()
        for comp in suite["components"].values()
    )

    canonical_data: dict[str, Any] = {
        "schema_version": 1,
        "evidence_category": "ubuntu_arm64_apt_metadata",
        "snapshot_id": snapshot_id,
        "architecture": architecture,
        "components": list(UBUNTU_COMPONENTS),
        "deb822_stanzas": [
            {
                "name": s["name"],
                "uri": s["uri"],
                "suites": list(s["suites"]),
                "components": list(s["components"]),
                "architecture": s["architecture"],
                "snapshot": s["snapshot"],
                "translated_snapshot_base": translate_deb822_snapshot_url(s["uri"], s["snapshot"]),
            }
            for s in stanzas
        ],
        "deb822_sources_text": render_deb822_sources(stanzas),
        "suites": dict(sorted(suite_records.items())),
        "summary": {
            **counts,
            "all_release_hashes_verified": all_release_hashes_verified,
        },
        "target_packages": resolved_packages,
    }
    return {
        "canonical_data": canonical_data,
        "canonical_sha256": sha256_canonical_json(canonical_data),
        "retrieval_metadata": {
            "method": "HTTP_GET_INDEX_METADATA_ONLY",
            "deb_bytes_downloaded": 0,
            "apt_executed": False,
            "suites": dict(sorted(retrieval_suites.items())),
        },
    }


def verify_ubuntu_apt_metadata(
    *,
    snapshot_id: str = DEFAULT_UBUNTU_SNAPSHOT_ID,
    target_packages: tuple[str, ...] = DEFAULT_TARGET_APT_PACKAGES,
    save_raw_dir: Path | None = None,
    timeout: int = 60,
) -> dict[str, Any]:
    """Query Ubuntu snapshot Release + Packages.gz metadata for all suites/components."""
    suite_records: dict[str, dict[str, Any]] = {}
    retrieval_suites: dict[str, Any] = {}
    indexes: list[dict[str, Any]] = []

    if save_raw_dir is not None:
        save_raw_dir.mkdir(parents=True, exist_ok=True)

    for stanza in UBUNTU_STANZAS:
        snap_base = translate_deb822_snapshot_url(stanza["uri"], snapshot_id)
        for suite in stanza["suites"]:
            rel_url = f"{snap_base}/dists/{suite}/Release"
            rel_resp = _http_get_bytes(rel_url, timeout=timeout)
            rel_bytes = rel_resp["bytes"]
            rel_sha = sha256_bytes(rel_bytes)
            if save_raw_dir is not None:
                (save_raw_dir / f"{suite}_Release").write_bytes(rel_bytes)
            rel_meta, sha_index = parse_release_metadata(rel_bytes.decode("utf-8", errors="strict"))

            comp_records: dict[str, dict[str, Any]] = {}
            comp_retrieval: dict[str, dict[str, Any]] = {}
            for component in stanza["components"]:
                rel_path = f"{component}/binary-{stanza['architecture']}/Packages.gz"
                pkg_url = f"{snap_base}/dists/{suite}/{rel_path}"
                pkg_resp = _http_get_bytes(pkg_url, timeout=timeout)
                pkg_gz = pkg_resp["bytes"]
                pkg_sha = sha256_bytes(pkg_gz)
                if save_raw_dir is not None:
                    (
                        save_raw_dir / f"{suite}_{component}_{stanza['architecture']}_Packages.gz"
                    ).write_bytes(pkg_gz)

                expected_entry = sha_index.get(rel_path)
                release_hash_verified = (
                    expected_entry is not None
                    and expected_entry["sha256"] == pkg_sha
                    and expected_entry["size"] == len(pkg_gz)
                )
                raw_text = _decompress_packages_gz(pkg_gz).decode("utf-8", errors="strict")
                parsed_stanzas = parse_deb822_stanzas(raw_text)
                indexes.append(
                    {
                        "suite": suite,
                        "component": component,
                        "stanzas": parsed_stanzas,
                    }
                )
                comp_records[component] = {
                    "release_relative_path": rel_path,
                    "url": pkg_url,
                    "raw_sha256": pkg_sha,
                    "raw_bytes": len(pkg_gz),
                    "release_declared_sha256": expected_entry["sha256"] if expected_entry else None,
                    "release_declared_bytes": expected_entry["size"] if expected_entry else None,
                    "release_hash_verified": release_hash_verified,
                    "stanza_count": len(parsed_stanzas),
                }
                comp_retrieval[component] = {
                    "retrieved_at_utc": pkg_resp["retrieved_at_utc"],
                    "http_status": pkg_resp["http_status"],
                    "final_url": pkg_resp["final_url"],
                    "redirects": pkg_resp["redirects"],
                    "headers": pkg_resp["headers"],
                }

            suite_records[suite] = {
                "deb822_source_uri": stanza["uri"],
                "snapshot_id": snapshot_id,
                "release_url": rel_url,
                "release_sha256": rel_sha,
                "release_bytes": len(rel_bytes),
                "release_metadata": rel_meta,
                "components": comp_records,
            }
            retrieval_suites[suite] = {
                "release": {
                    "retrieved_at_utc": rel_resp["retrieved_at_utc"],
                    "http_status": rel_resp["http_status"],
                    "final_url": rel_resp["final_url"],
                    "redirects": rel_resp["redirects"],
                    "headers": rel_resp["headers"],
                },
                "components": comp_retrieval,
            }

    return build_apt_provenance_manifest(
        snapshot_id=snapshot_id,
        target_packages=target_packages,
        suite_records=suite_records,
        indexes=indexes,
        retrieval_suites=retrieval_suites,
    )


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Metadata-only ARM64 platform provenance verifier for Case A "
            "(PPM HTTP HEAD + Ubuntu snapshot Release/Packages.gz only)."
        )
    )
    parser.add_argument(
        "--raw-packages-file",
        type=Path,
        default=None,
        help="Optional local cached PPM PACKAGES file for the 2026-01-29 closure.",
    )
    parser.add_argument(
        "--ppm-only",
        action="store_true",
        help="Run only the PPM HTTP HEAD binary availability verification.",
    )
    parser.add_argument(
        "--apt-only",
        action="store_true",
        help="Run only the Ubuntu snapshot ARM64 apt metadata verification.",
    )
    parser.add_argument(
        "--ppm-output",
        type=Path,
        default=None,
        help="Path to write full PPM availability manifest JSON (canonical + retrieval).",
    )
    parser.add_argument(
        "--ppm-canonical-output",
        type=Path,
        default=None,
        help="Path to write deterministic PPM canonical manifest JSON (no volatile metadata).",
    )
    parser.add_argument(
        "--apt-output",
        type=Path,
        default=None,
        help="Path to write full Ubuntu apt manifest JSON (canonical + retrieval).",
    )
    parser.add_argument(
        "--apt-canonical-output",
        type=Path,
        default=None,
        help="Path to write deterministic Ubuntu apt canonical manifest JSON.",
    )
    parser.add_argument(
        "--save-raw-dir",
        type=Path,
        default=None,
        help="Optional directory outside Git to retain raw Ubuntu Release/Packages.gz files.",
    )
    parser.add_argument(
        "--max-workers",
        type=int,
        default=8,
        help="Concurrent workers for lightweight PPM HTTP HEAD requests (default: 8).",
    )
    args = parser.parse_args(argv)

    run_ppm = not args.apt_only
    run_apt = not args.ppm_only
    summary: dict[str, Any] = {}

    if run_ppm:
        ppm_manifest = verify_ppm_binary_availability(
            raw_packages_file=args.raw_packages_file,
            max_workers=args.max_workers,
        )
        if args.ppm_output is not None:
            _write_json(args.ppm_output, ppm_manifest)
        if args.ppm_canonical_output is not None:
            _write_json(
                args.ppm_canonical_output,
                {
                    "canonical_data": ppm_manifest["canonical_data"],
                    "canonical_sha256": ppm_manifest["canonical_sha256"],
                },
            )
        summary["ppm"] = {
            "canonical_sha256": ppm_manifest["canonical_sha256"],
            "total_packages": ppm_manifest["canonical_data"]["total_packages"],
            "counts": ppm_manifest["canonical_data"]["counts"],
        }

    if run_apt:
        apt_manifest = verify_ubuntu_apt_metadata(save_raw_dir=args.save_raw_dir)
        if args.apt_output is not None:
            _write_json(args.apt_output, apt_manifest)
        if args.apt_canonical_output is not None:
            _write_json(
                args.apt_canonical_output,
                {
                    "canonical_data": apt_manifest["canonical_data"],
                    "canonical_sha256": apt_manifest["canonical_sha256"],
                },
            )
        summary["apt"] = {
            "canonical_sha256": apt_manifest["canonical_sha256"],
            "summary": apt_manifest["canonical_data"]["summary"],
        }

    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
