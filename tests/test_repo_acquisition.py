"""Tests for GitHub URL/ref validation and offline local bare-Git acquisition."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from scientist_bot.adapters.repo_acquisition import (
    GitHubRepoAcquirer,
    RepoAcquisitionLimits,
    RepositoryAcquisitionError,
    is_lfs_pointer,
    validate_commit_sha,
    validate_git_ref,
    validate_github_repo_url,
)


def _git(args: list[str], cwd: Path) -> str:
    git_bin = shutil.which("git")
    assert git_bin is not None, "git executable required for bare-git fixture tests"
    proc = subprocess.run(  # noqa: S603
        [git_bin, *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def _build_local_bare_fixture(tmp_path: Path, sentinel: Path) -> tuple[Path, str, str]:
    """Create a local bare Git repository with commit1 (v1) and commit2 (v2)."""
    work = tmp_path / "work"
    bare = tmp_path / "origin.git"
    work.mkdir()
    _git(["init", "-b", "main"], work)
    _git(["config", "user.name", "Test Author"], work)
    _git(["config", "user.email", "test@example.invalid"], work)

    (work / "train.py").write_text("LEARNING_RATE = 0.001\n", encoding="utf-8")
    (work / "setup.py").write_text(
        f"open({str(sentinel)!r}, 'w').write('PWNED_SETUP')\n", encoding="utf-8"
    )
    (work / "install.sh").write_text(f"#!/bin/sh\necho PWNED_SH > {sentinel}\n", encoding="utf-8")
    (work / "weights.bin").write_text(
        "version https://git-lfs.github.com/spec/v1\n"
        "oid sha256:0000000000000000000000000000000000000000000000000000000000000000\n"
        "size 9999999\n",
        encoding="utf-8",
    )
    (work / "big.dat").write_bytes(b"Z" * 2048)
    (work / "link_etc").symlink_to("/etc/hosts")
    # Simulate a submodule gitlink (mode 160000) directly in the Git index.
    dummy_sha = "1" * 40
    _git(["update-index", "--add", "--cacheinfo", f"160000,{dummy_sha},vendor_sub"], work)
    _git(["add", "train.py", "setup.py", "install.sh", "weights.bin", "big.dat", "link_etc"], work)
    _git(["commit", "-m", "v1 fixture"], work)
    commit1 = _git(["rev-parse", "HEAD"], work)

    # Advance main with a second commit to verify pinned commit1 snapshot isolation.
    (work / "train.py").write_text("LEARNING_RATE = 0.999\n", encoding="utf-8")
    (work / "extra.txt").write_text("extra in v2\n", encoding="utf-8")
    _git(["add", "train.py", "extra.txt"], work)
    _git(["commit", "-m", "v2 fixture"], work)
    commit2 = _git(["rev-parse", "HEAD"], work)

    _git(["clone", "--bare", str(work), str(bare)], tmp_path)
    _git(["config", "uploadpack.allowFilter", "true"], bare)
    _git(["config", "uploadpack.allowAnySHA1InWant", "true"], bare)

    # Plant a hook inside the bare repo to prove hooks never run.
    hook = bare / "hooks" / "post-checkout"
    hook.write_text(f"#!/bin/sh\necho PWNED_HOOK > {sentinel}\n", encoding="utf-8")
    hook.chmod(0o755)
    return bare, commit1, commit2


def test_accepts_valid_github_https_urls() -> None:
    url, owner, repo = validate_github_repo_url("https://github.com/Messiboi/scientist-bot")
    assert url == "https://github.com/Messiboi/scientist-bot.git"
    assert owner == "Messiboi"
    assert repo == "scientist-bot"

    url2, owner2, repo2 = validate_github_repo_url("https://github.com/org-name/repo.name.git")
    assert url2 == "https://github.com/org-name/repo.name.git"
    assert owner2 == "org-name"
    assert repo2 == "repo.name"


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "http://github.com/owner/repo",
        "git@github.com:owner/repo.git",
        "file:///etc/passwd",
        "https://gitlab.com/owner/repo",
        "https://user:pass@github.com/owner/repo",
        "https://github.com:443/owner/repo",
        "https://github.com/owner/repo?token=abc",
        "https://github.com/owner/repo#frag",
        "https://github.com/owner/repo/extra",
        "https://github.com/owner",
        "https://github.com/owner/../repo",
        "--upload-pack=evil",
        "https://github.com/owner/repo\nnewline",
    ],
)
def test_rejects_unsafe_github_urls(bad_url: str) -> None:
    with pytest.raises(RepositoryAcquisitionError):
        validate_github_repo_url(bad_url)


@pytest.mark.parametrize("bad_sha", ["", "abc123", "g" * 40, "a" * 39, "a" * 41])
def test_rejects_invalid_commit_sha(bad_sha: str) -> None:
    with pytest.raises(RepositoryAcquisitionError):
        validate_commit_sha(bad_sha)


def test_accepts_valid_commit_sha() -> None:
    assert validate_commit_sha("A" * 40) == "a" * 40


@pytest.mark.parametrize(
    "bad_ref",
    ["", "--exec=evil", "main..dev", "bad ref", "refs/heads/a:b", "branch~1", "branch^"],
)
def test_rejects_unsafe_git_refs(bad_ref: str) -> None:
    with pytest.raises(RepositoryAcquisitionError):
        validate_git_ref(bad_ref)


def test_accepts_valid_git_refs() -> None:
    assert validate_git_ref("main") == "main"
    assert validate_git_ref("v1.2.3-rc1") == "v1.2.3-rc1"
    assert validate_git_ref("release/2026.12") == "release/2026.12"


def test_detects_git_lfs_pointer() -> None:
    pointer = (
        b"version https://git-lfs.github.com/spec/v1\n"
        b"oid sha256:0000000000000000000000000000000000000000000000000000000000000000\n"
        b"size 12345\n"
    )
    assert is_lfs_pointer(pointer) is True
    assert is_lfs_pointer(b"regular binary data") is False


def test_acquirer_rejects_conflicting_ref_and_commit_and_existing_dest(tmp_path: Path) -> None:
    acquirer = GitHubRepoAcquirer()
    dest = tmp_path / "snap"
    with pytest.raises(RepositoryAcquisitionError, match="either --ref or --commit"):
        acquirer.acquire(
            "https://github.com/Messiboi/scientist-bot",
            dest,
            ref="main",
            commit="a" * 40,
        )
    dest.mkdir()
    with pytest.raises(FileExistsError):
        acquirer.acquire("https://github.com/Messiboi/scientist-bot", dest, ref="main")


def test_offline_bare_git_acquisition_pinned_commit_and_safety_guards(tmp_path: Path) -> None:
    sentinel = tmp_path / "must_not_exist.txt"
    bare, commit1, commit2 = _build_local_bare_fixture(tmp_path, sentinel)
    dest_v1 = tmp_path / "snap_v1"

    acquirer = GitHubRepoAcquirer(
        limits=RepoAcquisitionLimits(max_file_bytes=1024, max_files=20, max_total_bytes=4096)
    )
    rec = acquirer._acquire_from_remote(
        remote_url=bare.as_uri(),
        display_url="https://github.com/test/fixture.git",
        owner="test",
        repo="fixture",
        destination_dir=dest_v1,
        commit=commit1,
        allow_local_protocol=True,
    )

    assert rec.resolved_commit == commit1
    assert rec.resolved_commit != commit2
    assert not (dest_v1 / ".git").exists()  # no checkout performed
    assert not sentinel.exists()  # hooks, setup.py, install.sh never executed
    assert (dest_v1 / "train.py").read_text(encoding="utf-8") == "LEARNING_RATE = 0.001\n"
    assert not (dest_v1 / "extra.txt").exists()  # commit1 snapshot, NOT commit2
    assert "link_etc" in rec.symlinks_detected
    assert not (dest_v1 / "link_etc").exists()
    assert "vendor_sub" in rec.submodules_skipped
    assert not (dest_v1 / "vendor_sub").exists()
    assert "weights.bin" in rec.lfs_pointers_detected
    assert not (dest_v1 / "weights.bin").exists()
    assert "big.dat" in rec.oversized_files_skipped
    assert not (dest_v1 / "big.dat").exists()
    assert rec.file_count == 3  # train.py, setup.py, install.sh
    assert rec.total_bytes > 0
    assert rec.warnings


def test_offline_bare_git_acquisition_ref_and_file_count_limit(tmp_path: Path) -> None:
    sentinel = tmp_path / "must_not_exist_ref.txt"
    bare, _commit1, commit2 = _build_local_bare_fixture(tmp_path, sentinel)
    dest_main = tmp_path / "snap_main"

    acquirer = GitHubRepoAcquirer(limits=RepoAcquisitionLimits(max_files=2, max_file_bytes=1024))
    rec = acquirer._acquire_from_remote(
        remote_url=bare.as_uri(),
        display_url="https://github.com/test/fixture.git",
        owner="test",
        repo="fixture",
        destination_dir=dest_main,
        ref="main",
        allow_local_protocol=True,
    )
    assert rec.resolved_commit == commit2
    assert rec.file_count == 2
    assert len(rec.skipped_files) >= 1
    assert any("max_files" in w for w in rec.warnings)
    assert not sentinel.exists()


def test_offline_bare_git_rejects_public_acquire_with_file_url(tmp_path: Path) -> None:
    sentinel = tmp_path / "never.txt"
    bare, _c1, _c2 = _build_local_bare_fixture(tmp_path, sentinel)
    with pytest.raises(RepositoryAcquisitionError, match="only https://"):
        GitHubRepoAcquirer().acquire(bare.as_uri(), tmp_path / "blocked", ref="main")


def test_offline_bare_git_enforces_total_bytes_limit_and_commit_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sentinel = tmp_path / "never_bytes.txt"
    bare, commit1, commit2 = _build_local_bare_fixture(tmp_path, sentinel)
    acquirer = GitHubRepoAcquirer(
        limits=RepoAcquisitionLimits(max_file_bytes=4096, max_files=20, max_total_bytes=60)
    )
    dest = tmp_path / "snap_bytes"
    rec = acquirer._acquire_from_remote(
        remote_url=bare.as_uri(),
        display_url="https://github.com/test/fixture.git",
        owner="test",
        repo="fixture",
        destination_dir=dest,
        commit=commit1,
        allow_local_protocol=True,
    )
    assert rec.total_bytes <= 60
    assert len(rec.oversized_files_skipped) >= 1
    assert not sentinel.exists()

    # Simulate a server returning commit2 when the caller pinned commit1.
    real_run_git = __import__(
        "scientist_bot.adapters.repo_acquisition", fromlist=["_run_git"]
    )._run_git

    def _spoofed_rev_parse(args: list[str], **kwargs: object) -> object:
        proc = real_run_git(args, **kwargs)
        if args and args[0] == "rev-parse":
            return subprocess.CompletedProcess(
                args=proc.args, returncode=0, stdout=f"{commit2}\n", stderr=""
            )
        return proc

    monkeypatch.setattr("scientist_bot.adapters.repo_acquisition._run_git", _spoofed_rev_parse)
    with pytest.raises(RepositoryAcquisitionError, match="does not match pinned"):
        acquirer._acquire_from_remote(
            remote_url=bare.as_uri(),
            display_url="https://github.com/test/fixture.git",
            owner="test",
            repo="fixture",
            destination_dir=tmp_path / "snap_mismatch",
            commit=commit1,
            allow_local_protocol=True,
        )
