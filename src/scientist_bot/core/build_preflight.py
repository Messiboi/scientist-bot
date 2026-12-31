"""Build-preflight file verification and deterministic R package-closure comparison.

Security & integrity guarantees:
- Recomputes SHA-256 directly from actual repository bytes before authorizing any build.
- Rejects symlinks on every relative path component and refuses traversal outside ``repo_root``.
- Validates canonical JSON hashes embedded inside committed PPM and Ubuntu evidence manifests.
- Verifies ``.dockerignore`` enforces default-deny (``*``) and allowlists ONLY declared files.
- Compares expected 118-package snapshot closures deterministically against actual installed
  package inventories while keeping base/recommended R packages reported separately.
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from scientist_bot.core.hashing import sha256_bytes, sha256_canonical_json
from scientist_bot.core.input_snapshot import _assert_no_symlink_components, _read_regular_bytes
from scientist_bot.schemas.execution import (
    CASE_A_DIRECT_R_PACKAGES,
    CASE_A_EXPECTED_CLOSURE_COUNT,
    BuildAuthorizationManifest,
    BuildAuthorizationRecord,
    RuntimeBuildRecord,
    hash_build_manifest,
)

DEFAULT_MAX_PREFLIGHT_BYTES = 20 * 1024 * 1024
DEFAULT_BUILD_MANIFEST_REL_PATH = "docker/case_a/build_authorization_manifest.json"
DEFAULT_BUILD_AUTH_RECORD_REL_PATH = "docker/case_a/build_authorization_record.json"

BASE_AND_RECOMMENDED_R_PACKAGES: frozenset[str] = frozenset(
    {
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


def _read_repo_file_strict(
    repo_root: Path,
    rel_path: str,
    *,
    label: str,
    max_bytes: int = DEFAULT_MAX_PREFLIGHT_BYTES,
) -> tuple[bytes, str]:
    """Read a regular non-symlink file strictly inside ``repo_root`` and return bytes + SHA-256."""
    target = _assert_no_symlink_components(repo_root, rel_path, label=label)
    raw = _read_regular_bytes(target, label=label, max_bytes=max_bytes)
    return raw, sha256_bytes(raw)


def _verify_canonical_evidence_json(
    raw: bytes, *, label: str, expected_canonical_sha256: str
) -> tuple[dict[str, Any] | None, list[str]]:
    errors: list[str] = []
    try:
        parsed = json.loads(raw.decode("utf-8", errors="strict"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, [f"{label} is not valid UTF-8 JSON: {exc}"]
    if not isinstance(parsed, dict) or "canonical_data" not in parsed:
        return None, [f"{label} missing required 'canonical_data' object"]
    canonical_data = parsed["canonical_data"]
    recomputed = sha256_canonical_json(canonical_data)
    embedded = parsed.get("canonical_sha256")
    if embedded != recomputed:
        errors.append(
            f"{label} embedded canonical_sha256 ({embedded!r}) != recomputed ({recomputed!r})"
        )
    if recomputed != expected_canonical_sha256:
        errors.append(
            f"{label} canonical SHA-256 ({recomputed!r}) != manifest expected "
            f"({expected_canonical_sha256!r})"
        )
    return canonical_data, errors


def _verify_dockerignore_allowlist(raw: bytes, *, allowed_files: set[str]) -> list[str]:
    """Ensure ``.dockerignore`` starts with ``*`` and allowlists only declared files."""
    errors: list[str] = []
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        return [f".dockerignore is not valid UTF-8: {exc}"]
    lines = [
        ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")
    ]
    if not lines or lines[0] != "*":
        return [".dockerignore must begin with default-deny rule '*'"]
    allowlisted: set[str] = set()
    for line in lines[1:]:
        if not line.startswith("!"):
            errors.append(f".dockerignore contains unexpected non-allowlist rule: {line!r}")
            continue
        entry = line[1:].lstrip("/")
        if "*" in entry or "?" in entry or ".." in entry.split("/"):
            errors.append(f".dockerignore allowlist entry must be an exact path: {line!r}")
            continue
        allowlisted.add(entry)
    undeclared = sorted(allowlisted - allowed_files)
    if undeclared:
        errors.append(".dockerignore allowlists undeclared file(s): " + ", ".join(undeclared))
    missing = sorted(allowed_files - allowlisted)
    if missing:
        errors.append(".dockerignore omits declared build context file(s): " + ", ".join(missing))
    return errors


def load_persisted_build_authorization(
    repo_root: Path,
    *,
    manifest_rel_path: str = DEFAULT_BUILD_MANIFEST_REL_PATH,
    auth_record_rel_path: str = DEFAULT_BUILD_AUTH_RECORD_REL_PATH,
    max_bytes: int = DEFAULT_MAX_PREFLIGHT_BYTES,
) -> tuple[BuildAuthorizationManifest, BuildAuthorizationRecord]:
    """Strictly load persisted build manifest and authorization record from inside ``repo_root``."""
    m_raw, _m_sha = _read_repo_file_strict(
        repo_root, manifest_rel_path, label="build_authorization_manifest_path", max_bytes=max_bytes
    )
    a_raw, _a_sha = _read_repo_file_strict(
        repo_root,
        auth_record_rel_path,
        label="build_authorization_record_path",
        max_bytes=max_bytes,
    )
    persisted_manifest = BuildAuthorizationManifest.model_validate_json(
        m_raw.decode("utf-8", errors="strict")
    )
    persisted_auth = BuildAuthorizationRecord.model_validate_json(
        a_raw.decode("utf-8", errors="strict")
    )
    return persisted_manifest, persisted_auth


def verify_build_authorization_preflight(
    repo_root: Path,
    manifest: BuildAuthorizationManifest | None = None,
    auth_record: BuildAuthorizationRecord | None = None,
    *,
    manifest_rel_path: str = DEFAULT_BUILD_MANIFEST_REL_PATH,
    auth_record_rel_path: str = DEFAULT_BUILD_AUTH_RECORD_REL_PATH,
    ppm_binary_rel_path: str | None = None,
    ubuntu_apt_rel_path: str | None = None,
    ppm_source_packages_file: Path | None = None,
    max_bytes: int = DEFAULT_MAX_PREFLIGHT_BYTES,
) -> list[str]:
    """Verify persisted build authorization files AND actual repository file bytes on disk.

    In-memory ``manifest`` / ``auth_record`` arguments cannot bypass the persisted JSON files:
    both persisted artifacts are always loaded strictly from disk (rejecting symlinks and path
    traversal), parsed via Pydantic schemas, and compared canonically against any supplied objects.
    """
    errors: list[str] = []

    # 0. Load and bind to the actual persisted approval artifacts on disk.
    try:
        persisted_manifest, persisted_auth = load_persisted_build_authorization(
            repo_root,
            manifest_rel_path=manifest_rel_path,
            auth_record_rel_path=auth_record_rel_path,
            max_bytes=max_bytes,
        )
    except (OSError, ValueError, UnicodeDecodeError, ValidationError) as exc:
        return [f"persisted build authorization artifact verification failed: {exc}"]

    if manifest is not None and hash_build_manifest(manifest) != hash_build_manifest(
        persisted_manifest
    ):
        errors.append(
            "supplied BuildAuthorizationManifest does not match persisted file "
            f"{manifest_rel_path!r} (in-memory override rejected)"
        )
    if auth_record is not None and auth_record.model_dump() != persisted_auth.model_dump():
        errors.append(
            "supplied BuildAuthorizationRecord does not match persisted file "
            f"{auth_record_rel_path!r} (in-memory override rejected)"
        )

    # All subsequent checks run strictly against the persisted on-disk objects.
    manifest_checked = persisted_manifest
    auth_checked = persisted_auth
    errors.extend(auth_checked.validate_build_readiness(manifest_checked))

    # 1. Verify Dockerfile bytes directly from disk.
    try:
        _df_bytes, df_sha = _read_repo_file_strict(
            repo_root,
            manifest_checked.dockerfile_path,
            label="dockerfile_path",
            max_bytes=max_bytes,
        )
        if df_sha != manifest_checked.dockerfile_sha256:
            errors.append(
                f"Dockerfile SHA-256 mismatch: disk={df_sha!r} != "
                f"manifest={manifest_checked.dockerfile_sha256!r}"
            )
    except (OSError, ValueError) as exc:
        errors.append(f"Dockerfile verification failed: {exc}")

    # 2. Verify optional build script bytes directly from disk.
    if (
        manifest_checked.build_script_path is not None
        and manifest_checked.build_script_sha256 is not None
    ):
        try:
            _bs_bytes, bs_sha = _read_repo_file_strict(
                repo_root,
                manifest_checked.build_script_path,
                label="build_script_path",
                max_bytes=max_bytes,
            )
            if bs_sha != manifest_checked.build_script_sha256:
                errors.append(
                    f"build script SHA-256 mismatch: disk={bs_sha!r} != "
                    f"manifest={manifest_checked.build_script_sha256!r}"
                )
        except (OSError, ValueError) as exc:
            errors.append(f"build script verification failed: {exc}")

    # 3. Verify committed PPM binary evidence manifest & embedded source canonical hash.
    ppm_rel = ppm_binary_rel_path or manifest_checked.ppm_binary_manifest_path
    if not ppm_rel:
        errors.append("missing ppm_binary_manifest_path for byte-level evidence verification")
    else:
        try:
            ppm_raw, _ppm_file_sha = _read_repo_file_strict(
                repo_root, ppm_rel, label="ppm_binary_manifest_path", max_bytes=max_bytes
            )
            ppm_cd, ppm_errs = _verify_canonical_evidence_json(
                ppm_raw,
                label="ppm_binary_manifest",
                expected_canonical_sha256=manifest_checked.ppm_binary_manifest_sha256,
            )
            errors.extend(ppm_errs)
            if ppm_cd is not None:
                embedded_src = ppm_cd.get("source_canonical_sha256")
                if embedded_src != manifest_checked.ppm_source_canonical_sha256:
                    errors.append(
                        f"PPM binary manifest source_canonical_sha256 ({embedded_src!r}) != "
                        f"manifest.ppm_source_canonical_sha256 "
                        f"({manifest_checked.ppm_source_canonical_sha256!r})"
                    )
                if ppm_source_packages_file is not None:
                    raw_src_bytes = _read_regular_bytes(
                        ppm_source_packages_file, label="ppm_source_packages_file"
                    )
                    raw_src_sha = sha256_bytes(raw_src_bytes)
                    expected_raw_src = ppm_cd.get("source_packages_sha256")
                    if raw_src_sha != expected_raw_src:
                        errors.append(
                            f"raw PPM PACKAGES SHA-256 ({raw_src_sha!r}) != "
                            f"expected ({expected_raw_src!r})"
                        )
        except (OSError, ValueError) as exc:
            errors.append(f"PPM binary manifest verification failed: {exc}")

    # 4. Verify committed Ubuntu apt evidence manifest.
    apt_rel = ubuntu_apt_rel_path or manifest_checked.ubuntu_apt_manifest_path
    if not apt_rel:
        errors.append("missing ubuntu_apt_manifest_path for byte-level evidence verification")
    else:
        try:
            apt_raw, _apt_file_sha = _read_repo_file_strict(
                repo_root, apt_rel, label="ubuntu_apt_manifest_path", max_bytes=max_bytes
            )
            _apt_cd, apt_errs = _verify_canonical_evidence_json(
                apt_raw,
                label="ubuntu_apt_manifest",
                expected_canonical_sha256=manifest_checked.ubuntu_apt_manifest_sha256,
            )
            errors.extend(apt_errs)
        except (OSError, ValueError) as exc:
            errors.append(f"Ubuntu apt manifest verification failed: {exc}")

    # 5. Verify .dockerignore and exact declared build-context files.
    if manifest_checked.dockerignore_path and manifest_checked.dockerignore_sha256:
        try:
            di_raw, di_sha = _read_repo_file_strict(
                repo_root,
                manifest_checked.dockerignore_path,
                label="dockerignore_path",
                max_bytes=max_bytes,
            )
            if di_sha != manifest_checked.dockerignore_sha256:
                errors.append(
                    f".dockerignore SHA-256 mismatch: disk={di_sha!r} != "
                    f"manifest={manifest_checked.dockerignore_sha256!r}"
                )
            errors.extend(
                _verify_dockerignore_allowlist(
                    di_raw, allowed_files=set(manifest_checked.docker_build_context_files.keys())
                )
            )
        except (OSError, ValueError) as exc:
            errors.append(f".dockerignore verification failed: {exc}")

    for ctx_rel, expected_sha in sorted(manifest_checked.docker_build_context_files.items()):
        try:
            _ctx_raw, ctx_sha = _read_repo_file_strict(
                repo_root, ctx_rel, label=f"docker_build_context[{ctx_rel}]", max_bytes=max_bytes
            )
            if ctx_sha != expected_sha:
                errors.append(
                    f"build context file {ctx_rel!r} SHA-256 mismatch: disk={ctx_sha!r} != "
                    f"manifest={expected_sha!r}"
                )
        except (OSError, ValueError) as exc:
            errors.append(f"build context file {ctx_rel!r} verification failed: {exc}")

    return errors


def parse_installed_packages_csv(raw_bytes: bytes) -> list[dict[str, str]]:
    """Parse ``installed_packages.csv`` strictly (UTF-8, required columns, unique Package)."""
    try:
        text = raw_bytes.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise ValueError(f"installed_packages.csv contains invalid UTF-8: {exc}") from exc
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if reader.fieldnames is None:
        raise ValueError("installed_packages.csv is missing a header row")
    for req in ("Package", "Version"):
        if req not in reader.fieldnames:
            raise ValueError(f"installed_packages.csv missing required column: {req}")
    rows: list[dict[str, str]] = []
    seen: set[str] = set()
    for row in reader:
        pkg = (row.get("Package") or "").strip()
        ver = (row.get("Version") or "").strip()
        if not pkg or not ver:
            raise ValueError(f"installed_packages.csv has empty Package/Version row: {row!r}")
        if pkg in seen:
            raise ValueError(f"installed_packages.csv contains duplicate package: {pkg!r}")
        seen.add(pkg)
        rows.append(
            {
                "Package": pkg,
                "Version": ver,
                "Priority": (row.get("Priority") or "").strip().lower(),
                "License": (row.get("License") or "").strip(),
            }
        )
    return rows


def load_expected_ppm_packages(manifest_path: Path) -> dict[str, str]:
    """Load sorted ``{package: version}`` from the committed PPM canonical evidence JSON."""
    raw = _read_regular_bytes(manifest_path, label="ppm_binary_manifest")
    parsed = json.loads(raw.decode("utf-8", errors="strict"))
    cd = parsed["canonical_data"]
    recomputed = sha256_canonical_json(cd)
    if parsed.get("canonical_sha256") != recomputed:
        raise ValueError("PPM canonical evidence manifest hash check failed")
    pkgs = cd["packages"]
    return {name: str(info["version"]) for name, info in sorted(pkgs.items())}


def compare_installed_packages_to_manifest(
    expected_packages: dict[str, str],
    installed_rows: list[dict[str, str]],
    *,
    base_recommended_pkgs: frozenset[str] = BASE_AND_RECOMMENDED_R_PACKAGES,
) -> dict[str, Any]:
    """Deterministically compare expected closure vs actual installed package inventory."""
    installed_by_name = {row["Package"]: row for row in installed_rows}

    exact_matches: dict[str, str] = {}
    missing_packages: dict[str, str] = {}
    version_mismatches: dict[str, dict[str, str]] = {}
    unexpected_packages: dict[str, str] = {}
    base_recommended: dict[str, str] = {}

    for pkg in sorted(expected_packages):
        exp_ver = expected_packages[pkg]
        row = installed_by_name.get(pkg)
        if row is None:
            missing_packages[pkg] = exp_ver
        elif row["Version"] == exp_ver:
            exact_matches[pkg] = exp_ver
        else:
            version_mismatches[pkg] = {"expected": exp_ver, "installed": row["Version"]}

    for pkg in sorted(installed_by_name):
        if pkg in expected_packages:
            continue
        row = installed_by_name[pkg]
        if pkg in base_recommended_pkgs or row.get("Priority") in {"base", "recommended"}:
            base_recommended[pkg] = row["Version"]
        else:
            unexpected_packages[pkg] = row["Version"]

    counts = {
        "expected_total": len(expected_packages),
        "exact_matches": len(exact_matches),
        "missing": len(missing_packages),
        "version_mismatches": len(version_mismatches),
        "unexpected": len(unexpected_packages),
        "base_recommended": len(base_recommended),
    }
    return {
        "schema_version": 1,
        "counts": counts,
        "closure_exact_match": (
            counts["missing"] == 0
            and counts["version_mismatches"] == 0
            and counts["unexpected"] == 0
        ),
        "exact_matches": exact_matches,
        "missing_packages": missing_packages,
        "version_mismatches": version_mismatches,
        "unexpected_packages": unexpected_packages,
        "base_recommended_packages": base_recommended,
    }


def verify_runtime_build_evidence(
    record: RuntimeBuildRecord,
    *,
    repo_root: Path,
    installed_packages_file: Path,
    closure_report_file: Path,
    session_info_file: Path,
    manifest: BuildAuthorizationManifest | None = None,
    auth_record: BuildAuthorizationRecord | None = None,
    manifest_rel_path: str = DEFAULT_BUILD_MANIFEST_REL_PATH,
    auth_record_rel_path: str = DEFAULT_BUILD_AUTH_RECORD_REL_PATH,
    ppm_manifest_path: Path | None = None,
    required_direct_packages: tuple[str, ...] = CASE_A_DIRECT_R_PACKAGES,
) -> list[str]:
    """Recompute and bind post-build evidence to persisted approvals and actual file bytes.

    Enforces:
    - Loads persisted ``build_authorization_manifest.json`` and
      ``build_authorization_record.json`` strictly from ``repo_root`` (symlink-free, no traversal);
      rejects in-memory overrides that differ canonically from the persisted artifacts.
    - Persisted manifest status MUST be ``ready_for_build_approval`` and persisted auth status
      MUST be ``approved``; ``record`` MUST bind to those exact persisted artifacts.
    - Verifies actual ``sessionInfo.txt`` bytes (non-symlink, non-empty UTF-8) against
      ``record.session_info_sha256``.
    - PPM evidence path MUST match ``manifest.ppm_binary_manifest_path`` inside ``repo_root``
      with zero symlink components in any parent or leaf path segment.
    - Raw PPM file SHA-256 MUST match ``manifest.docker_build_context_files``.
    - Canonical PPM JSON SHA-256 MUST match ``manifest.ppm_binary_manifest_sha256`` and
      embedded ``source_canonical_sha256`` MUST match ``manifest.ppm_source_canonical_sha256``.
    - The 118-package closure count (``CASE_A_EXPECTED_CLOSURE_COUNT``) is immutable.
    - ``installed_packages_sha256`` and ``installed_closure_report_sha256`` MUST match actual
      disk bytes, and the closure report MUST canonically equal the recomputed comparison.
    """
    errors: list[str] = []

    # 0. Load persisted approval artifacts strictly from disk; block in-memory overrides.
    try:
        persisted_manifest, persisted_auth = load_persisted_build_authorization(
            repo_root,
            manifest_rel_path=manifest_rel_path,
            auth_record_rel_path=auth_record_rel_path,
        )
    except (OSError, ValueError, UnicodeDecodeError, ValidationError) as exc:
        return [f"persisted build authorization artifact verification failed: {exc}"]

    if manifest is not None and hash_build_manifest(manifest) != hash_build_manifest(
        persisted_manifest
    ):
        errors.append(
            "supplied BuildAuthorizationManifest does not match persisted file "
            f"{manifest_rel_path!r} (in-memory override rejected)"
        )
    if auth_record is not None and auth_record.model_dump() != persisted_auth.model_dump():
        errors.append(
            "supplied BuildAuthorizationRecord does not match persisted file "
            f"{auth_record_rel_path!r} (in-memory override rejected)"
        )

    manifest_checked = persisted_manifest
    auth_checked = persisted_auth

    errors.extend(
        record.validate_against_build(
            manifest=manifest_checked,
            auth_record=auth_checked,
            required_direct_packages=required_direct_packages,
        )
    )

    # Verify actual sessionInfo.txt bytes (reject missing, symlink, empty, invalid UTF-8, mismatch).
    try:
        si_bytes = _read_regular_bytes(session_info_file, label="session_info_file")
        if not si_bytes.strip():
            errors.append("session_info_file is empty")
        else:
            si_bytes.decode("utf-8", errors="strict")
        si_sha = sha256_bytes(si_bytes)
        if record.session_info_sha256 != si_sha:
            errors.append(
                f"session_info_sha256 mismatch: record={record.session_info_sha256!r} "
                f"!= disk={si_sha!r}"
            )
    except (OSError, ValueError, UnicodeDecodeError) as exc:
        errors.append(f"session_info_file verification failed: {exc}")

    if not manifest_checked.ppm_binary_manifest_path:
        errors.append("manifest.ppm_binary_manifest_path is required for post-build verification")
        return errors

    # Verify caller-supplied ppm_manifest_path (if any) cannot substitute an alternate file.
    if ppm_manifest_path is not None:
        try:
            rel_candidate = ppm_manifest_path.relative_to(repo_root)
            rel_posix = rel_candidate.as_posix()
        except ValueError:
            errors.append(
                f"ppm_manifest_path ({ppm_manifest_path}) escapes trusted repo_root ({repo_root})"
            )
            return errors
        if rel_posix != manifest_checked.ppm_binary_manifest_path:
            errors.append(
                f"ppm_manifest_path ({rel_posix!r}) does not match approved "
                f"manifest.ppm_binary_manifest_path ({manifest_checked.ppm_binary_manifest_path!r})"
            )
            return errors

    # Read exact approved PPM manifest bytes ONCE (symlink-free across every component).
    try:
        ppm_raw, ppm_file_sha = _read_repo_file_strict(
            repo_root,
            manifest_checked.ppm_binary_manifest_path,
            label="manifest.ppm_binary_manifest_path",
        )
    except (OSError, ValueError) as exc:
        errors.append(f"approved PPM manifest read failed: {exc}")
        return errors

    expected_raw_ctx_sha = manifest_checked.docker_build_context_files.get(
        manifest_checked.ppm_binary_manifest_path
    )
    if not expected_raw_ctx_sha:
        errors.append(
            "manifest.docker_build_context_files is missing raw SHA-256 for "
            f"{manifest_checked.ppm_binary_manifest_path!r}"
        )
    elif ppm_file_sha != expected_raw_ctx_sha:
        errors.append(
            f"approved PPM raw file SHA-256 mismatch: disk={ppm_file_sha!r} != "
            f"manifest.docker_build_context_files={expected_raw_ctx_sha!r}"
        )

    ppm_cd, ppm_errs = _verify_canonical_evidence_json(
        ppm_raw,
        label="approved_ppm_binary_manifest",
        expected_canonical_sha256=manifest_checked.ppm_binary_manifest_sha256,
    )
    errors.extend(ppm_errs)
    if ppm_cd is None:
        return errors

    embedded_src = ppm_cd.get("source_canonical_sha256")
    if embedded_src != manifest_checked.ppm_source_canonical_sha256:
        errors.append(
            f"approved PPM manifest source_canonical_sha256 ({embedded_src!r}) != "
            f"manifest.ppm_source_canonical_sha256 "
            f"({manifest_checked.ppm_source_canonical_sha256!r})"
        )

    raw_pkgs = ppm_cd.get("packages")
    if not isinstance(raw_pkgs, dict):
        errors.append("approved PPM manifest canonical_data is missing 'packages' dict")
        return errors
    expected_packages = {name: str(info["version"]) for name, info in sorted(raw_pkgs.items())}

    if len(expected_packages) != CASE_A_EXPECTED_CLOSURE_COUNT:
        errors.append(
            f"approved PPM manifest contains {len(expected_packages)} packages "
            f"(immutable requirement: {CASE_A_EXPECTED_CLOSURE_COUNT})"
        )

    try:
        inv_bytes = _read_regular_bytes(installed_packages_file, label="installed_packages_file")
        inv_sha = sha256_bytes(inv_bytes)
        if record.installed_packages_sha256 != inv_sha:
            errors.append(
                f"installed_packages_sha256 mismatch: record={record.installed_packages_sha256!r} "
                f"!= disk={inv_sha!r}"
            )
        installed_rows = parse_installed_packages_csv(inv_bytes)
        recomputed_cmp = compare_installed_packages_to_manifest(expected_packages, installed_rows)
    except (OSError, ValueError) as exc:
        errors.append(f"installed_packages.csv verification failed: {exc}")
        return errors

    if not recomputed_cmp["closure_exact_match"]:
        errors.append(
            f"recomputed package closure comparison failed: counts={recomputed_cmp['counts']}"
        )
    if record.package_comparison_summary != recomputed_cmp["counts"]:
        errors.append(
            "record.package_comparison_summary does not match recomputed comparison counts: "
            f"record={record.package_comparison_summary!r} != "
            f"recomputed={recomputed_cmp['counts']!r}"
        )

    try:
        rep_bytes = _read_regular_bytes(closure_report_file, label="closure_report_file")
        rep_sha = sha256_bytes(rep_bytes)
        if record.installed_closure_report_sha256 != rep_sha:
            errors.append(
                "installed_closure_report_sha256 mismatch: "
                f"record={record.installed_closure_report_sha256!r} != disk={rep_sha!r}"
            )
        parsed_report = json.loads(rep_bytes.decode("utf-8", errors="strict"))
        if sha256_canonical_json(parsed_report) != sha256_canonical_json(recomputed_cmp):
            errors.append(
                "closure report JSON does not match recomputed installed-package comparison"
            )
    except (OSError, ValueError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        errors.append(f"closure report verification failed: {exc}")

    return errors
