"""Reusable metadata-only Posit Package Manager (PPM) provenance & compatibility tool.

Guarantees:
- Queries public PPM metadata endpoints ONLY (JSON API, plain-text PACKAGES, HTTP HEAD).
- NEVER downloads package archives (.tar.gz, .tgz, .zip) or Docker image layers.
- Resolves requested dates against actual PPM transaction-dates (nearest-earlier rule).
- Parses structured dependency constraints (package, operator, version, field, condition)
  and validates package and R 4.5.0 version compatibility without guessing bundled
  base/recommended package versions.
- Separates deterministic ``canonical_data`` (+ ``canonical_sha256``) from volatile
  ``retrieval_metadata`` (timestamps, HTTP status, headers, URLs).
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
DEFAULT_TARGET_R_VERSION = "4.5.0"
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
    "x-package-type",
    "x-package-binary-tag",
    "x-repository-type",
)
_DEP_CONSTRAINT_RE = re.compile(
    r"^([A-Za-z][A-Za-z0-9._]*)\s*(?:\(\s*(>=|<=|==|>|<|!=)\s*([0-9][0-9A-Za-z._-]*)\s*\))?$"
)
_PLATFORM_HINT_RE = re.compile(r"\b(windows|win32|win64|macos|darwin|unix|linux|solaris)\b", re.I)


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


def parse_r_version_tuple(version: str) -> tuple[int, ...]:
    """Parse an R numeric version (`.` or `-` separators) into integer components."""
    cleaned = version.strip()
    if not re.fullmatch(r"\d+(?:[.-]\d+)*", cleaned):
        raise ValueError(f"Unsupported non-numeric R version string: {version!r}")
    return tuple(int(part) for part in re.split(r"[.-]", cleaned))


def compare_r_versions(actual: str, required: str) -> int:
    """Compare two R versions: returns -1 if actual < required, 0 if equal, +1 if >."""
    a = list(parse_r_version_tuple(actual))
    b = list(parse_r_version_tuple(required))
    max_len = max(len(a), len(b))
    a.extend([0] * (max_len - len(a)))
    b.extend([0] * (max_len - len(b)))
    if a < b:
        return -1
    if a > b:
        return 1
    return 0


def evaluate_version_constraint(actual: str, operator: str, required: str) -> bool:
    cmp = compare_r_versions(actual, required)
    if operator == ">=":
        return cmp >= 0
    if operator == ">":
        return cmp > 0
    if operator == "<=":
        return cmp <= 0
    if operator == "<":
        return cmp < 0
    if operator == "==":
        return cmp == 0
    if operator == "!=":
        return cmp != 0
    raise ValueError(f"Unsupported version comparison operator: {operator!r}")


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


def parse_dependency_constraints(
    raw: str | None, *, field: str
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    """Parse DCF dependency field preserving operator, version, field, and raw expression."""
    if not raw or not raw.strip():
        return [], []
    parsed: list[dict[str, Any]] = []
    unresolved_conditions: list[dict[str, str]] = []
    for part in raw.split(","):
        expr = part.strip()
        if not expr:
            continue
        platform_match = _PLATFORM_HINT_RE.search(expr)
        platform_cond = platform_match.group(1).lower() if platform_match else None
        match = _DEP_CONSTRAINT_RE.fullmatch(expr)
        if not match:
            unresolved_conditions.append(
                {
                    "field": field,
                    "raw_expression": expr,
                    "reason": "unsupported or conditional dependency syntax",
                }
            )
            continue
        pkg, op, req_ver = match.group(1), match.group(2), match.group(3)
        parsed.append(
            {
                "package": pkg,
                "operator": op,
                "required_version": req_ver,
                "raw_expression": expr,
                "field": field,
                "platform_condition": platform_cond,
            }
        )
    parsed.sort(key=lambda r: (r["field"], r["package"], r["raw_expression"]))
    unresolved_conditions.sort(key=lambda r: (r["field"], r["raw_expression"]))
    return parsed, unresolved_conditions


def parse_dep_names(raw: str | None) -> list[str]:
    """Extract sorted unique package names from a DCF dependency field."""
    constraints, _ = parse_dependency_constraints(raw, field="generic")
    return sorted({c["package"] for c in constraints})


def resolve_nearest_earlier_snapshot(
    requested_date: str, transaction_dates: list[dict[str, Any]]
) -> dict[str, Any] | None:
    """Apply PPM nearest-earlier resolution over ``transaction-dates`` API entries."""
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
    target_r_version: str = DEFAULT_TARGET_R_VERSION,
    base_pkgs: frozenset[str] = BASE_R_PKGS,
    known_base_versions: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Compute hard runtime closure and structured version/R compatibility report."""
    known_base = known_base_versions or {}
    resolved: dict[str, dict[str, Any]] = {}
    missing: set[str] = set()
    suggests_only: set[str] = set()
    all_constraints: list[tuple[str, dict[str, Any]]] = []
    unresolved_conditions: list[dict[str, str]] = []
    platform_restrictions: list[dict[str, str]] = []
    queue = list(roots)

    while queue:
        pkg = queue.pop(0)
        if pkg in resolved or pkg in base_pkgs:
            continue
        info = dcf.get(pkg)
        if info is None:
            missing.add(pkg)
            continue

        os_type = info.get("OS_type")
        if os_type:
            platform_restrictions.append({"package": pkg, "os_type": os_type})

        field_constraints: dict[str, list[dict[str, Any]]] = {}
        hard_dep_names: set[str] = set()
        for field in ("Depends", "Imports", "LinkingTo"):
            items, unres = parse_dependency_constraints(info.get(field), field=field)
            field_constraints[field.lower()] = items
            for u in unres:
                unresolved_conditions.append({"owner": pkg, **u})
            for item in items:
                all_constraints.append((pkg, item))
                if item["platform_condition"]:
                    platform_restrictions.append(
                        {
                            "package": pkg,
                            "field": field,
                            "condition": item["raw_expression"],
                        }
                    )
                dep_name = item["package"]
                if dep_name not in base_pkgs:
                    hard_dep_names.add(dep_name)

        suggests_items, _ = parse_dependency_constraints(info.get("Suggests"), field="Suggests")
        suggests_only.update(s["package"] for s in suggests_items if s["package"] not in base_pkgs)

        resolved[pkg] = {
            "version": info.get("Version"),
            "license": info.get("License"),
            "needs_compilation": info.get("NeedsCompilation"),
            "os_type": os_type,
            "depends": sorted({c["package"] for c in field_constraints["depends"]}),
            "imports": sorted({c["package"] for c in field_constraints["imports"]}),
            "linking_to": sorted({c["package"] for c in field_constraints["linkingto"]}),
            "suggests": sorted({c["package"] for c in suggests_items}),
            "constraints": (
                field_constraints["depends"]
                + field_constraints["imports"]
                + field_constraints["linkingto"]
            ),
        }
        for dep in sorted(hard_dep_names):
            if dep not in resolved and dep not in base_pkgs:
                queue.append(dep)

    # Validate every parsed constraint deterministically.
    satisfied_count = 0
    version_conflicts: list[dict[str, Any]] = []
    r_incompatibilities: list[dict[str, Any]] = []
    unverified_base_constraints: list[dict[str, Any]] = []

    for owner, c in sorted(
        all_constraints, key=lambda x: (x[0], x[1]["field"], x[1]["raw_expression"])
    ):
        dep_pkg = c["package"]
        op = c["operator"]
        req_ver = c["required_version"]
        if op is None or req_ver is None:
            continue
        if dep_pkg == "R":
            try:
                ok = evaluate_version_constraint(target_r_version, op, req_ver)
            except ValueError as exc:
                unresolved_conditions.append(
                    {
                        "owner": owner,
                        "field": c["field"],
                        "raw_expression": c["raw_expression"],
                        "reason": str(exc),
                    }
                )
                continue
            if ok:
                satisfied_count += 1
            else:
                r_incompatibilities.append(
                    {
                        "owner": owner,
                        "field": c["field"],
                        "constraint": c["raw_expression"],
                        "target_r_version": target_r_version,
                    }
                )
            continue

        if dep_pkg in base_pkgs:
            if dep_pkg in known_base:
                actual_ver = known_base[dep_pkg]
                ok = evaluate_version_constraint(actual_ver, op, req_ver)
                if ok:
                    satisfied_count += 1
                else:
                    version_conflicts.append(
                        {
                            "owner": owner,
                            "dependency": dep_pkg,
                            "field": c["field"],
                            "constraint": c["raw_expression"],
                            "actual_version": actual_ver,
                            "source": "known_base_versions",
                        }
                    )
            else:
                unverified_base_constraints.append(
                    {
                        "owner": owner,
                        "dependency": dep_pkg,
                        "field": c["field"],
                        "constraint": c["raw_expression"],
                        "reason": (
                            "bundled R 4.5.0 base/recommended version not verified "
                            "from image metadata"
                        ),
                    }
                )
            continue

        dep_entry = resolved.get(dep_pkg)
        if dep_entry is None or not dep_entry.get("version"):
            continue
        actual_ver = str(dep_entry["version"])
        try:
            ok = evaluate_version_constraint(actual_ver, op, req_ver)
        except ValueError as exc:
            unresolved_conditions.append(
                {
                    "owner": owner,
                    "field": c["field"],
                    "raw_expression": c["raw_expression"],
                    "reason": str(exc),
                }
            )
            continue
        if ok:
            satisfied_count += 1
        else:
            version_conflicts.append(
                {
                    "owner": owner,
                    "dependency": dep_pkg,
                    "field": c["field"],
                    "constraint": c["raw_expression"],
                    "actual_version": actual_ver,
                    "source": "cran_snapshot",
                }
            )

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
        "target_r_version": target_r_version,
        "dependency_fields_used": ["Depends", "Imports", "LinkingTo"],
        "optional_field_tracked_separately": "Suggests",
        "package_count": len(resolved_sorted),
        "compiled_count": compiled_count,
        "missing_non_base": sorted(missing),
        "constraints_evaluated_total": satisfied_count
        + len(version_conflicts)
        + len(r_incompatibilities),
        "constraints_satisfied": satisfied_count,
        "version_conflicts": version_conflicts,
        "r_incompatibilities": r_incompatibilities,
        "unverified_base_constraints": unverified_base_constraints,
        "platform_restrictions": sorted(
            platform_restrictions, key=lambda x: (x["package"], str(x))
        ),
        "unresolved_conditions": unresolved_conditions,
        "license_counts": dict(sorted(license_counts.items())),
        "suggests_excluded_count": len(suggests_not_required),
        "packages": resolved_sorted,
    }


