"""Reusable metadata-only Posit Package Manager (PPM) provenance query tool.

Guarantees:
- Queries public PPM metadata endpoints ONLY (JSON API & plain-text PACKAGES index).
- NEVER downloads package archives (.tar.gz, .tgz, .zip) or Docker image layers.
- Resolves requested dates against actual PPM transaction-dates (nearest-earlier rule)
  and records requested date separately from actual resolved snapshot date/transaction ID.
- Computes SHA-256 directly over raw PACKAGES metadata bytes.
- Separates hard runtime dependencies (Depends, Imports, LinkingTo) from optional Suggests.
- Produces deterministic, sorted JSON output.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_PPM_BASE = "https://packagemanager.posit.co"
BASE_R_PKGS = frozenset(
    {
        "R",
        "base",
        "boot",
        "class",
        "cluster",
        "codetools",
        "compiler",
        "datasets",
        "foreign",
        "graphics",
        "grDevices",
        "grid",
        "KernSmooth",
        "lattice",
        "MASS",
        "Matrix",
        "methods",
        "mgcv",
        "nlme",
        "nnet",
        "parallel",
        "rpart",
        "spatial",
        "splines",
        "stats",
        "stats4",
        "survival",
        "tcltk",
        "tools",
        "utils",
    }
)
DEFAULT_TARGET_PKGS = [
    "broom",
    "forcats",
    "fs",
    "glmnet",
    "glue",
    "pROC",
    "patchwork",
    "rsample",
    "tidyverse",
    "yardstick",
]
_CAPTURE_HEADER_KEYS = (
    "date",
    "etag",
    "last-modified",
    "content-length",
    "content-type",
    "cache-control",
    "x-rspm-snapshot-date",
    "x-package-manager-snapshot",
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_dcf_packages(text: str) -> dict[str, dict[str, str]]:
    """Parse CRAN/PPM plain-text PACKAGES DCF index into sorted package dicts."""
    packages: dict[str, dict[str, str]] = {}
    for block in re.split(r"\n\s*\n", text.strip()):
        if not block.strip():
            continue
        entry: dict[str, str] = {}
        last_key: str | None = None
        for line in block.splitlines():
            if not line.strip():
                continue
            if line[0].isspace() and last_key is not None:
                entry[last_key] = f"{entry[last_key]} {line.strip()}"
            elif ":" in line:
                key, val = line.split(":", 1)
                last_key = key.strip()
                entry[last_key] = val.strip()
        pkg_name = entry.get("Package")
        if pkg_name:
            packages[pkg_name] = entry
    return dict(sorted(packages.items()))


def parse_dep_names(raw: str | None) -> list[str]:
    """Extract sorted unique package names from a DCF Depends/Imports/LinkingTo/Suggests field."""
    if not raw:
        return []
    names: set[str] = set()
    for part in raw.split(","):
        tok = part.strip().split("(", 1)[0].strip()
        if tok:
            names.add(tok)
    return sorted(names)


def resolve_nearest_earlier_snapshot(
    requested_date: str, transaction_dates: list[dict[str, Any]]
) -> dict[str, Any] | None:
    """Apply PPM nearest-earlier resolution over ``transaction-dates`` API entries.

    Each entry is expected to hold ``date`` (YYYY-MM-DD or ISO timestamp) and
    ``id`` / ``transaction_id``. Returns ``None`` if no snapshot exists on or before
    ``requested_date``.
    """
    eligible: list[tuple[str, int | str | None, dict[str, Any]]] = []
    for item in transaction_dates:
        raw_date = str(item.get("date") or item.get("Date") or "")
        date_key = raw_date[:10]
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_key):
            continue
        if date_key <= requested_date:
            tx_id = item.get("id")
            if tx_id is None:
                tx_id = item.get("transaction_id")
            eligible.append((date_key, tx_id, item))
    if not eligible:
        return None
    # Pick latest date, breaking ties by highest integer transaction id if available.
    eligible.sort(key=lambda pair: (pair[0], int(pair[1]) if str(pair[1]).isdigit() else -1))
    best_date, best_tx, raw_item = eligible[-1]
    return {
        "requested_date": requested_date,
        "resolved_date": best_date,
        "exact_match": best_date == requested_date,
        "transaction_id": best_tx,
        "raw_entry": raw_item,
    }


def resolve_runtime_closure(
    dcf: dict[str, dict[str, str]],
    roots: list[str],
    *,
    base_pkgs: frozenset[str] = BASE_R_PKGS,
) -> dict[str, Any]:
    """Compute hard runtime closure (Depends, Imports, LinkingTo); keep Suggests separate."""
    resolved: dict[str, dict[str, Any]] = {}
    missing: set[str] = set()
    suggests_only: set[str] = set()
    queue = list(roots)

    while queue:
        pkg = queue.pop(0)
        if pkg in resolved or pkg in base_pkgs:
            continue
        info = dcf.get(pkg)
        if info is None:
            missing.add(pkg)
            continue
        deps = parse_dep_names(info.get("Depends"))
        imports = parse_dep_names(info.get("Imports"))
        linking_to = parse_dep_names(info.get("LinkingTo"))
        suggests = parse_dep_names(info.get("Suggests"))
        suggests_only.update(s for s in suggests if s not in base_pkgs)

        hard_deps = sorted(set(deps + imports + linking_to))
        resolved[pkg] = {
            "version": info.get("Version"),
            "license": info.get("License"),
            "needs_compilation": info.get("NeedsCompilation"),
            "depends": deps,
            "imports": imports,
            "linking_to": linking_to,
            "suggests": suggests,
        }
        for dep in hard_deps:
            if dep not in resolved and dep not in base_pkgs:
                queue.append(dep)

    resolved_sorted = dict(sorted(resolved.items()))
    suggests_not_required = sorted(suggests_only - set(resolved_sorted.keys()))
    license_counts: dict[str, int] = {}
    compiled_count = 0
    for rec in resolved_sorted.values():
        lic = rec["license"] or "UNSPECIFIED"
        license_counts[lic] = license_counts.get(lic, 0) + 1
        if rec["needs_compilation"] == "yes":
            compiled_count += 1

    return {
        "direct_roots": sorted(roots),
        "dependency_fields_used": ["Depends", "Imports", "LinkingTo"],
        "optional_field_tracked_separately": "Suggests",
        "package_count": len(resolved_sorted),
        "compiled_count": compiled_count,
        "missing_non_base": sorted(missing),
        "license_counts": dict(sorted(license_counts.items())),
        "suggests_excluded_count": len(suggests_not_required),
        "suggests_excluded_sample": suggests_not_required[:25],
        "packages": resolved_sorted,
    }


def _http_get_bytes(url: str, *, timeout: int = 30) -> tuple[int, dict[str, str], bytes, str]:
    if not url.startswith("https://"):
        raise ValueError(f"Only HTTPS metadata URLs are permitted: {url!r}")
    req = urllib.request.Request(  # noqa: S310
        url,
        headers={
            "User-Agent": "scientist-bot-metadata-preflight/0.1 (no-archive-download)",
            "Accept": "application/json, text/plain, */*",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
        raw = resp.read()
        hdrs = {
            k.lower(): v
            for k, v in resp.headers.items()
            if k.lower() in _CAPTURE_HEADER_KEYS or k.lower().startswith("x-")
        }
        return resp.status, dict(sorted(hdrs.items())), raw, resp.geturl()


def fetch_transaction_dates(base_url: str = DEFAULT_PPM_BASE) -> dict[str, Any]:
    """Query PPM's public transaction-dates endpoint for the ``cran`` repository."""
    for path in (
        "/__api__/repos/cran/transaction-dates",
        "/__api__/repos/1/transaction-dates",
    ):
        url = f"{base_url.rstrip('/')}{path}"
        try:
            status, hdrs, raw, final_url = _http_get_bytes(url)
            parsed = json.loads(raw.decode("utf-8"))
            if isinstance(parsed, list):
                return {
                    "status": status,
                    "url": url,
                    "final_url": final_url,
                    "headers": hdrs,
                    "raw_sha256": sha256_bytes(raw),
                    "entry_count": len(parsed),
                    "entries": parsed,
                }
        except (urllib.error.HTTPError, urllib.error.URLError, json.JSONDecodeError) as exc:
            last_error = f"{url}: {exc}"
            continue
    return {"status": "unavailable", "error": last_error}


