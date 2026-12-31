"""Safe, read-only public GitHub repository acquisition without executing repo code.

Security design:
- Accepts ONLY ``https://github.com/<owner>/<repo>[.git]`` (no credentials, no query,
  no fragments, no alternative hosts, no ``file://`` or SSH URLs).
- Validates refs and commit SHAs against option injection (leading ``-``) and traversal.
- Uses ``subprocess.run(..., shell=False)`` with explicit argument arrays and ``--``.
- Disables Git hooks, LFS smudge filters, system config, symlinks, and submodules.
- Inspects ``git ls-tree -r -z --long`` metadata BEFORE materializing files, enforcing
  max file count, max file byte size, and max total snapshot byte size.
- Detects Git LFS pointer files and skips symlinks/submodules rather than following them.
"""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from scientist_bot.core.security import PathValidationError, resolve_safe_path
from scientist_bot.schemas.repository import RepoAcquisitionRecord

_OWNER_REPO_SEGMENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
_COMMIT_SHA = re.compile(r"^[0-9a-f]{40}$")
_SAFE_GIT_REF = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$")
_LFS_POINTER_HEADER = b"version https://git-lfs.github.com/spec/v1"


class RepositoryAcquisitionError(ValueError):
    """Raised when a repository URL, ref, or acquisition limit fails safety validation."""


@dataclass(frozen=True)
class RepoAcquisitionLimits:
    """Configurable resource safety caps for untrusted repository acquisition."""

    max_files: int = 500
    max_file_bytes: int = 2 * 1024 * 1024  # 2 MiB per file
    max_total_bytes: int = 25 * 1024 * 1024  # 25 MiB total extracted snapshot
    timeout_seconds: int = 120


def validate_github_repo_url(url: str) -> tuple[str, str, str]:
    """Validate and normalize a public GitHub HTTPS URL.

    Returns ``(normalized_https_url, owner, repo)``.
    """
    if not isinstance(url, str) or not url.strip():
        raise RepositoryAcquisitionError("repository URL must be a non-empty string")
    stripped = url.strip()
    if any(ch in stripped for ch in ("\n", "\r", "\0", " ", "\t", "\\")):
        raise RepositoryAcquisitionError("repository URL contains illegal characters")
    if stripped.startswith("-"):
        raise RepositoryAcquisitionError("repository URL must not start with '-'")

    parts = urlsplit(stripped)
    if parts.scheme != "https":
        raise RepositoryAcquisitionError(
            f"only https:// GitHub URLs are permitted, got scheme {parts.scheme!r}"
        )
    if parts.hostname != "github.com":
        raise RepositoryAcquisitionError(
            f"only github.com repositories are permitted, got host {parts.hostname!r}"
        )
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise RepositoryAcquisitionError("repository URL must not contain embedded credentials")
    if parts.port is not None:
        raise RepositoryAcquisitionError("repository URL must not specify a custom port")
    if parts.query or parts.fragment:
        raise RepositoryAcquisitionError("repository URL must not contain query or fragment")

    path_parts = [seg for seg in parts.path.split("/") if seg]
    if len(path_parts) != 2:
        raise RepositoryAcquisitionError(
            "repository URL path must have exactly two segments: /<owner>/<repo>"
        )
    owner, repo = path_parts
    if repo.endswith(".git"):
        repo = repo[:-4]
    if ".." in owner or ".." in repo:
        raise RepositoryAcquisitionError("repository URL must not contain '..'")
    if not _OWNER_REPO_SEGMENT.fullmatch(owner) or not _OWNER_REPO_SEGMENT.fullmatch(repo):
        raise RepositoryAcquisitionError("repository owner or name contains invalid characters")

    normalized = f"https://github.com/{owner}/{repo}.git"
    return normalized, owner, repo


def validate_commit_sha(sha: str) -> str:
    """Validate a full 40-character hexadecimal Git commit SHA."""
    if not isinstance(sha, str):
        raise RepositoryAcquisitionError("commit SHA must be a string")
    lowered = sha.strip().lower()
    if not _COMMIT_SHA.fullmatch(lowered):
        raise RepositoryAcquisitionError(
            "commit SHA must be a full 40-character hexadecimal SHA-1 digest"
        )
    return lowered


def validate_git_ref(ref: str) -> str:
    """Validate a branch, tag, or commit reference against option injection and traversal."""
    if not isinstance(ref, str) or not ref.strip():
        raise RepositoryAcquisitionError("git ref must be a non-empty string")
    cleaned = ref.strip()
    if any(ch in cleaned for ch in ("\n", "\r", "\0", " ", "\t", "\\", "~", "^", ":", "?")):
        raise RepositoryAcquisitionError("git ref contains illegal characters")
    if cleaned.startswith("-") or ".." in cleaned or cleaned.endswith("/"):
        raise RepositoryAcquisitionError(f"unsafe git ref: {cleaned!r}")
    if not _SAFE_GIT_REF.fullmatch(cleaned):
        raise RepositoryAcquisitionError(f"invalid git ref format: {cleaned!r}")
    return cleaned