def classify_binary_head_headers(headers: dict[str, str], *, http_status: int) -> str:
    """Classify ARM64 binary availability from HTTP HEAD metadata headers only."""
    if http_status != 200:
        return "unknown_unverified"
    pkg_type = headers.get("x-package-type", "").strip().lower()
    bin_tag = headers.get("x-package-binary-tag", "").strip().lower()
    if pkg_type == "binary" and "arm64" in bin_tag:
        return "confirmed_binary"
    if pkg_type == "source":
        return "confirmed_source_fallback"
    return "unknown_unverified"


def _http_request(
    url: str, *, method: str = "GET", timeout: int = 30, user_agent: str | None = None
) -> tuple[int, dict[str, str], bytes, str]:
    if not url.startswith("https://"):
        raise ValueError(f"Only HTTPS metadata URLs are permitted: {url!r}")
    ua = user_agent or "scientist-bot-metadata-preflight/0.2 (no-archive-download)"
    req = urllib.request.Request(  # noqa: S310
        url,
        method=method,
        headers={"User-Agent": ua, "Accept": "application/json, text/plain, */*"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
        raw = b"" if method == "HEAD" else resp.read()
        hdrs = {
            k.lower(): v
            for k, v in resp.headers.items()
            if k.lower() in _CAPTURE_HEADER_KEYS or k.lower().startswith("x-")
        }
        return resp.status, dict(sorted(hdrs.items())), raw, resp.geturl()


def build_snapshot_provenance_record(
    *,
    requested_date: str,
    resolved_date: str,
    exact_match: bool,
    raw_packages_bytes: bytes,
    target_pkgs: list[str],
    target_r_version: str = DEFAULT_TARGET_R_VERSION,
    retrieval_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Produce separate deterministic ``canonical_data`` (+ SHA-256) and volatile metadata."""
    dcf = parse_dcf_packages(raw_packages_bytes.decode("utf-8", errors="strict"))
    closure = resolve_runtime_closure(dcf, target_pkgs, target_r_version=target_r_version)
    canonical_data: dict[str, Any] = {
        "requested_date": requested_date,
        "resolved_date": resolved_date,
        "exact_match": exact_match,
        "raw_packages_sha256": sha256_bytes(raw_packages_bytes),
        "raw_packages_bytes": len(raw_packages_bytes),
        "total_cran_packages": len(dcf),
        "target_r_version": target_r_version,
        "direct_packages": {
            p: {
                "version": dcf[p].get("Version") if p in dcf else None,
                "license": dcf[p].get("License") if p in dcf else None,
                "needs_compilation": dcf[p].get("NeedsCompilation") if p in dcf else None,
            }
            for p in sorted(target_pkgs)
        },
        "runtime_closure": closure,
    }
    return {
        "canonical_data": canonical_data,
        "canonical_sha256": sha256_canonical_json(canonical_data),
        "retrieval_metadata": retrieval_metadata or {},
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Metadata-only PPM provenance & compatibility resolver (no archive downloads)."
    )
    parser.add_argument(
        "--raw-packages-file",
        type=Path,
        default=None,
        help="Offline mode: analyze an already-saved PACKAGES file without network access.",
    )
    parser.add_argument(
        "--date",
        default="2026-01-29",
        help="Snapshot date label for --raw-packages-file mode.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional path to write deterministic JSON output.",
    )
    args = parser.parse_args(argv)

    if args.raw_packages_file is not None:
        raw = args.raw_packages_file.read_bytes()
        payload = build_snapshot_provenance_record(
            requested_date=args.date,
            resolved_date=args.date,
            exact_match=True,
            raw_packages_bytes=raw,
            target_pkgs=DEFAULT_TARGET_PKGS,
            retrieval_metadata={"mode": "offline_cached_file", "file": args.raw_packages_file.name},
        )
    else:
        url = f"{DEFAULT_PPM_BASE}/cran/{args.date}/src/contrib/PACKAGES"
        status, hdrs, raw, final_url = _http_request(url)
        payload = build_snapshot_provenance_record(
            requested_date=args.date,
            resolved_date=args.date,
            exact_match=False,
            raw_packages_bytes=raw,
            target_pkgs=DEFAULT_TARGET_PKGS,
            retrieval_metadata={
                "mode": "live_metadata_query",
                "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
                "http_status": status,
                "url": url,
                "final_url": final_url,
                "headers": hdrs,
            },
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
