"""Static-only scientific repository intelligence analyzer.

Scans a local snapshot directory strictly read-only:
- NEVER imports, executes, evaluates, or installs repository code.
- Skips symlinks without following them.
- Detects and flags Git LFS pointer files.
- Enforces configurable file-count, individual-file-size, and total-byte limits.
- Records SHA-256 hashes for every inspected file.
- Gracefully reports optional-dependency gaps (e.g. PyYAML missing) without faking parses.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from scientist_bot.adapters.config_parsers import (
    ConfigParseError,
    OptionalDependencyError,
    parse_repository_file,
)
from scientist_bot.adapters.r_analyzer import analyze_r_file
from scientist_bot.adapters.repo_acquisition import RepoAcquisitionLimits, is_lfs_pointer
from scientist_bot.core.hashing import sha256_file
from scientist_bot.schemas.evidence import CodeEvidence
from scientist_bot.schemas.repository import (
    CodeSymbolRecord,
    DependencyDeclaration,
    ExtractedSetting,
    RepoAcquisitionRecord,
    RepositoryIntelligenceReport,
)

_IGNORED_DIRS = {".git", "__pycache__", ".venv", "venv", ".pytest_cache", ".ruff_cache"}
_PARSEABLE_SUFFIXES = {".py", ".r", ".json", ".toml", ".yaml", ".yml", ".ini", ".cfg", ".ipynb"}
_CONFIG_SUFFIXES = {".json", ".toml", ".yaml", ".yml", ".ini", ".cfg"}
_EXPERIMENT_SCRIPT_TOKENS = ("train", "eval", "run", "experiment", "main", "infer", "benchmark")


def analyze_repository_directory(
    repo_dir: Path,
    *,
    run_id: str,
    acquisition: RepoAcquisitionRecord | None = None,
    limits: RepoAcquisitionLimits | None = None,
    repository_url: str = "local://fixture",
    resolved_commit: str = "0" * 40,
) -> RepositoryIntelligenceReport:
    """Perform a complete, static, zero-execution intelligence scan of ``repo_dir``."""
    cfg_limits = limits or RepoAcquisitionLimits()
    root = repo_dir.resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"repository directory does not exist: {repo_dir}")

    files_inspected: list[str] = []
    file_hashes: dict[str, str] = {}
    config_files: list[str] = []
    experiment_scripts: list[str] = []
    entrypoint_candidates: list[CodeEvidence] = []
    all_settings: list[ExtractedSetting] = []
    all_symbols: list[CodeSymbolRecord] = []
    all_deps: list[DependencyDeclaration] = []
    warnings: list[str] = []
    limitations: list[str] = [
        "Static analysis only: dynamic imports, runtime monkey-patching, and computed "
        "expressions cannot be resolved without approved isolated execution.",
        "README text is never treated as proof of paper methodology or consumed configuration.",
    ]

    symlinks_seen: list[str] = []
    lfs_seen: list[str] = []
    oversized_seen: list[str] = []
    skipped_seen: list[str] = []
    total_bytes = 0

    for item in sorted(root.rglob("*")):
        try:
            rel = item.relative_to(root)
        except ValueError:
            continue
        if any(part in _IGNORED_DIRS for part in rel.parts):
            continue
        rel_posix = rel.as_posix()

        if item.is_symlink():
            symlinks_seen.append(rel_posix)
            warnings.append(f"Skipped symlink without following: {rel_posix}")
            continue
        if not item.is_file():
            continue

        if len(files_inspected) >= cfg_limits.max_files:
            skipped_seen.append(rel_posix)
            continue

        size = item.stat().st_size
        if size > cfg_limits.max_file_bytes:
            oversized_seen.append(rel_posix)
            warnings.append(f"Skipped oversized file ({size} bytes): {rel_posix}")
            continue
        if total_bytes + size > cfg_limits.max_total_bytes:
            oversized_seen.append(rel_posix)
            warnings.append(f"Skipped file exceeding total snapshot budget: {rel_posix}")
            continue

        raw_head = item.read_bytes()[:256]
        if is_lfs_pointer(raw_head):
            lfs_seen.append(rel_posix)
            warnings.append(f"Detected Git LFS pointer (not materialized): {rel_posix}")
            continue

        file_sha = sha256_file(item)
        files_inspected.append(rel_posix)
        file_hashes[rel_posix] = file_sha
        total_bytes += size

        suffix = item.suffix.lower()
        if suffix in _CONFIG_SUFFIXES:
            config_files.append(rel_posix)
        if suffix in {".py", ".r"}:
            stem_lower = item.stem.lower()
            if any(tok in stem_lower for tok in _EXPERIMENT_SCRIPT_TOKENS) or suffix == ".r":
                experiment_scripts.append(rel_posix)

        if suffix == ".py" and item.name == "setup.py":
            warnings.append(f"Untrusted setup script detected and NOT executed: {rel_posix}")
        if suffix in {".sh", ".bash"}:
            warnings.append(f"Shell script detected and NOT executed: {rel_posix}")

        if suffix == ".r":
            try:
                r_report = analyze_r_file(
                    item, relative_path=rel_posix, max_bytes=cfg_limits.max_file_bytes
                )
            except (OSError, ValueError) as exc:
                warnings.append(f"R static analysis error in {rel_posix}: {exc}")
                continue
            all_settings.extend(r_report.extracted_settings)
            all_symbols.extend(r_report.symbols)
            for pkg in r_report.packages:
                if pkg.usage_kind in {"library", "require", "listed_in_needed", "install_packages"}:
                    all_deps.append(
                        DependencyDeclaration(
                            name=pkg.package_name,
                            specifier="",
                            source_file=rel_posix,
                            line_locator=pkg.locator,
                            source_sha256=file_sha,
                        )
                    )
            for finding in r_report.methodology_findings:
                warnings.append(f"[R:{finding.severity}] {finding.title} ({finding.line_locator})")
            for sec in r_report.security_risks:
                warnings.append(f"[R-security:{sec.severity}] {sec.title} ({sec.line_locator})")
            warnings.extend(r_report.warnings)
            limitations.append(
                f"R file {rel_posix} inspected with r_lexical_static_v1 (subset; no R exec)."
            )
            continue

        if suffix in _PARSEABLE_SUFFIXES:
            try:
                parsed = parse_repository_file(item, rel_posix, file_sha)
            except OptionalDependencyError as exc:
                warnings.append(f"Optional parser unavailable for {rel_posix}: {exc}")
                continue
            except ConfigParseError as exc:
                warnings.append(f"Parse error in {rel_posix}: {exc}")
                continue

            all_settings.extend(parsed.settings)
            all_symbols.extend(parsed.symbols)
            all_deps.extend(parsed.dependencies)
            warnings.extend(parsed.warnings)

    for sym in all_symbols:
        if sym.kind == "entrypoint":
            entrypoint_candidates.append(
                CodeEvidence(
                    path=sym.file_path,
                    locator=sym.locator,
                    snippet=sym.detail or sym.name,
                )
            )

    if acquisition is None:
        effective_acq = RepoAcquisitionRecord(
            repository_url=repository_url,
            resolved_commit=resolved_commit,
            acquisition_method="local_fixture_readonly",
            acquired_at_utc=datetime.now(timezone.utc).isoformat(),
            file_count=len(files_inspected),
            total_bytes=total_bytes,
            symlinks_detected=sorted(symlinks_seen),
            lfs_pointers_detected=sorted(lfs_seen),
            oversized_files_skipped=sorted(oversized_seen),
            skipped_files=sorted(skipped_seen),
            warnings=list(warnings),
        )
    else:
        merged_warnings = list(dict.fromkeys([*acquisition.warnings, *warnings]))
        effective_acq = acquisition.model_copy(
            update={
                "symlinks_detected": sorted(
                    set(acquisition.symlinks_detected) | set(symlinks_seen)
                ),
                "lfs_pointers_detected": sorted(
                    set(acquisition.lfs_pointers_detected) | set(lfs_seen)
                ),
                "oversized_files_skipped": sorted(
                    set(acquisition.oversized_files_skipped) | set(oversized_seen)
                ),
                "skipped_files": sorted(set(acquisition.skipped_files) | set(skipped_seen)),
                "warnings": merged_warnings,
            }
        )

    def _by_kind(kind: str) -> list[CodeSymbolRecord]:
        return [s for s in all_symbols if s.kind == kind]

    seed_settings = [s for s in all_settings if s.category_hint == "seed"]

    return RepositoryIntelligenceReport(
        run_id=run_id,
        acquisition=effective_acq,
        files_inspected=sorted(files_inspected),
        file_hashes=dict(sorted(file_hashes.items())),
        entrypoint_candidates=entrypoint_candidates,
        experiment_scripts=sorted(experiment_scripts),
        config_files=sorted(config_files),
        dataset_loaders=_by_kind("dataset_ref"),
        preprocessing_refs=_by_kind("preprocessing_ref"),
        model_definitions=_by_kind("model_ref"),
        training_functions=_by_kind("training_fn"),
        inference_functions=_by_kind("inference_fn"),
        metric_definitions=_by_kind("metric_def"),
        checkpoint_refs=_by_kind("checkpoint_ref"),
        seed_settings=seed_settings,
        dependency_declarations=all_deps,
        extracted_settings=all_settings,
        symbols=all_symbols,
        warnings=list(dict.fromkeys(warnings)),
        limitations=limitations,
    )
