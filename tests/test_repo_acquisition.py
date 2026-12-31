"""Tests for safe public GitHub URL validation, ref checks, and acquisition guards."""

from __future__ import annotations

from pathlib import Path

import pytest

from scientist_bot.adapters.repo_acquisition import (
    GitHubRepoAcquirer,
    RepositoryAcquisitionError,
    is_lfs_pointer,
    validate_commit_sha,
    validate_git_ref,
    validate_github_repo_url,
)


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
    sha = "A" * 40
    assert validate_commit_sha(sha) == "a" * 40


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
        acquirer.acquire(
            "https://github.com/Messiboi/scientist-bot",
            dest,
            ref="main",
        )
