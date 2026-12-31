"""Persistent per-run directory storage with safe path enforcement and SHA-256 tracking."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .hashing import sha256_file
from .security import resolve_safe_path, validate_run_id

DEFAULT_RUNS_SUBDIR = ".scientist-bot/runs"
RUN_SUBDIRECTORIES = ("inputs", "paper", "workspace", "artifacts", "logs", "reports")


def default_runs_dir() -> Path:
    """Return the default persistent runs directory.

    Honors ``SCIENTIST_BOT_RUNS_DIR`` when set, otherwise uses ``~/.scientist-bot/runs``.
    """
    override = os.environ.get("SCIENTIST_BOT_RUNS_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / DEFAULT_RUNS_SUBDIR


class RunStore:
    """Manages isolated, inspectable run directories under a base directory."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = (base_dir or default_runs_dir()).expanduser().resolve()

    def run_dir(self, run_id: str) -> Path:
        """Return the resolved path for ``run_id`` after safety validation."""
        safe_id = validate_run_id(run_id)
        return resolve_safe_path(self.base_dir, safe_id, field_name="run_id")

    def create_run(self, run_id: str) -> Path:
        """Create a fresh run directory layout; refuses to overwrite an existing run."""
        target = self.run_dir(run_id)
        if target.exists():
            raise FileExistsError(f"run directory already exists: {run_id}")
        target.mkdir(parents=True, exist_ok=False)
        for subdir in RUN_SUBDIRECTORIES:
            (target / subdir).mkdir(parents=True, exist_ok=False)
        return target

    def list_runs(self) -> list[str]:
        """List existing valid run IDs sorted lexicographically."""
        if not self.base_dir.is_dir():
            return []
        result: list[str] = []
        for entry in sorted(self.base_dir.iterdir()):
            if entry.is_dir():
                try:
                    validate_run_id(entry.name)
                except ValueError:
                    continue
                result.append(entry.name)
        return result

    def write_bytes(self, run_id: str, relative_path: str, content: bytes) -> tuple[Path, str]:
        """Write raw bytes safely inside a run directory and return ``(path, sha256)``."""
        root = self.run_dir(run_id)
        destination = resolve_safe_path(root, relative_path, field_name="artifact path")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
        return destination, sha256_file(destination)

    def write_text(self, run_id: str, relative_path: str, text: str) -> tuple[Path, str]:
        """Write UTF-8 text safely inside a run directory and return ``(path, sha256)``."""
        return self.write_bytes(run_id, relative_path, text.encode("utf-8"))

    def write_json(self, run_id: str, relative_path: str, payload: Any) -> tuple[Path, str]:
        """Write formatted, deterministic UTF-8 JSON inside a run directory."""
        text = json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=True, allow_nan=False)
        return self.write_text(run_id, relative_path, text + "\n")

    def read_json(self, run_id: str, relative_path: str) -> Any:
        """Read JSON from a validated relative path inside a run directory."""
        root = self.run_dir(run_id)
        source = resolve_safe_path(root, relative_path, field_name="artifact path")
        return json.loads(source.read_text(encoding="utf-8"))

    def exists(self, run_id: str, relative_path: str | None = None) -> bool:
        """Check whether a run directory or a specific relative file inside it exists."""
        root = self.run_dir(run_id)
        if relative_path is None:
            return root.is_dir()
        return resolve_safe_path(root, relative_path, field_name="artifact path").is_file()
