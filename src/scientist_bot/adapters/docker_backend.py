"""Hardened Docker isolated execution adapter (NOT invoked in Milestone 4D).

Security properties:
- Refuses execution unless ``manifest.status == 'ready'``, ``approval.approved`` is True,
  ``approval.manifest_sha256`` matches, ``approval.approval_mode == 'human'`` (for all
  non-synthetic runs), and every decision in ``approval_packet`` (when supplied) is
  explicitly ``'approved'``.
- Requires an immutable image identity (registry ``<repo>@sha256:<64 hex>`` digest
  OR local Docker content-addressed ``sha256:<64 hex>`` image ID); rejects floating tags.
- Verifies ``script_sha256`` and optional ``dataset_sha256`` from disk bytes before launch.
- Rejects any extra/arbitrary user-supplied Docker flags (no flag injection surface).
- Enforces ``--rm``, ``--user 65534:65534``, ``--read-only``, ``--network none``,
  ``--cap-drop ALL``, ``--security-opt no-new-privileges:true``, CPU/RAM/PID/timeout caps,
  read-only source/dataset mounts, restricted ``artifacts/`` writable mount, scrubbed env,
  and NO Docker socket or host credential mounts.
- Uses an injectable ``runner`` callable so unit tests verify every guard offline with
  zero real Docker invocations.
"""

from __future__ import annotations

import contextlib
import re
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from scientist_bot.core.hashing import sha256_bytes
from scientist_bot.core.input_snapshot import (
    ExecutionInputSnapshot,
    SnapshotInputFile,
    verify_dataset_comparison_report,
    verify_execution_input_snapshot,
)
from scientist_bot.core.security import redact_secrets, resolve_safe_path
from scientist_bot.schemas.execution import (
    ApprovalRecord,
    ExecutionManifest,
    ExecutionResult,
    ScientificApprovalPacket,
    classify_image_identity,
    hash_execution_manifest,
    hash_scientific_approval_packet,
)

_ALLOWED_PLATFORMS = frozenset({"linux/arm64", "linux/amd64"})


@dataclass(frozen=True)
class DockerExecutionPolicy:
    """Fixed, non-bypassable resource and isolation policy for container runs."""

    image_digest: str
    platform: str = "linux/arm64"
    cpus: float = 2.0
    memory_mb: int = 4096
    pids_limit: int = 128
    tmpfs_size_mb: int = 256
    timeout_seconds: int = 600
    user: str = "65534:65534"
    docker_binary: str = "docker"
    max_cpus: float = 4.0
    max_memory_mb: int = 8192
    max_timeout_seconds: int = 3600

    @property
    def image_identity_kind(self) -> str:
        """Return ``'registry_digest'`` or ``'local_image_id'`` for the pinned image."""
        return classify_image_identity(self.image_digest)

    def validate(self) -> None:
        classify_image_identity(self.image_digest)
        if self.platform not in _ALLOWED_PLATFORMS:
            raise ValueError(f"Unsupported Docker platform: {self.platform!r}")
        if not (0 < self.cpus <= self.max_cpus):
            raise ValueError(
                f"cpus ({self.cpus}) violates policy limit (0 < cpus <= {self.max_cpus})"
            )
        if not (64 <= self.memory_mb <= self.max_memory_mb):
            raise ValueError(
                f"memory_mb ({self.memory_mb}) violates policy limit "
                f"(64 <= memory_mb <= {self.max_memory_mb})"
            )
        if not (1 <= self.pids_limit <= 512):
            raise ValueError(f"pids_limit ({self.pids_limit}) out of safe range (1..512)")
        if not (1 <= self.timeout_seconds <= self.max_timeout_seconds):
            raise ValueError(
                f"timeout_seconds ({self.timeout_seconds}) violates policy limit "
                f"(1..{self.max_timeout_seconds})"
            )
        if ":" not in self.user or self.user.startswith("0:") or self.user == "root":
            raise ValueError(
                f"Container must run as an unprivileged non-root UID:GID, got {self.user!r}"
            )


SubprocessRunner = Callable[..., subprocess.CompletedProcess[str]]