def is_lfs_pointer(data: bytes) -> bool:
    """Return True if raw file bytes look like a Git LFS pointer file."""
    return data.startswith(_LFS_POINTER_HEADER)


def _safe_git_env() -> dict[str, str]:
    """Minimal environment blocking interactive prompts, LFS smudges, and global configs."""
    env = {
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_LFS_SKIP_SMUDGE": "1",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "LC_ALL": "C",
        "LANG": "C",
    }
    if "PATH" in os.environ:
        env["PATH"] = os.environ["PATH"]
    if "TMPDIR" in os.environ:
        env["TMPDIR"] = os.environ["TMPDIR"]
    return env


def _git_safe_flags(*, allow_local_protocol: bool = False) -> list[str]:
    file_protocol = "always" if allow_local_protocol else "never"
    return [
        "-c",
        "core.hooksPath=/dev/null",
        "-c",
        "core.autocrlf=false",
        "-c",
        "core.symlinks=false",
        "-c",
        f"protocol.file.allow={file_protocol}",
        "-c",
        "filter.lfs.smudge=",
        "-c",
        "filter.lfs.process=",
        "-c",
        "filter.lfs.required=false",
    ]


def _run_git(
    args: list[str],
    *,
    cwd: Path | None = None,
    timeout: int = 120,
    text: bool = True,
    allow_local_protocol: bool = False,
) -> subprocess.CompletedProcess[Any]:
    cmd = ["git", *_git_safe_flags(allow_local_protocol=allow_local_protocol), *args]
    try:
        proc = subprocess.run(  # noqa: S603
            cmd,
            cwd=str(cwd) if cwd else None,
            env=_safe_git_env(),
            capture_output=True,
            text=text,
            timeout=timeout,
            check=False,
            shell=False,
        )
    except FileNotFoundError as exc:
        raise RepositoryAcquisitionError("git executable not found on PATH") from exc
    except subprocess.TimeoutExpired as exc:
        raise RepositoryAcquisitionError(f"git command timed out after {timeout}s") from exc

    if proc.returncode != 0:
        err = (
            proc.stderr if isinstance(proc.stderr, str) else proc.stderr.decode("utf-8", "replace")
        )
        raise RepositoryAcquisitionError(
            f"git command failed ({' '.join(args[:2])}): {err.strip()}"
        )
    return proc


def _parse_ls_tree_entries(raw: bytes) -> list[tuple[str, str, int, str]]:
    """Parse ``git ls-tree -r -z --long`` into ``(mode, obj_type, size, path)`` tuples."""
    entries: list[tuple[str, str, int, str]] = []
    for record in raw.split(b"\0"):
        if not record:
            continue
        header, sep, rel_bytes = record.partition(b"\t")
        if not sep:
            continue
        fields = header.decode("ascii", errors="replace").split()
        if len(fields) < 4:
            continue
        mode, obj_type, _obj_id, size_str = fields[0], fields[1], fields[2], fields[3]
        size = int(size_str) if size_str.isdigit() else 0
        rel_path = rel_bytes.decode("utf-8", errors="replace")
        entries.append((mode, obj_type, size, rel_path))
    return entries


