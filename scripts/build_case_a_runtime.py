"""Single explicit, fail-closed guarded Docker build entrypoint for Case A.

Security guarantees:
- Loads persisted ``docker/case_a/build_authorization_manifest.json`` and
  ``docker/case_a/build_authorization_record.json`` directly from disk.
- Runs ``verify_build_authorization_preflight()`` byte-level verification BEFORE staging.
- Stages ONLY the exact hash-verified ``.dockerignore`` and ``docker_build_context_files``
  into a fresh read-only (``0o400``) staging directory, re-verifies the staged file hashes
  immediately before invoking Docker, and passes the **staged directory** (never the
  mutable repository root) as the Docker build context.
- Fails closed (non-zero exit, Docker runner NEVER invoked) on ANY preflight or staging error.
- Defaults to check-only mode; invoking Docker requires explicit ``--execute-build``.
- When ``network_enforcement_mode == "declaration_only_not_enforced"``, invoking Docker also
  requires ``--acknowledge-unrestricted-build-network`` — acknowledging that outbound build
  networking is **unrestricted** and NOT isolated.
- Uses ``subprocess.run(..., shell=False)`` with an injectable ``runner`` for offline tests.

Honesty note:
- Read-only staging protects against mutable repository edits between preflight and daemon
  context upload, but cannot stop a privileged host attacker or same-user process modifying
  the staging directory outside this tool.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from scientist_bot.core.build_preflight import (
    DEFAULT_BUILD_AUTH_RECORD_REL_PATH,
    DEFAULT_BUILD_MANIFEST_REL_PATH,
    _read_repo_file_strict,
    load_persisted_build_authorization,
    verify_build_authorization_preflight,
)
from scientist_bot.core.hashing import sha256_bytes
from scientist_bot.schemas.execution import BuildAuthorizationManifest

SubprocessRunner = Callable[..., subprocess.CompletedProcess[str]]


def build_docker_build_command(
    *,
    docker_binary: str,
    platform: str,
    dockerfile_path: str,
    runtime_image_reference: str,
    context_dir: Path,
) -> list[str]:
    """Construct the exact argument array pointing at the staged build context."""
    return [
        docker_binary,
        "build",
        "--platform",
        platform,
        "--file",
        str(context_dir / dockerfile_path),
        "--tag",
        runtime_image_reference,
        str(context_dir),
    ]


def _expected_context_hashes(manifest: BuildAuthorizationManifest) -> dict[str, str]:
    expected = dict(manifest.docker_build_context_files)
    if manifest.dockerignore_path and manifest.dockerignore_sha256:
        expected[manifest.dockerignore_path] = manifest.dockerignore_sha256
    return dict(sorted(expected.items()))


def stage_verified_build_context(
    repo_root: Path,
    manifest: BuildAuthorizationManifest,
    staging_dir: Path,
) -> dict[str, str]:
    """Copy exact hash-verified build context files into a clean read-only staging directory."""
    expected = _expected_context_hashes(manifest)
    staged_hashes: dict[str, str] = {}
    for rel_path, expected_sha in expected.items():
        raw, actual_sha = _read_repo_file_strict(
            repo_root, rel_path, label=f"stage_build_context[{rel_path}]"
        )
        if actual_sha != expected_sha:
            raise ValueError(
                f"build context file {rel_path!r} changed before staging: "
                f"disk={actual_sha!r} != manifest={expected_sha!r}"
            )
        dest = staging_dir / rel_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(raw)
        os.chmod(dest, 0o400)
        staged_hashes[rel_path] = actual_sha
    return staged_hashes


def verify_staged_build_context(
    staging_dir: Path,
    manifest: BuildAuthorizationManifest,
) -> list[str]:
    """Re-verify every staged file hash and reject symlinks or unexpected files."""
    errors: list[str] = []
    expected = _expected_context_hashes(manifest)

    actual_files: set[str] = set()
    for root, dirs, files in os.walk(staging_dir, followlinks=False):
        root_path = Path(root)
        for d in dirs:
            dp = root_path / d
            if dp.is_symlink():
                errors.append(f"symlink directory detected in staged context: {dp.name}")
        for fname in files:
            fp = root_path / fname
            if fp.is_symlink():
                errors.append(f"symlink file detected in staged context: {fp.name}")
                continue
            rel = fp.relative_to(staging_dir).as_posix()
            actual_files.add(rel)

    unexpected = sorted(actual_files - set(expected.keys()))
    if unexpected:
        errors.append("unexpected file(s) in staged build context: " + ", ".join(unexpected))
    missing = sorted(set(expected.keys()) - actual_files)
    if missing:
        errors.append("missing file(s) in staged build context: " + ", ".join(missing))

    for rel_path, expected_sha in expected.items():
        if rel_path not in actual_files:
            continue
        try:
            raw, actual_sha = _read_repo_file_strict(
                staging_dir, rel_path, label=f"staged[{rel_path}]"
            )
            if sha256_bytes(raw) != expected_sha or actual_sha != expected_sha:
                errors.append(
                    f"staged build context file {rel_path!r} SHA-256 mismatch: "
                    f"staged={actual_sha!r} != manifest={expected_sha!r}"
                )
        except (OSError, ValueError) as exc:
            errors.append(f"staged build context file {rel_path!r} verification failed: {exc}")
    return errors


def run_guarded_case_a_build(
    repo_root: Path,
    *,
    manifest_rel_path: str = DEFAULT_BUILD_MANIFEST_REL_PATH,
    auth_record_rel_path: str = DEFAULT_BUILD_AUTH_RECORD_REL_PATH,
    execute_build: bool = False,
    acknowledge_unrestricted_build_network: bool = False,
    docker_binary: str = "docker",
    staging_dir: Path | None = None,
    pre_invoke_hook: Callable[[Path], None] | None = None,
    runner: SubprocessRunner | None = None,
) -> dict[str, Any]:
    """Validate persisted artifacts, stage an immutable context, and optionally build."""
    errors = verify_build_authorization_preflight(
        repo_root,
        manifest_rel_path=manifest_rel_path,
        auth_record_rel_path=auth_record_rel_path,
    )
    if errors:
        return {
            "status": "blocked",
            "docker_invoked": False,
            "errors": errors,
            "command": None,
            "staged_context_hashes": {},
        }

    manifest, _auth = load_persisted_build_authorization(
        repo_root,
        manifest_rel_path=manifest_rel_path,
        auth_record_rel_path=auth_record_rel_path,
    )

    def _run_with_staged_dir(ctx_dir: Path) -> dict[str, Any]:
        try:
            staged_hashes = stage_verified_build_context(repo_root, manifest, ctx_dir)
        except (OSError, ValueError) as exc:
            return {
                "status": "blocked",
                "docker_invoked": False,
                "errors": [f"failed to stage verified build context: {exc}"],
                "command": None,
                "staged_context_hashes": {},
            }

        command = build_docker_build_command(
            docker_binary=docker_binary,
            platform=manifest.platform,
            dockerfile_path=manifest.dockerfile_path,
            runtime_image_reference=manifest.runtime_image_reference,
            context_dir=ctx_dir,
        )

        if not execute_build:
            return {
                "status": "preflight_passed_dry_run",
                "docker_invoked": False,
                "network_enforcement_mode": manifest.network_enforcement_mode,
                "errors": [],
                "command": command,
                "staged_context_hashes": staged_hashes,
            }

        if (
            manifest.network_enforcement_mode == "declaration_only_not_enforced"
            and not acknowledge_unrestricted_build_network
        ):
            return {
                "status": "blocked",
                "docker_invoked": False,
                "network_enforcement_mode": manifest.network_enforcement_mode,
                "errors": [
                    "build network access is unrestricted ('declaration_only_not_enforced'); "
                    "pass --acknowledge-unrestricted-build-network to proceed explicitly"
                ],
                "command": command,
                "staged_context_hashes": staged_hashes,
            }

        if pre_invoke_hook is not None:
            pre_invoke_hook(ctx_dir)

        recheck_errors = verify_staged_build_context(ctx_dir, manifest)
        if recheck_errors:
            return {
                "status": "blocked",
                "docker_invoked": False,
                "network_enforcement_mode": manifest.network_enforcement_mode,
                "errors": recheck_errors,
                "command": command,
                "staged_context_hashes": staged_hashes,
            }

        exec_runner: SubprocessRunner = runner or subprocess.run
        proc = exec_runner(
            command,
            capture_output=True,
            text=True,
            check=False,
            shell=False,
        )
        return {
            "status": "build_succeeded" if proc.returncode == 0 else "build_failed",
            "docker_invoked": True,
            "exit_code": proc.returncode,
            "network_enforcement_mode": manifest.network_enforcement_mode,
            "errors": []
            if proc.returncode == 0
            else [f"docker build exited with {proc.returncode}"],
            "command": command,
            "staged_context_hashes": staged_hashes,
        }

    if staging_dir is not None:
        return _run_with_staged_dir(staging_dir)

    with tempfile.TemporaryDirectory(prefix="sb-case-a-ctx-") as tmp_dir:
        return _run_with_staged_dir(Path(tmp_dir))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Guarded, fail-closed Docker build entrypoint for Case A runtime."
    )
    parser.add_argument(
        "--repo-root",
        type=Path,
        default=Path(__file__).resolve().parents[1],
        help="Path to scientist-bot repository root.",
    )
    parser.add_argument(
        "--execute-build",
        action="store_true",
        help="Explicit human flag required to invoke docker build (default: preflight dry run).",
    )
    parser.add_argument(
        "--acknowledge-unrestricted-build-network",
        action="store_true",
        help=(
            "Explicitly acknowledge that outbound build networking is UNRESTRICTED "
            "during docker build ('declaration_only_not_enforced' provides no isolation)."
        ),
    )
    args = parser.parse_args(argv)

    result = run_guarded_case_a_build(
        args.repo_root,
        execute_build=args.execute_build,
        acknowledge_unrestricted_build_network=args.acknowledge_unrestricted_build_network,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    if result["status"] in {"preflight_passed_dry_run", "build_succeeded"}:
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