class DockerIsolatedBackend:
    """Hardened isolated Docker execution backend (offline-tested via injectable runner)."""

    name = "docker_isolated"

    def __init__(
        self,
        policy: DockerExecutionPolicy,
        *,
        runner: SubprocessRunner | None = None,
    ) -> None:
        policy.validate()
        self.policy = policy
        self._runner: SubprocessRunner = runner or subprocess.run

    def build_command(
        self,
        *,
        script_file: Path,
        work_dir: Path,
        artifacts_dir: Path,
        dataset_file: Path | None,
        container_name: str,
        additional_input_mounts: list[tuple[SnapshotInputFile, Path]] | None = None,
        entrypoint_args: list[str] | None = None,
    ) -> list[str]:
        """Construct the fixed, hardened ``docker run`` argument array (no extra flags)."""
        self.policy.validate()
        if not re.match(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,62}$", container_name):
            raise ValueError(f"Unsafe container_name: {container_name!r}")

        cmd = [
            self.policy.docker_binary,
            "run",
            "--rm",
            "--name",
            container_name,
            "--platform",
            self.policy.platform,
            "--user",
            self.policy.user,
            "--read-only",
            "--network",
            "none",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges:true",
            "--cpus",
            f"{self.policy.cpus:g}",
            "--memory",
            f"{self.policy.memory_mb}m",
            "--memory-swap",
            f"{self.policy.memory_mb}m",
            "--pids-limit",
            str(self.policy.pids_limit),
            "--tmpfs",
            f"/tmp:rw,noexec,nosuid,size={self.policy.tmpfs_size_mb}m",  # noqa: S108
            "--env",
            "HOME=/tmp",
            "--env",
            "R_LIBS_USER=/usr/local/lib/R/site-library",
            "--volume",
            f"{script_file.resolve()}:/input/script/{script_file.name}:ro",
            "--volume",
            f"{work_dir.resolve()}:/workspace:ro",
            "--volume",
            f"{artifacts_dir.resolve()}:/artifacts:rw",
        ]
        if dataset_file is not None:
            cmd.extend(["--volume", f"{dataset_file.resolve()}:/input/data/{dataset_file.name}:ro"])
        for extra_meta, extra_path in additional_input_mounts or []:
            mount_sub = extra_meta.dest_rel_path.split("/inputs/", 1)[-1]
            cmd.extend(["--volume", f"{extra_path.resolve()}:/input/extra/{mount_sub}:ro"])
        cmd.extend(["--workdir", "/workspace", self.policy.image_digest])
        if entrypoint_args:
            for arg in entrypoint_args:
                if arg.startswith("-"):
                    raise ValueError(
                        f"Refusing arbitrary flag-like argument in container command: {arg!r}"
                    )
                cmd.append(arg)
        else:
            cmd.extend(["Rscript", "--vanilla", f"/input/script/{script_file.name}"])
        return cmd

    def _cleanup_container(self, container_name: str) -> None:
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            self._runner(
                [self.policy.docker_binary, "rm", "-f", container_name],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
                shell=False,
            )

    def execute(
        self,
        run_dir: Path,
        manifest: ExecutionManifest,
        approval: ApprovalRecord,
        *,
        manifest_sha256: str,
        approval_packet: ScientificApprovalPacket | None = None,
        input_snapshot: ExecutionInputSnapshot | None = None,
        dataset_rel_path: str | None = None,
        expected_dataset_sha256: str | None = None,
        extra_docker_flags: list[str] | None = None,
    ) -> ExecutionResult:
        """Validate the complete 13-point approval/hash/snapshot chain before container launch."""
        if extra_docker_flags:
            raise PermissionError("arbitrary user-supplied Docker flags are strictly forbidden")
        if manifest.status != "ready":
            raise ValueError("cannot execute a manifest that is not in 'ready' status")
        if manifest.network_enabled:
            raise PermissionError("DockerIsolatedBackend forbids network_enabled=True")
        if manifest.gpu_required:
            raise RuntimeError("DockerIsolatedBackend does not support GPU workloads")

        # 1. Recompute canonical manifest SHA-256; never trust caller-supplied digest alone.
        computed_manifest_sha = hash_execution_manifest(manifest)
        if manifest_sha256 != computed_manifest_sha:
            raise PermissionError(
                "execution rejected: supplied manifest_sha256 does not match canonical hash of "
                "ExecutionManifest (stale or forged manifest hash)"
            )
        if not approval.approved or approval.manifest_sha256 != computed_manifest_sha:
            raise PermissionError("execution rejected: missing or mismatched approval record")
        if approval.run_id != manifest.run_id:
            raise PermissionError(
                f"execution rejected: approval run_id ({approval.run_id!r}) != "
                f"manifest.run_id ({manifest.run_id!r})"
            )
        if approval.run_kind != manifest.run_kind:
            raise PermissionError(
                f"execution rejected: approval run_kind ({approval.run_kind!r}) != "
                f"manifest.run_kind ({manifest.run_kind!r})"
            )
        if manifest.run_kind != "synthetic_demo" and approval.approval_mode != "human":
            raise PermissionError(
                "execution rejected: real executions require explicit human approval"
            )
        if manifest.timeout_seconds is not None and (
            manifest.timeout_seconds > self.policy.max_timeout_seconds
        ):
            raise ValueError(
                f"manifest timeout_seconds ({manifest.timeout_seconds}) exceeds policy cap "
                f"({self.policy.max_timeout_seconds})"
            )
        if manifest.memory_limit_mb is not None and (
            manifest.memory_limit_mb > self.policy.max_memory_mb
        ):
            raise ValueError(
                f"manifest memory_limit_mb ({manifest.memory_limit_mb}) exceeds policy cap "
                f"({self.policy.max_memory_mb})"
            )
        if (
            manifest.script_path is None
            or manifest.script_sha256 is None
            or manifest.working_subdir is None
        ):
            raise ValueError("manifest missing script_path, script_sha256, or working_subdir")

        # 2. For real executions, require packet + snapshot + snapshot-only workspace isolation.
        result_packet_sha: str | None = None
        result_snapshot_id: str | None = None
        result_script_sha: str | None = None
        result_dataset_sha: str | None = None
        result_extra_hashes: dict[str, str] = {}
        result_cmp_sha: str | None = None
        extra_mounts: list[tuple[SnapshotInputFile, Path]] = []

        if manifest.run_kind != "synthetic_demo":
            if approval_packet is None:
                raise PermissionError(
                    "execution rejected: real executions require a ScientificApprovalPacket"
                )
            computed_packet_sha = hash_scientific_approval_packet(approval_packet)
            if (
                not approval.approval_packet_sha256
                or approval.approval_packet_sha256 != computed_packet_sha
            ):
                raise PermissionError(
                    "execution rejected: approval.approval_packet_sha256 does not match "
                    "canonical hash of ScientificApprovalPacket (mutated or reused packet)"
                )
            result_packet_sha = computed_packet_sha
            if expected_dataset_sha256 is None:
                raise PermissionError(
                    "execution rejected: real executions require explicit expected_dataset_sha256"
                )
            if input_snapshot is None:
                raise PermissionError(
                    "execution rejected: real executions require a verified ExecutionInputSnapshot"
                )
            work_dir, script_file, dataset_file, extra_mounts, snap_script_sha, mounted_ds_sha = (
                verify_execution_input_snapshot(
                    run_dir,
                    input_snapshot,
                    manifest=manifest,
                    expected_dataset_sha256=expected_dataset_sha256,
                )
            )
            result_snapshot_id = input_snapshot.snapshot_id
            result_script_sha = snap_script_sha
            result_dataset_sha = mounted_ds_sha

            # Additional input hashes declared in snapshot must match manifest & packet exactly.
            result_extra_hashes = {
                extra.dest_rel_path.split("/inputs/", 1)[-1]: extra.sha256
                for extra, _path in extra_mounts
            }
            if result_extra_hashes != manifest.additional_input_hashes:
                raise PermissionError(
                    "execution rejected: snapshot additional input hashes do not match "
                    "manifest.additional_input_hashes (undeclared or missing helper file)"
                )

            readiness_errors = approval_packet.validate_execution_readiness(
                manifest=manifest,
                computed_manifest_sha256=computed_manifest_sha,
                mounted_dataset_sha256=mounted_ds_sha,
                policy_image_digest=self.policy.image_digest,
            )
            approved_exec_ds = (
                approval_packet.execution_dataset_sha256 or approval_packet.dataset_sha256
            )
            if approved_exec_ds != approval_packet.dataset_sha256 and (
                approval_packet.dataset_comparison_evidence is not None
            ):
                result_cmp_sha = (
                    approval_packet.dataset_comparison_evidence.comparison_report_sha256
                )
                readiness_errors.extend(
                    verify_dataset_comparison_report(
                        run_dir,
                        approval_packet.dataset_comparison_evidence,
                        canonical_dataset_sha256=approval_packet.dataset_sha256,
                        execution_dataset_sha256=mounted_ds_sha,
                    )
                )
            if readiness_errors:
                raise PermissionError(
                    "execution rejected by approval packet gate: " + "; ".join(readiness_errors)
                )
        else:
            work_dir = resolve_safe_path(
                run_dir, manifest.working_subdir, field_name="working_subdir"
            )
            work_dir.mkdir(parents=True, exist_ok=True)
            script_file = resolve_safe_path(run_dir, manifest.script_path, field_name="script_path")
            if not script_file.is_file() or script_file.is_symlink():
                raise FileNotFoundError(
                    f"experiment script missing or symlink: {manifest.script_path}"
                )
            result_script_sha = sha256_bytes(script_file.read_bytes())
            if result_script_sha != manifest.script_sha256:
                raise ValueError("experiment script SHA-256 does not match manifest.script_sha256")
            dataset_file = None
            if dataset_rel_path is not None:
                dataset_file = resolve_safe_path(
                    run_dir, dataset_rel_path, field_name="dataset_rel_path"
                )
                if not dataset_file.is_file() or dataset_file.is_symlink():
                    raise FileNotFoundError(f"dataset missing or symlink: {dataset_rel_path}")
                result_dataset_sha = sha256_bytes(dataset_file.read_bytes())
                if expected_dataset_sha256 is not None and (
                    result_dataset_sha != expected_dataset_sha256
                ):
                    raise ValueError("dataset SHA-256 does not match expected_dataset_sha256")

        # Validate every expected output path stays strictly inside artifacts/.
        for rel in manifest.expected_outputs:
            resolve_safe_path(run_dir, rel, field_name="expected_outputs")

        artifacts_dir = resolve_safe_path(run_dir, "artifacts", field_name="artifacts")
        artifacts_dir.mkdir(parents=True, exist_ok=True)
        log_rel = "logs/docker_executor.log"
        log_file = resolve_safe_path(run_dir, log_rel, field_name="log_path")
        log_file.parent.mkdir(parents=True, exist_ok=True)

        safe_run_id = re.sub(r"[^A-Za-z0-9_.-]", "-", manifest.run_id)[:40]
        container_name = f"sb-{safe_run_id}"
        command = self.build_command(
            script_file=script_file,
            work_dir=work_dir,
            artifacts_dir=artifacts_dir,
            dataset_file=dataset_file,
            container_name=container_name,
            additional_input_mounts=extra_mounts,
        )
        timeout = min(
            manifest.timeout_seconds or self.policy.timeout_seconds,
            self.policy.timeout_seconds,
        )

        started = time.monotonic()
        timed_out = False
        exit_code: int | None = None
        error_msg: str | None = None
        combined_log = ""
        try:
            proc = self._runner(
                command,
                env={},
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
                shell=False,
            )
            exit_code = proc.returncode
            combined_log = (
                f"=== COMMAND ===\n{' '.join(command)}\n"
                f"=== STDOUT ===\n{redact_secrets(proc.stdout)}\n"
                f"=== STDERR ===\n{redact_secrets(proc.stderr)}\n"
                f"=== EXIT CODE ===\n{exit_code}\n"
            )
        except subprocess.TimeoutExpired:
            timed_out = True
            self._cleanup_container(container_name)
            error_msg = f"container execution timed out after {timeout}s"
            combined_log = (
                f"=== COMMAND ===\n{' '.join(command)}\n"
                f"=== TIMEOUT ===\n{error_msg}\n"
                f"=== CLEANUP ===\ndocker rm -f {container_name} attempted\n"
            )
        except FileNotFoundError as exc:
            self._cleanup_container(container_name)
            error_msg = f"Docker executable or image unavailable: {exc}"
            combined_log = f"=== ERROR ===\n{error_msg}\n"
        except Exception as exc:
            self._cleanup_container(container_name)
            error_msg = f"Docker backend error: {redact_secrets(str(exc))}"
            combined_log = f"=== ERROR ===\n{error_msg}\n"

        duration = max(0.0, time.monotonic() - started)
        log_file.write_text(combined_log, encoding="utf-8")

        missing_outputs = [
            rel
            for rel in manifest.expected_outputs
            if not resolve_safe_path(run_dir, rel, field_name="expected_outputs").is_file()
        ]
        if timed_out:
            status = "timed_out"
        elif error_msg is not None or exit_code != 0:
            status = "failed"
            error_msg = error_msg or f"container exited with non-zero code {exit_code}"
        elif missing_outputs:
            status = "failed"
            error_msg = "missing expected outputs: " + ", ".join(missing_outputs)
        else:
            status = "succeeded"

        metric_source = (
            manifest.metric_artifact
            if manifest.metric_artifact and manifest.metric_artifact not in missing_outputs
            else None
        )
        return ExecutionResult(
            status=status,
            backend=self.name,
            command=command,
            exit_code=exit_code,
            timed_out=timed_out,
            duration_seconds=round(duration, 6),
            log_path=log_rel,
            expected_outputs=list(manifest.expected_outputs),
            missing_outputs=missing_outputs,
            manifest_sha256=computed_manifest_sha,
            approval_packet_sha256=result_packet_sha,
            snapshot_id=result_snapshot_id,
            script_sha256=result_script_sha,
            dataset_sha256=result_dataset_sha,
            additional_input_hashes=result_extra_hashes,
            image_digest=self.policy.image_digest,
            comparison_report_sha256=result_cmp_sha,
            metric_source=metric_source,
            error=error_msg,
        )
