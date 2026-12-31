"""Read-only repository inspection interface (never executes untrusted repo code)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable

from scientist_bot.core.hashing import sha256_file

_EXCLUDED_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".pytest_cache"}


@dataclass(frozen=True)
class RepoInspectionSummary:
    """Static inventory of a local repository directory."""

    root_name: str
    file_count: int
    files: list[str] = field(default_factory=list)
    config_files: list[str] = field(default_factory=list)
    python_files: list[str] = field(default_factory=list)
    file_hashes: dict[str, str] = field(default_factory=dict)


@runtime_checkable
class RepoInspector(Protocol):
    """Read-only inspector for scientific code repositories."""

    def inspect(self, repo_path: Path, *, max_files: int = 500) -> RepoInspectionSummary:
        """Inspect a repository without executing any code inside it."""
        ...


class StaticSafeRepoInspector:
    """Pure static filesystem inventory that skips symlinks and never executes code."""

    _CONFIG_SUFFIXES: frozenset[str] = frozenset(
        {".yaml", ".yml", ".json", ".toml", ".ini", ".cfg"}
    )

    def inspect(self, repo_path: Path, *, max_files: int = 500) -> RepoInspectionSummary:
        root = repo_path.resolve()
        if not root.is_dir():
            raise FileNotFoundError(f"repository directory does not exist: {repo_path}")

        files: list[str] = []
        config_files: list[str] = []
        python_files: list[str] = []
        file_hashes: dict[str, str] = {}

        for item in sorted(root.rglob("*")):
            if len(files) >= max_files:
                break
            if item.is_symlink() or not item.is_file():
                continue
            rel = item.relative_to(root)
            if any(part in _EXCLUDED_DIRS for part in rel.parts):
                continue
            posix = rel.as_posix()
            files.append(posix)
            if item.suffix.lower() in self._CONFIG_SUFFIXES:
                config_files.append(posix)
            if item.suffix.lower() == ".py":
                python_files.append(posix)
            file_hashes[posix] = sha256_file(item)

        return RepoInspectionSummary(
            root_name=root.name,
            file_count=len(files),
            files=files,
            config_files=config_files,
            python_files=python_files,
            file_hashes=file_hashes,
        )
