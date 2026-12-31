"""Execution backend interfaces for local-first and future remote GPU runners.

Security model:
- No ``shell=True`` execution.
- Scrubbed environment (host secrets are NOT forwarded to experiment processes).
- Explicit timeout and output existence verification.
- Mandatory approved ``ApprovalRecord`` checked before execution.
- ``AxonOSNvidiaBackendStub`` intentionally refuses to launch GPU sessions automatically.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable

from scientist_bot.core.hashing import sha256_file
from scientist_bot.core.security import redact_secrets, resolve_safe_path
from scientist_bot.schemas.execution import ApprovalRecord, ExecutionManifest, ExecutionResult

_ALLOWED_ENV_KEYS = ("PATH", "LANG", "LC_ALL", "TMPDIR", "PYTHONHASHSEED")


def _scrubbed_env() -> dict[str, str]:
    """Construct a minimal subprocess environment without inheriting API secrets."""
    env = {key: os.environ[key] for key in _ALLOWED_ENV_KEYS if key in os.environ}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONUNBUFFERED"] = "1"
    return env


@runtime_checkable
class ExecutionBackend(Protocol):
    """Interface for controlled experiment execution backends."""

    name: str

    def execute(
        self,
        run_dir: Path,
        manifest: ExecutionManifest,
        approval: ApprovalRecord,
        *,
        manifest_sha256: str,
    ) -> ExecutionResult:
        """Execute an approved manifest and return a durable ``ExecutionResult``."""
        ...


class LocalControlledBackend:
    """Runs explicitly approved local Python scripts inside a run directory.

    Intended strictly for Scientist Bot's built-in deterministic synthetic demo
    and future human-approved local experiments. Does not grant shell access,
    does not install packages, and strips environment secrets.
    """

    name = "local_controlled"

    def execute(
        self,
        run_dir: Path,
        manifest: ExecutionManifest,
        approval: ApprovalRecord,
        *,
        manifest_sha256: str,
    ) -> ExecutionResult:
        if manifest.status != "ready":
            raise ValueError("cannot execute a manifest that is not in 'ready' status")
        if not approval.approved or approval.manifest_sha256 != manifest_sha256:
            raise PermissionError("execution rejected: missing or mismatched approval record")
        if manifest.run_kind != "synthetic_demo" and approval.approval_mode != "human":
            raise PermissionError(
                "execution rejected: real executions require explicit human approval"
            )
        if manifest.gpu_required:
            raise RuntimeError("LocalControlledBackend does not support GPU executions")
        if manifest.script_path is None or manifest.working_subdir is None:
            raise ValueError("manifest missing script_path or working_subdir")
        if manifest.script_sha256 is None or manifest.timeout_seconds is None:
            raise ValueError("manifest missing script_sha256 or timeout_seconds")

        script_file = resolve_safe_path(run_dir, manifest.script_path, field_name="script_path")
        if not script_file.is_file():
            raise FileNotFoundError(f"experiment script missing: {manifest.script_path}")
        if sha256_file(script_file) != manifest.script_sha256:
            raise ValueError("experiment script SHA-256 does not match manifest.script_sha256")

        work_dir = resolve_safe_path(run_dir, manifest.working_subdir, field_name="working_subdir")
        work_dir.mkdir(parents=True, exist_ok=True)
        log_rel = "logs/executor.log"
        log_file = resolve_safe_path(run_dir, log_rel, field_name="log_path")
        log_file.parent.mkdir(parents=True, exist_ok=True)

        command = [sys.executable, str(script_file), "--run-dir", str(run_dir.resolve())]
        env = _scrubbed_env()
        started = time.monotonic()
        timed_out = False
        exit_code: int | None = None
        error_msg: str | None = None

        try:
            proc = subprocess.run(  # noqa: S603
                command,
                cwd=str(work_dir),
                env=env,
                capture_output=True,
                text=True,
                timeout=manifest.timeout_seconds,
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
        except subprocess.TimeoutExpired as exc:
            timed_out = True
            error_msg = f"execution timed out after {manifest.timeout_seconds}s"
            stdout_str = (
                exc.stdout.decode("utf-8", errors="replace")
                if isinstance(exc.stdout, bytes)
                else (exc.stdout or "")
            )
            stderr_str = (
                exc.stderr.decode("utf-8", errors="replace")
                if isinstance(exc.stderr, bytes)
                else (exc.stderr or "")
            )
            combined_log = (
                f"=== COMMAND ===\n{' '.join(command)}\n"
                f"=== TIMEOUT ===\n{error_msg}\n"
                f"=== STDOUT ===\n{redact_secrets(stdout_str)}\n"
                f"=== STDERR ===\n{redact_secrets(stderr_str)}\n"
            )

        duration = max(0.0, time.monotonic() - started)
        log_file.write_text(combined_log, encoding="utf-8")

        missing_outputs = [
            rel
            for rel in manifest.expected_outputs
            if not resolve_safe_path(run_dir, rel, field_name="expected_outputs").is_file()
        ]

        if timed_out:
            status = "timed_out"
        elif exit_code != 0:
            status = "failed"
            error_msg = error_msg or f"process exited with non-zero code {exit_code}"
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
            manifest_sha256=manifest_sha256,
            metric_source=metric_source,
            error=error_msg,
        )


@dataclass(frozen=True)
class AxonOSResourceProfile:
    """Design contract for an AxonOS compute profile (no live API assumed)."""

    profile_id: str
    gpu_model: str
    gpu_count: int
    vram_gb: int
    cpu_cores: int
    memory_gb: int
    estimated_credits_per_hour: float | None = None
    notes: str = "Verify current AxonOS pricing/credits in official documentation before launch."


@dataclass(frozen=True)
class AxonOSJobSpec:
    """Design contract for a future explicitly approved AxonOS remote workload."""

    run_id: str
    profile_id: str
    manifest_sha256: str
    approval_record_path: str
    input_artifacts: list[str] = field(default_factory=list)
    expected_outputs: list[str] = field(default_factory=list)
    max_runtime_minutes: int = 30
    max_credit_budget: float | None = None
    shutdown_on_completion: bool = True


@dataclass(frozen=True)
class AxonOSAccountingRecord:
    """Design contract for per-task AxonOS credit accounting and recovery metadata."""

    run_id: str
    profile_id: str
    status: str
    environment_snapshot: dict[str, str] = field(default_factory=dict)
    credits_consumed: float | None = None
    session_shutdown_confirmed: bool = False
    log_path: str | None = None
    recovery_notes: str = ""


class AxonOSNvidiaBackendStub:
    """Design placeholder for the future remote NVIDIA GPU backend via AxonOS.

    Intentionally non-operational: no GPU session, credit spend, or payment
    transaction can occur automatically.
    """

    name = "axonos_nvidia_stub"

    def execute(
        self,
        run_dir: Path,
        manifest: ExecutionManifest,
        approval: ApprovalRecord,
        *,
        manifest_sha256: str,
    ) -> ExecutionResult:
        raise NotImplementedError(
            "AxonOS NVIDIA GPU backend is intentionally not implemented. "
            "Complete local validation, verify current AxonOS docs/credits, and "
            "obtain explicit human approval before enabling remote GPU runs."
        )