def query_snapshot_metadata(
    *,
    requested_date: str,
    resolved_snapshot: dict[str, Any] | None,
    target_pkgs: list[str],
    base_url: str = DEFAULT_PPM_BASE,
    save_raw_dir: Path | None = None,
    check_arm64_binary: bool = True,
) -> dict[str, Any]:
    """Query PACKAGES metadata for one resolved snapshot and optionally ARM64 binary index."""
    query_ref = (
        str(resolved_snapshot["resolved_date"]) if resolved_snapshot is not None else requested_date
    )
    src_url = f"{base_url.rstrip('/')}/cran/{query_ref}/src/contrib/PACKAGES"
    retrieved_at = datetime.now(timezone.utc).isoformat()
    result: dict[str, Any] = {
        "requested_date": requested_date,
        "resolution": resolved_snapshot,
        "retrieved_at_utc": retrieved_at,
        "source_index_url": src_url,
        "parsing_method": "stdlib DCF paragraph parser (parse_dcf_packages)",
    }

    try:
        status, hdrs, raw, final_url = _http_get_bytes(src_url)
        raw_sha = sha256_bytes(raw)
        if save_raw_dir is not None:
            save_raw_dir.mkdir(parents=True, exist_ok=True)
            (save_raw_dir / f"cran_{query_ref}_src_PACKAGES").write_bytes(raw)
        dcf = parse_dcf_packages(raw.decode("utf-8", errors="strict"))
        result["http_status"] = status
        result["final_url"] = final_url
        result["response_headers"] = hdrs
        result["raw_bytes"] = len(raw)
        result["raw_sha256"] = raw_sha
        result["total_cran_packages"] = len(dcf)
        result["direct_packages"] = {
            p: {
                "version": dcf[p].get("Version") if p in dcf else None,
                "license": dcf[p].get("License") if p in dcf else None,
                "needs_compilation": dcf[p].get("NeedsCompilation") if p in dcf else None,
            }
            for p in sorted(target_pkgs)
        }
        result["runtime_closure"] = resolve_runtime_closure(dcf, target_pkgs)
    except Exception as exc:
        result["error"] = str(exc)
        return result

    if check_arm64_binary:
        arm64_urls = [
            f"{base_url.rstrip('/')}/cran/{query_ref}/bin/linux/noble-aarch64/4.5/src/contrib/PACKAGES",
            f"{base_url.rstrip('/')}/cran/{query_ref}/bin/linux/noble-aarch64/4.5/PACKAGES",
        ]
        arm64_checks: list[dict[str, Any]] = []
        for bin_url in arm64_urls:
            try:
                b_status, b_hdrs, b_raw, b_final = _http_get_bytes(bin_url)
                b_sha = sha256_bytes(b_raw)
                if save_raw_dir is not None:
                    safe_name = bin_url.rsplit("/", 2)[-2] + "_PACKAGES"
                    (save_raw_dir / f"noble_arm64_{query_ref}_{safe_name}").write_bytes(b_raw)
                b_dcf = parse_dcf_packages(b_raw.decode("utf-8", errors="strict"))
                bin_pkgs = sorted(p for p in result["runtime_closure"]["packages"] if p in b_dcf)
                arm64_checks.append(
                    {
                        "url": bin_url,
                        "final_url": b_final,
                        "http_status": b_status,
                        "headers": b_hdrs,
                        "raw_bytes": len(b_raw),
                        "raw_sha256": b_sha,
                        "total_binary_packages": len(b_dcf),
                        "closure_packages_present": len(bin_pkgs),
                        "closure_packages_missing": sorted(
                            set(result["runtime_closure"]["packages"]) - set(bin_pkgs)
                        ),
                        "direct_binary_versions": {
                            p: b_dcf[p].get("Version") if p in b_dcf else None
                            for p in sorted(target_pkgs)
                        },
                    }
                )
                break
            except Exception as exc:
                arm64_checks.append({"url": bin_url, "error": str(exc)})
        result["arm64_binary_check"] = arm64_checks
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Metadata-only PPM provenance resolver (no archive downloads)."
    )
    parser.add_argument(
        "--dates",
        nargs="+",
        default=["2025-12-15", "2026-01-29", "2026-07-28"],
        help="Requested snapshot dates (YYYY-MM-DD).",
    )
    parser.add_argument(
        "--save-raw-dir",
        type=Path,
        default=None,
        help="Optional directory OUTSIDE Git to save raw PACKAGES metadata bytes.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional path to write deterministic JSON provenance output.",
    )
    args = parser.parse_args(argv)

    tx_info = fetch_transaction_dates()
    tx_entries = tx_info.get("entries", []) if isinstance(tx_info.get("entries"), list) else []
    payload: dict[str, Any] = {
        "tool": "scripts/query_ppm_provenance.py",
        "metadata_only": True,
        "archives_downloaded": False,
        "transaction_dates_endpoint": {k: v for k, v in tx_info.items() if k != "entries"},
        "snapshots": {},
    }
    for req_date in args.dates:
        resolved = resolve_nearest_earlier_snapshot(req_date, tx_entries) if tx_entries else None
        payload["snapshots"][req_date] = query_snapshot_metadata(
            requested_date=req_date,
            resolved_snapshot=resolved,
            target_pkgs=DEFAULT_TARGET_PKGS,
            save_raw_dir=args.save_raw_dir,
        )

    rendered = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
