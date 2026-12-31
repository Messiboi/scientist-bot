"""Single explicit, fail-closed guarded Docker build entrypoint for Case A.

Security guarantees:
- Loads persisted ``docker/case_a/build_authorization_manifest.json`` and
  ``docker/case_a/build_authorization_record.json`` directly from disk.
- Runs ``verify_build_authorization_preflight()`` byte-level verification BEFORE any build.
- Fails closed (non-zero exit, Docker runner NEVER invoked) on ANY preflight error.
- Defaults to check-only mode; invoking Docker requires explicit ``--execute-build``.
- Never treats ``permitted_build_network_sources`` as enforced network isolation: when
  ``network_enforcement_mode == "declaration_only_not_enforced"``, execution requires an
  additional explicit ``--acknowledge-undeclared-network-isolation`` flag.
- Uses ``subprocess.run(..., shell=False)`` with an injectable ``runner`` for offline tests.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from scientist_bot.core.build_preflight import (
    DEFAULT_BUILD_AUTH_RECORD_REL_PATH,
    DEFAULT_BUILD_MANIFEST_REL_PATH,
    load_persisted_build_authorization,
    verify_build_authorization_preflight,
)

SubprocessRunner = Callable[..., subprocess.CompletedProcess[str]]


def build_docker_build_command(
    *,
    docker_binary: str,
    platform: str,
    dockerfile_path: str,
    runtime_image_reference: str,
    context_dir: Path,
) -> list[str]:
    """Construct the exact argument array for the manifest-bound Docker build."""
    return [
        docker_binary,
        "build",
        "--platform",
        platform,
        "--file",
        dockerfile_path,
        "--tag",
        runtime_image_reference,
        str(context_dir),
    ]


def run_guarded_case_a_build(
    repo_root: Path,
    *,
    manifest_rel_path: str = DEFAULT_BUILD_MANIFEST_REL_PATH,
    auth_record_rel_path: str = DEFAULT_BUILD_AUTH_RECORD_REL_PATH,
    execute_build: bool = False,
    acknowledge_undeclared_network_isolation: bool = False,
    docker_binary: str = "docker",
    runner: SubprocessRunner | None = None,
) -> dict[str, Any]:
    """Validate persisted build artifacts and optionally run the manifest-bound Docker build."""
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
        }

    manifest, _auth = load_persisted_build_authorization(
        repo_root,
        manifest_rel_path=manifest_rel_path,
        auth_record_rel_path=auth_record_rel_path,
    )
    command = build_docker_build_command(
        docker_binary=docker_binary,
        platform=manifest.platform,
        dockerfile_path=manifest.dockerfile_path,
        runtime_image_reference=manifest.runtime_image_reference,
        context_dir=repo_root,
    )

    if not execute_build:
        return {
            "status": "preflight_passed_dry_run",
            "docker_invoked": False,
            "network_enforcement_mode": manifest.network_enforcement_mode,
            "errors": [],
            "command": command,
        }

    if (
        manifest.network_enforcement_mode == "declaration_only_not_enforced"
        and not acknowledge_undeclared_network_isolation
    ):
        return {
            "status": "blocked",
            "docker_invoked": False,
            "network_enforcement_mode": manifest.network_enforcement_mode,
            "errors": [
                "build network access is 'declaration_only_not_enforced'; "
                "pass --acknowledge-undeclared-network-isolation to proceed explicitly"
            ],
            "command": command,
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
        "errors": [] if proc.returncode == 0 else [f"docker build exited with {proc.returncode}"],
        "command": command,
    }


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
        "--acknowledge-undeclared-network-isolation",
        action="store_true",
        help=(
            "Explicitly acknowledge that permitted_build_network_sources is declarative only "
            "and NOT enforced during docker build."
        ),
    )
    args = parser.parse_args(argv)

    result = run_guarded_case_a_build(
        args.repo_root,
        execute_build=args.execute_build,
        acknowledge_undeclared_network_isolation=args.acknowledge_undeclared_network_isolation,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    if result["status"] in {"preflight_passed_dry_run", "build_succeeded"}:
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