class GitHubRepoAcquirer:
    """Safely fetches a bounded, pinned snapshot of a public GitHub repository."""

    def __init__(self, limits: RepoAcquisitionLimits | None = None) -> None:
        self.limits = limits or RepoAcquisitionLimits()

    def acquire(
        self,
        repo_url: str,
        destination_dir: Path,
        *,
        ref: str | None = None,
        commit: str | None = None,
    ) -> RepoAcquisitionRecord:
        """Acquire a no-checkout snapshot of a public GitHub HTTPS repo (zero execution)."""
        normalized_url, owner, repo = validate_github_repo_url(repo_url)
        return self._acquire_from_remote(
            remote_url=normalized_url,
            display_url=normalized_url,
            owner=owner,
            repo=repo,
            destination_dir=destination_dir,
            ref=ref,
            commit=commit,
            allow_local_protocol=False,
        )

    def _acquire_from_remote(
        self,
        *,
        remote_url: str,
        display_url: str,
        owner: str | None,
        repo: str | None,
        destination_dir: Path,
        ref: str | None = None,
        commit: str | None = None,
        allow_local_protocol: bool = False,
    ) -> RepoAcquisitionRecord:
        """Internal no-checkout acquisition engine.

        Production callers MUST go through ``acquire()``, which enforces the strict
        ``https://github.com/<owner>/<repo>`` allowlist and ``protocol.file.allow=never``.
        The ``allow_local_protocol`` flag exists solely for offline unit tests against
        temporary local bare Git repositories.
        """
        if ref is not None and commit is not None:
            raise RepositoryAcquisitionError("specify either --ref or --commit, not both")

        validated_commit = validate_commit_sha(commit) if commit is not None else None
        validated_ref = validate_git_ref(ref) if ref is not None else None

        if destination_dir.exists():
            raise FileExistsError(f"snapshot destination already exists: {destination_dir}")

        symlinks: list[str] = []
        submodules: list[str] = []
        oversized: list[str] = []
        lfs_pointers: list[str] = []
        skipped: list[str] = []
        warnings: list[str] = []
        total_bytes = 0
        materialized = 0

        with tempfile.TemporaryDirectory(prefix="scientist-bot-git-") as tmp_git:
            bare_dir = Path(tmp_git) / "repo.git"
            _run_git(
                ["init", "--bare", str(bare_dir)],
                timeout=self.limits.timeout_seconds,
                allow_local_protocol=allow_local_protocol,
            )
            _run_git(
                ["remote", "add", "origin", "--", remote_url],
                cwd=bare_dir,
                timeout=self.limits.timeout_seconds,
                allow_local_protocol=allow_local_protocol,
            )

            fetch_target = validated_commit or validated_ref or "HEAD"
            _run_git(
                [
                    "fetch",
                    "--depth=1",
                    "--filter=blob:none",
                    "--no-tags",
                    "--no-recurse-submodules",
                    "origin",
                    "--",
                    fetch_target,
                ],
                cwd=bare_dir,
                timeout=self.limits.timeout_seconds,
                allow_local_protocol=allow_local_protocol,
            )

            rev_proc = _run_git(
                ["rev-parse", "--verify", "FETCH_HEAD^{commit}"],
                cwd=bare_dir,
                timeout=self.limits.timeout_seconds,
                allow_local_protocol=allow_local_protocol,
            )
            resolved_commit = validate_commit_sha(rev_proc.stdout.strip())

            if validated_commit is not None and resolved_commit != validated_commit:
                raise RepositoryAcquisitionError(
                    f"resolved commit {resolved_commit} does not match pinned {validated_commit}"
                )

            tree_proc = _run_git(
                ["ls-tree", "-r", "-z", "--long", resolved_commit],
                cwd=bare_dir,
                timeout=self.limits.timeout_seconds,
                text=False,
                allow_local_protocol=allow_local_protocol,
            )
            entries = _parse_ls_tree_entries(tree_proc.stdout)

            destination_dir.mkdir(parents=True, exist_ok=False)

            for mode, obj_type, size, rel_path in entries:
                if mode == "120000":
                    symlinks.append(rel_path)
                    continue
                if mode == "160000" or obj_type == "commit":
                    submodules.append(rel_path)
                    continue
                if obj_type != "blob":
                    skipped.append(rel_path)
                    continue
                if size > self.limits.max_file_bytes:
                    oversized.append(rel_path)
                    continue
                if materialized >= self.limits.max_files:
                    skipped.append(rel_path)
                    continue
                if total_bytes + size > self.limits.max_total_bytes:
                    oversized.append(rel_path)
                    continue

                try:
                    target_path = resolve_safe_path(destination_dir, rel_path, field_name="repo")
                except PathValidationError:
                    skipped.append(rel_path)
                    warnings.append(f"Skipped unsafe repository path: {rel_path!r}")
                    continue

                blob_proc = _run_git(
                    ["show", f"{resolved_commit}:{rel_path}"],
                    cwd=bare_dir,
                    timeout=self.limits.timeout_seconds,
                    text=False,
                    allow_local_protocol=allow_local_protocol,
                )
                content = blob_proc.stdout
                if len(content) > self.limits.max_file_bytes:
                    oversized.append(rel_path)
                    continue
                if is_lfs_pointer(content):
                    lfs_pointers.append(rel_path)
                    continue

                target_path.parent.mkdir(parents=True, exist_ok=True)
                target_path.write_bytes(content)
                total_bytes += len(content)
                materialized += 1

        if symlinks:
            warnings.append(f"Skipped {len(symlinks)} symlink(s) without following them.")
        if submodules:
            warnings.append(f"Skipped {len(submodules)} submodule(s).")
        if lfs_pointers:
            warnings.append(f"Detected {len(lfs_pointers)} Git LFS pointer file(s) (not fetched).")
        if oversized:
            warnings.append(f"Skipped {len(oversized)} file(s) exceeding size limits.")
        if materialized >= self.limits.max_files and skipped:
            warnings.append(
                f"Reached max_files limit ({self.limits.max_files}); remaining files skipped."
            )

        return RepoAcquisitionRecord(
            repository_url=display_url,
            repository_owner=owner,
            repository_name=repo,
            requested_ref=validated_ref,
            requested_commit=validated_commit,
            resolved_commit=resolved_commit,
            acquisition_method=(
                "local_fixture_readonly" if allow_local_protocol else "git_https_no_checkout"
            ),
            acquired_at_utc=datetime.now(timezone.utc).isoformat(),
            file_count=materialized,
            total_bytes=total_bytes,
            symlinks_detected=sorted(symlinks),
            lfs_pointers_detected=sorted(lfs_pointers),
            oversized_files_skipped=sorted(oversized),
            submodules_skipped=sorted(submodules),
            skipped_files=sorted(skipped),
            warnings=warnings,
        )
