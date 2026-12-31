"""Offline tests for M4D.8 image identity separation, build auth, and wrapper contract."""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest
from pydantic import ValidationError

from scientist_bot.adapters.docker_backend import DockerExecutionPolicy, DockerIsolatedBackend
from scientist_bot.core.build_preflight import (
    compare_installed_packages_to_manifest,
    load_expected_ppm_packages,
    parse_installed_packages_csv,
    verify_build_authorization_preflight,
    verify_runtime_build_evidence,
)
from scientist_bot.core.hashing import sha256_canonical_json, sha256_file
from scientist_bot.core.input_snapshot import prepare_execution_input_snapshot
from scientist_bot.schemas.dataset_audit import DatasetComparisonReport
from scientist_bot.schemas.evidence import CodeEvidence
from scientist_bot.schemas.execution import (
    CASE_A_DIRECT_R_PACKAGES,
    ApprovalRecord,
    BuildAuthorizationManifest,
    BuildAuthorizationRecord,
    ExecutionManifest,
    MetricExtractor,
    ResolvedInput,
    RuntimeBuildRecord,
    ScientificApprovalDecision,
    ScientificApprovalPacket,
    classify_image_identity,
    hash_build_manifest,
    hash_execution_manifest,
    hash_scientific_approval_packet,
)
from scientist_bot.verification.evaluator import evaluate_brier_predictions

_REPO_ROOT = Path(__file__).resolve().parents[1]
_BASE_DIGEST = "sha256:ae8a036c8be27c2f0f950a57885bae426a8baa1002e9992848998cf33d32e7d9"
_RUNTIME_LOCAL_ID = "sha256:" + ("7" * 64)
_REGISTRY_DIGEST = "rocker/r-ver@sha256:" + ("a" * 64)


def test_classify_image_identity_and_policy_accept_local_id_only_when_immutable() -> None:
    assert classify_image_identity(_REGISTRY_DIGEST) == "registry_digest"
    assert classify_image_identity(_RUNTIME_LOCAL_ID) == "local_image_id"

    policy = DockerExecutionPolicy(image_digest=_RUNTIME_LOCAL_ID)
    policy.validate()
    assert policy.image_identity_kind == "local_image_id"

    for bad in (
        "rocker/r-ver:4.5.0",
        "scientist-bot/case-a-r:latest",
        "sha256:abcd1234",
        "sha256:" + ("A" * 64),
        "rocker/r-ver",
        "",
    ):
        with pytest.raises(ValueError):
            classify_image_identity(bad)
        with pytest.raises(ValueError):
            DockerExecutionPolicy(image_digest=bad).validate()


def test_base_and_runtime_image_identity_cannot_be_conflated(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="must differ from base_image_digest"):
        RuntimeBuildRecord(
            build_id="b1",
            build_manifest_sha256="1" * 64,
            base_image_digest=_BASE_DIGEST,
            runtime_image_reference="scientist-bot/case-a-r:4.5.0-20260129",
            runtime_image_identity=_BASE_DIGEST,
            built_at_utc="2026-12-31T12:00:00+00:00",
        )

    valid_rec = RuntimeBuildRecord(
        build_id="b1",
        build_manifest_sha256="1" * 64,
        base_image_digest=_BASE_DIGEST,
        runtime_image_reference="scientist-bot/case-a-r:4.5.0-20260129",
        runtime_image_identity=_RUNTIME_LOCAL_ID,
        built_at_utc="2026-12-31T12:00:00+00:00",
        matrix_version_verified="1.7-3",
    )
    assert valid_rec.runtime_image_identity != valid_rec.base_image_digest

    # Build a minimal real execution setup using the local content-addressed runtime image ID.
    run_dir = tmp_path / "run_local_id"
    (run_dir / "workspace" / "repo").mkdir(parents=True)
    (run_dir / "workspace" / "data").mkdir(parents=True)
    (run_dir / "artifacts").mkdir(parents=True)
    script = run_dir / "workspace" / "repo" / "run.R"
    script.write_text("cat('ok')\n", encoding="utf-8")
    ds = run_dir / "workspace" / "data" / "data.csv"
    ds.write_text("id,diagnosis\n1,M\n", encoding="utf-8")
    script_sha, ds_sha = sha256_file(script), sha256_file(ds)

    manifest = ExecutionManifest(
        run_id="run_local_id",
        run_kind="real_reproduction",
        is_synthetic=False,
        status="ready",
        selected_experiment="Case A Local ID",
        backend="docker_isolated",
        script_path="workspace/repo/run.R",
        script_sha256=script_sha,
        working_subdir="workspace/repo",
        timeout_seconds=120,
        memory_limit_mb=1024,
        network_enabled=False,
        gpu_required=False,
        expected_outputs=["artifacts/out.csv"],
        target_sha256="1" * 64,
        audit_sha256="2" * 64,
        dataset_audit_sha256="3" * 64,
        repository_commit="c" * 40,
        study_doi="10.1371/journal.pone.0353489",
        paper_pdf_sha256="b" * 64,
        repository_url="https://github.com/example/repo",
        dataset_doi="10.24432/C5DW2B",
        dataset_sha256=ds_sha,
        execution_dataset_sha256=ds_sha,
        entrypoint=CodeEvidence(path="run.R", locator="run.R:L1", snippet="cat('ok')"),
        scientific_configuration=[
            ResolvedInput(audit_item_id="a1", name="seed", value="42", delivery="config")
        ],
        metric_name="brier",
        metric_artifact="artifacts/out.csv",
        paper_target_value="0.012",
        metric_extractor=MetricExtractor(
            source="artifacts/out.csv", format="csv", selector="p_pred"
        ),
    )
    manifest_sha = hash_execution_manifest(manifest)
    decisions = [
        ScientificApprovalDecision(
            decision_id=did,
            title=did,
            status="approved",
            approver="alice",
            decided_at_utc="2026-12-31T12:00:00+00:00",
        )
        for did in (
            "paper_reproduction_scope",
            "primary_metric_and_tolerance",
            "controlled_execution_scope",
        )
    ]

    # Putting upstream base_image_digest into approved_image_digest must FAIL.
    bad_packet = ScientificApprovalPacket(
        packet_id="pkt-bad-base",
        run_id="run_local_id",
        run_kind="real_reproduction",
        study_doi="10.1371/journal.pone.0353489",
        paper_pdf_sha256="b" * 64,
        repository_url="https://github.com/example/repo",
        repository_commit="c" * 40,
        dataset_doi="10.24432/C5DW2B",
        dataset_sha256=ds_sha,
        execution_dataset_sha256=ds_sha,
        base_image_reference="rocker/r-ver:4.5.0",
        base_image_digest=_BASE_DIGEST,
        runtime_image_reference="scientist-bot/case-a-r:4.5.0-20260129",
        runtime_image_identity=_RUNTIME_LOCAL_ID,
        approved_image_digest=f"rocker/r-ver@{_BASE_DIGEST}",
        target_sha256="1" * 64,
        audit_sha256="2" * 64,
        dataset_audit_sha256="3" * 64,
        script_sha256=script_sha,
        manifest_sha256=manifest_sha,
        target_frozen=True,
        decisions=decisions,
        unresolved_blockers=[],
        created_at_utc="2026-12-31T11:00:00+00:00",
    )
    errs = bad_packet.validate_execution_readiness(
        manifest=manifest,
        computed_manifest_sha256=manifest_sha,
        mounted_dataset_sha256=ds_sha,
        policy_image_digest=_RUNTIME_LOCAL_ID,
    )
    assert any("not base_image_digest" in e for e in errs)

    # Binding final local runtime image ID succeeds with mocked runner (zero Docker calls).
    good_packet = bad_packet.model_copy(
        update={
            "packet_id": "pkt-good-runtime",
            "approved_image_digest": _RUNTIME_LOCAL_ID,
        }
    )
    approval = ApprovalRecord(
        run_id="run_local_id",
        run_kind="real_reproduction",
        approved=True,
        approved_by="alice",
        approval_mode="human",
        approved_at_utc="2026-12-31T12:00:00+00:00",
        manifest_sha256=manifest_sha,
        approval_packet_sha256=hash_scientific_approval_packet(good_packet),
        rationale="Test local image ID binding.",
    )
    snapshot = prepare_execution_input_snapshot(
        run_dir,
        manifest=manifest,
        source_script_path=script,
        source_dataset_path=ds,
        expected_dataset_sha256=ds_sha,
    )
    captured: list[list[str]] = []

    def ok_runner(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        captured.append(list(cmd))
        (run_dir / "artifacts" / "out.csv").write_text("id,p_pred\n1,0.1\n", encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

    backend = DockerIsolatedBackend(
        DockerExecutionPolicy(image_digest=_RUNTIME_LOCAL_ID), runner=ok_runner
    )
    res = backend.execute(
        run_dir,
        manifest,
        approval,
        manifest_sha256=manifest_sha,
        approval_packet=good_packet,
        input_snapshot=snapshot,
        expected_dataset_sha256=ds_sha,
    )
    assert res.status == "succeeded"
    assert res.image_digest == _RUNTIME_LOCAL_ID
    assert captured and _RUNTIME_LOCAL_ID in captured[0]


def test_committed_build_authorization_artifacts_are_pending_and_hash_bound() -> None:
    bm_path = _REPO_ROOT / "docker" / "case_a" / "build_authorization_manifest.json"
    ba_path = _REPO_ROOT / "docker" / "case_a" / "build_authorization_record.json"
    df_path = _REPO_ROOT / "docker" / "case_a" / "Dockerfile"
    rt_path = _REPO_ROOT / "docker" / "case_a" / "runtime_manifest.json"

    bm = BuildAuthorizationManifest.model_validate_json(bm_path.read_text(encoding="utf-8"))
    ba = BuildAuthorizationRecord.model_validate_json(ba_path.read_text(encoding="utf-8"))
    rt = json.loads(rt_path.read_text(encoding="utf-8"))

    assert bm.dockerfile_sha256 == sha256_file(df_path)
    assert ba.build_manifest_sha256 == hash_build_manifest(bm)
    assert ba.status == "pending"
    assert rt["approved"] is False
    assert rt["image_digest"] is None
    assert rt["runtime_image_identity"] is None
    assert rt["build_manifest_sha256"] == hash_build_manifest(bm)
    assert rt["base_image_digest"] == _BASE_DIGEST

    # Build authorization cannot pass while pending OR while manifest is proposal_unbuilt.
    errs = ba.validate_build_readiness(bm)
    assert any("ready_for_build_approval" in e for e in errs)
    assert any("must be 'approved'" in e for e in errs)

    # CRITICAL M4D.9 regression: approved record + proposal_unbuilt manifest MUST FAIL.
    approved_against_proposal = ba.model_copy(
        update={
            "status": "approved",
            "approver": "alice",
            "decided_at_utc": "2026-12-31T12:00:00+00:00",
        }
    )
    prop_errs = approved_against_proposal.validate_build_readiness(bm)
    assert any("ready_for_build_approval" in e for e in prop_errs)

    # Approved record + ready_for_build_approval manifest + matching hash passes!
    ready_bm = bm.model_copy(update={"status": "ready_for_build_approval"})
    ready_ba = BuildAuthorizationRecord(
        build_id=ready_bm.build_id,
        status="approved",
        build_manifest_sha256=hash_build_manifest(ready_bm),
        approver="alice",
        decided_at_utc="2026-12-31T12:00:00+00:00",
    )
    assert ready_ba.validate_build_readiness(ready_bm) == []

    # CRITICAL M4D.10 regression: in-memory ready/approved objects MUST FAIL while the
    # persisted repo files remain 'proposal_unbuilt' and 'pending'.
    in_mem_errs = verify_build_authorization_preflight(_REPO_ROOT, ready_bm, ready_ba)
    assert any("in-memory override rejected" in e for e in in_mem_errs)
    assert any("ready_for_build_approval" in e for e in in_mem_errs)
    assert any("must be 'approved'" in e for e in in_mem_errs)

    # Tampering with Dockerfile, build script, or package evidence hash MUST FAIL.
    for field, value in (
        ("dockerfile_sha256", "f" * 64),
        ("ppm_binary_manifest_sha256", "e" * 64),
        ("ubuntu_apt_manifest_sha256", "d" * 64),
        ("ppm_source_canonical_sha256", "c" * 64),
    ):
        tampered_bm = ready_bm.model_copy(update={field: value})
        tamper_errs = ready_ba.validate_build_readiness(tampered_bm)
        assert any("does not match canonical hash" in e for e in tamper_errs)

    # Tampering with build script hash (even when manifest hash is recomputed) fails preflight!
    # Also note: persisted repo files must remain unapproved.
    bs_bm = ready_bm.model_copy(
        update={
            "build_script_path": "docker/case_a/Dockerfile",
            "build_script_sha256": "9" * 64,
        }
    )
    bs_ba = ready_ba.model_copy(update={"build_manifest_sha256": hash_build_manifest(bs_bm)})
    bs_errs = verify_build_authorization_preflight(_REPO_ROOT, bs_bm, bs_ba)
    assert any("in-memory override rejected" in e for e in bs_errs)

    # Hard Literal[False] locks reject granting execution/network/GPU/paid authority.
    with pytest.raises(ValidationError):
        BuildAuthorizationRecord(
            build_id=bm.build_id,
            build_manifest_sha256=hash_build_manifest(bm),
            authorizes_research_execution=True,  # type: ignore[arg-type]
        )

    # Governance packet stays strictly pending and frozen=False.
    pkt = ScientificApprovalPacket.model_validate_json(
        (_REPO_ROOT / "examples" / "case_a_approval_packet.json").read_text(encoding="utf-8")
    )
    assert pkt.target_frozen is False
    assert pkt.approved_image_digest is None
    assert all(d.status == "pending" for d in pkt.decisions)


def test_derived_wrapper_static_contract_and_brier_evaluator_schema(tmp_path: Path) -> None:
    wrapper = _REPO_ROOT / "docker" / "case_a" / "R Script_derived_wrapper.R"
    text = wrapper.read_text(encoding="utf-8")
    code_lines = [ln.strip() for ln in text.splitlines() if not ln.strip().startswith("#")]

    # Disabled auto-install & redirected paths
    assert not any("install.packages(" in ln for ln in code_lines)
    assert not any("C:/Users/" in ln for ln in code_lines)
    assert 'DATA_PATH <- "/input/data/data.csv"' in text
    assert 'OUT_RESULTS <- file.path(ROOT, "results")' in text
    assert 'ROOT <- "/artifacts"' in text

    # Original methodology preserved
    assert "best_threshold_youden(y_test," in text
    assert "nfolds = 10" in text
    assert "selection_frequency >= pi_star" in text
    assert "set.seed(42)" in text

    # Exact evaluator-compatible output exports
    assert "test_labels.csv" in text
    assert "test_predictions_enet.csv" in text
    assert "test_predictions_all_models.csv" in text
    assert "rsample::complement(split_obj)" in text
    assert "identical(test_dat$y, y[test_idx])" in text

    # Synthetic evaluator integration check matching the exact wrapper CSV columns
    labels_csv = tmp_path / "test_labels.csv"
    preds_csv = tmp_path / "test_predictions_enet.csv"
    labels_csv.write_text(
        "id,y_true\n842302,1\n842517,1\n84300903,0\n84348301,0\n", encoding="utf-8"
    )
    preds_csv.write_text(
        "id,p_pred\n842302,0.9\n842517,0.8\n84300903,0.1\n84348301,0.0\n", encoding="utf-8"
    )
    ev = evaluate_brier_predictions(
        run_id="synthetic-wrapper-check",
        labels_csv=labels_csv,
        predictions_csv=preds_csv,
        target_brier=0.015,
        tolerance=0.001,
        label_column="y_true",
        prob_column="p_pred",
        id_column="id",
    )
    # ((0.9-1)^2 + (0.8-1)^2 + (0.1-0)^2 + (0-0)^2) / 4 = 0.06 / 4 = 0.015
    assert ev.independently_computed_value == pytest.approx(0.015)
    assert ev.comparison.verdict == "match"

    # Mismatched ID must be rejected
    bad_preds = tmp_path / "bad_preds.csv"
    bad_preds.write_text(
        "id,p_pred\n842302,0.9\n842517,0.8\n84300903,0.1\n99999999,0.0\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="do not match label IDs"):
        evaluate_brier_predictions(
            run_id="synthetic-wrapper-bad-id",
            labels_csv=labels_csv,
            predictions_csv=bad_preds,
            target_brier=0.015,
            tolerance=0.001,
            label_column="y_true",
            prob_column="p_pred",
            id_column="id",
        )


def test_case_a_dataset_comparison_evidence_integrity() -> None:
    cmp_path = _REPO_ROOT / "docs" / "evidence" / "case_a_dataset_comparison_uci_vs_author.json"
    rt = json.loads((_REPO_ROOT / "docker" / "case_a" / "runtime_manifest.json").read_text())
    report = DatasetComparisonReport.model_validate_json(cmp_path.read_text(encoding="utf-8"))

    assert report.reference_sha256 == (
        "d606af411f3e5be8a317a5a8b652b425aaf0ff38ca683d5327ffff94c3695f4a"
    )
    assert report.candidate_sha256 == (
        "1425d9affa78ba8e53afc81d0ef8a19069ee10c4b21fe89b3cf514071b12ee33"
    )
    assert report.reference_rows == 569
    assert report.candidate_rows == 569
    assert report.comparable_columns == 32
    assert report.row_mismatches == 0
    assert report.cell_mismatches == 0
    assert report.identical_substantive_data is True
    assert rt["dataset_selection_proposal"]["comparison_report_sha256"] == sha256_file(cmp_path)


def _materialize_temp_build_repo(
    tmp_path: Path,
    *,
    manifest_status: str = "ready_for_build_approval",
    auth_status: str = "approved",
) -> tuple[Path, BuildAuthorizationManifest, BuildAuthorizationRecord]:
    bm = BuildAuthorizationManifest.model_validate_json(
        (_REPO_ROOT / "docker" / "case_a" / "build_authorization_manifest.json").read_text()
    )
    df = tmp_path / "docker" / "case_a" / "Dockerfile"
    df.parent.mkdir(parents=True)
    df.write_bytes((_REPO_ROOT / "docker" / "case_a" / "Dockerfile").read_bytes())

    ppm_dest = tmp_path / "docs" / "evidence" / "case_a_ppm_arm64_binary_2026-01-29.json"
    apt_dest = tmp_path / "docs" / "evidence" / "case_a_ubuntu_arm64_apt_20260129T000000Z.json"
    ppm_dest.parent.mkdir(parents=True)
    ppm_dest.write_bytes((_REPO_ROOT / bm.ppm_binary_manifest_path).read_bytes())  # type: ignore[operator]
    apt_dest.write_bytes((_REPO_ROOT / bm.ubuntu_apt_manifest_path).read_bytes())  # type: ignore[operator]

    di = tmp_path / ".dockerignore"
    di.write_bytes((_REPO_ROOT / ".dockerignore").read_bytes())

    persisted_bm = bm.model_copy(update={"status": manifest_status})
    persisted_bm_sha = hash_build_manifest(persisted_bm)
    persisted_ba = BuildAuthorizationRecord(
        build_id=persisted_bm.build_id,
        status=auth_status,
        build_manifest_sha256=persisted_bm_sha,
        approver="alice" if auth_status in {"approved", "rejected"} else None,
        decided_at_utc="2026-12-31T12:00:00+00:00"
        if auth_status in {"approved", "rejected"}
        else None,
    )
    (tmp_path / "docker" / "case_a" / "build_authorization_manifest.json").write_text(
        json.dumps(persisted_bm.model_dump(), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (tmp_path / "docker" / "case_a" / "build_authorization_record.json").write_text(
        json.dumps(persisted_ba.model_dump(), indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return tmp_path, persisted_bm, persisted_ba


def test_build_preflight_persisted_files_symlinks_and_dockerignore(tmp_path: Path) -> None:
    repo, ready_bm, ready_ba = _materialize_temp_build_repo(tmp_path)

    # Matching persisted ready/approved files + valid evidence files PASS.
    assert verify_build_authorization_preflight(repo, ready_bm, ready_ba) == []
    assert verify_build_authorization_preflight(repo) == []

    # Tampering with persisted build_authorization_record.json MUST FAIL.
    auth_file = repo / "docker" / "case_a" / "build_authorization_record.json"
    orig_auth_text = auth_file.read_text(encoding="utf-8")
    tampered_auth = ready_ba.model_copy(update={"approver": "mallory"})
    auth_file.write_text(json.dumps(tampered_auth.model_dump(), indent=2), encoding="utf-8")
    tamper_errs = verify_build_authorization_preflight(repo, ready_bm, ready_ba)
    assert any("build_authorization_record.json" in e for e in tamper_errs)
    auth_file.write_text(orig_auth_text, encoding="utf-8")

    # Tampering with persisted build_authorization_manifest.json MUST FAIL.
    bm_file = repo / "docker" / "case_a" / "build_authorization_manifest.json"
    orig_bm_text = bm_file.read_text(encoding="utf-8")
    tampered_bm = ready_bm.model_copy(update={"dockerfile_sha256": "f" * 64})
    bm_file.write_text(json.dumps(tampered_bm.model_dump(), indent=2), encoding="utf-8")
    bm_errs = verify_build_authorization_preflight(repo, ready_bm, ready_ba)
    assert any("build_authorization_manifest.json" in e for e in bm_errs)
    assert any("Dockerfile SHA-256 mismatch" in e for e in bm_errs)
    bm_file.write_text(orig_bm_text, encoding="utf-8")

    # .dockerignore allowlisting undeclared secret/data file -> MUST FAIL.
    bad_di = repo / ".dockerignore"
    bad_di.write_text(
        "*\n!docker/case_a/Dockerfile\n"
        "!docs/evidence/case_a_ppm_arm64_binary_2026-01-29.json\n"
        "!data.csv\n",
        encoding="utf-8",
    )
    di_bm = ready_bm.model_copy(update={"dockerignore_sha256": sha256_file(bad_di)})
    di_ba = ready_ba.model_copy(update={"build_manifest_sha256": hash_build_manifest(di_bm)})
    bm_file.write_text(json.dumps(di_bm.model_dump(), indent=2), encoding="utf-8")
    auth_file.write_text(json.dumps(di_ba.model_dump(), indent=2), encoding="utf-8")
    di_errs = verify_build_authorization_preflight(repo, di_bm, di_ba)
    assert any("undeclared file(s): data.csv" in e for e in di_errs)

    # Restore valid .dockerignore, then replace Dockerfile with symlink -> MUST FAIL.
    bad_di.write_bytes((_REPO_ROOT / ".dockerignore").read_bytes())
    bm_file.write_text(orig_bm_text, encoding="utf-8")
    auth_file.write_text(orig_auth_text, encoding="utf-8")
    df = repo / "docker" / "case_a" / "Dockerfile"
    outside = repo / "outside_dockerfile"
    outside.write_bytes(df.read_bytes())
    df.unlink()
    df.symlink_to(outside)
    sym_errs = verify_build_authorization_preflight(repo, ready_bm, ready_ba)
    assert any("symlink" in e.lower() for e in sym_errs)

    # Replacing persisted authorization file with symlink -> MUST FAIL.
    df.unlink()
    df.write_bytes(outside.read_bytes())
    auth_outside = repo / "outside_auth.json"
    auth_outside.write_text(orig_auth_text, encoding="utf-8")
    auth_file.unlink()
    auth_file.symlink_to(auth_outside)
    auth_sym_errs = verify_build_authorization_preflight(repo)
    assert any("symlink" in e.lower() for e in auth_sym_errs)


def test_guarded_build_entrypoint_fails_closed(tmp_path: Path) -> None:
    script_path = _REPO_ROOT / "scripts" / "build_case_a_runtime.py"
    spec = importlib.util.spec_from_file_location("build_case_a_runtime", script_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    calls: list[list[str]] = []

    def fake_runner(cmd: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

    # Real repo (proposal_unbuilt / pending) MUST fail closed even with --execute-build!
    blocked_real = mod.run_guarded_case_a_build(
        _REPO_ROOT,
        execute_build=True,
        acknowledge_unrestricted_build_network=True,
        runner=fake_runner,
    )
    assert blocked_real["status"] == "blocked"
    assert blocked_real["docker_invoked"] is False
    assert calls == []

    # Temp repo with ready/approved persisted files:
    repo, _bm, _ba = _materialize_temp_build_repo(tmp_path / "repo")
    # 1) Default dry run never invokes Docker.
    dry = mod.run_guarded_case_a_build(repo, runner=fake_runner)
    assert dry["status"] == "preflight_passed_dry_run"
    assert dry["docker_invoked"] is False
    assert calls == []

    # 2) execute_build=True without unrestricted-network acknowledgment fails closed!
    no_ack = mod.run_guarded_case_a_build(repo, execute_build=True, runner=fake_runner)
    assert no_ack["status"] == "blocked"
    assert no_ack["docker_invoked"] is False
    assert any("acknowledge-unrestricted-build-network" in e for e in no_ack["errors"])
    assert calls == []

    # 3) Explicit execute_build=True + acknowledgment invokes mocked runner with STAGED context.
    staged = tmp_path / "staged_ok"
    ok = mod.run_guarded_case_a_build(
        repo,
        execute_build=True,
        acknowledge_unrestricted_build_network=True,
        staging_dir=staged,
        runner=fake_runner,
    )
    assert ok["status"] == "build_succeeded"
    assert ok["docker_invoked"] is True
    assert len(calls) == 1
    assert calls[0][0:4] == ["docker", "build", "--platform", "linux/arm64"]
    assert calls[0][4] == "--file"
    assert calls[0][5] == str(staged / "docker/case_a/Dockerfile")
    assert calls[0][-1] == str(staged)
    assert calls[0][-1] != str(repo)

    # 4) TOCTOU protection: mutating a REPO file after staging does NOT reach Docker;
    #    mutating a STAGED file before invocation blocks Docker with runner uncalled.
    calls.clear()
    staged_repo_mut = tmp_path / "staged_repo_mut"

    def mutate_repo_only(_ctx: Path) -> None:
        (repo / "docker" / "case_a" / "Dockerfile").write_text("FROM evil\n", encoding="utf-8")

    ok_mut = mod.run_guarded_case_a_build(
        repo,
        execute_build=True,
        acknowledge_unrestricted_build_network=True,
        staging_dir=staged_repo_mut,
        pre_invoke_hook=mutate_repo_only,
        runner=fake_runner,
    )
    assert ok_mut["status"] == "build_succeeded"
    assert ok_mut["docker_invoked"] is True
    assert "FROM evil" not in (staged_repo_mut / "docker" / "case_a" / "Dockerfile").read_text()

    # Restore repo Dockerfile, then mutate a STAGED file right before invocation -> BLOCKED.
    calls.clear()
    (repo / "docker" / "case_a" / "Dockerfile").write_bytes(
        (_REPO_ROOT / "docker" / "case_a" / "Dockerfile").read_bytes()
    )
    staged_bad = tmp_path / "staged_bad"

    def mutate_staged_file(ctx: Path) -> None:
        df = ctx / "docker" / "case_a" / "Dockerfile"
        df.chmod(0o600)
        df.write_text("FROM tampered\n", encoding="utf-8")

    blocked_toctou = mod.run_guarded_case_a_build(
        repo,
        execute_build=True,
        acknowledge_unrestricted_build_network=True,
        staging_dir=staged_bad,
        pre_invoke_hook=mutate_staged_file,
        runner=fake_runner,
    )
    assert blocked_toctou["status"] == "blocked"
    assert blocked_toctou["docker_invoked"] is False
    assert any("SHA-256 mismatch" in e for e in blocked_toctou["errors"])
    assert calls == []


def test_runtime_build_record_and_118_package_closure_comparator(tmp_path: Path) -> None:
    bm = BuildAuthorizationManifest.model_validate_json(
        (_REPO_ROOT / "docker" / "case_a" / "build_authorization_manifest.json").read_text()
    )
    ready_bm = bm.model_copy(update={"status": "ready_for_build_approval"})
    ready_ba = BuildAuthorizationRecord(
        build_id=ready_bm.build_id,
        status="approved",
        build_manifest_sha256=hash_build_manifest(ready_bm),
        approver="alice",
        decided_at_utc="2026-12-31T12:00:00+00:00",
    )

    # Complete valid summary (including expected_total=118 and unexpected=0) passes.
    valid_rec = RuntimeBuildRecord(
        build_id=ready_bm.build_id,
        build_manifest_sha256=hash_build_manifest(ready_bm),
        base_image_digest=ready_bm.base_image_digest,
        runtime_image_reference=ready_bm.runtime_image_reference,
        runtime_image_identity=_RUNTIME_LOCAL_ID,
        built_at_utc="2026-12-31T13:00:00+00:00",
        matrix_version_verified="1.7-3",
        session_info_sha256="1" * 64,
        installed_packages_sha256="2" * 64,
        direct_packages_loaded=list(CASE_A_DIRECT_R_PACKAGES),
        installed_closure_verified=True,
        installed_closure_report_sha256="3" * 64,
        package_comparison_summary={
            "expected_total": 118,
            "exact_matches": 118,
            "missing": 0,
            "version_mismatches": 0,
            "unexpected": 0,
            "base_recommended": 2,
        },
    )
    assert valid_rec.validate_against_build(manifest=ready_bm, auth_record=ready_ba) == []

    # CRITICAL M4D.10 regression: unexpected=1 (roguepkg), wrong expected_total, or bool MUST FAIL.
    rogue_summary = valid_rec.model_copy(
        update={
            "package_comparison_summary": {
                "expected_total": 118,
                "exact_matches": 118,
                "missing": 0,
                "version_mismatches": 0,
                "unexpected": 1,
            }
        }
    )
    assert any(
        "unexpected=1" in e
        for e in rogue_summary.validate_against_build(manifest=ready_bm, auth_record=ready_ba)
    )
    wrong_total = valid_rec.model_copy(
        update={
            "package_comparison_summary": {
                "expected_total": 117,
                "exact_matches": 118,
                "missing": 0,
                "version_mismatches": 0,
                "unexpected": 0,
            }
        }
    )
    assert any(
        "expected_total=117" in e
        for e in wrong_total.validate_against_build(manifest=ready_bm, auth_record=ready_ba)
    )

    # Missing required evidence / Matrix below 1.0-6 / missing direct pkg MUST FAIL.
    incomplete = valid_rec.model_copy(
        update={
            "matrix_version_verified": "1.0-5",
            "session_info_sha256": None,
            "installed_packages_sha256": None,
            "direct_packages_loaded": ["glmnet"],
            "installed_closure_verified": False,
            "installed_closure_report_sha256": None,
            "package_comparison_summary": {
                "expected_total": 118,
                "exact_matches": 117,
                "missing": 1,
                "version_mismatches": 0,
                "unexpected": 0,
            },
        }
    )
    inc_errs = incomplete.validate_against_build(manifest=ready_bm, auth_record=ready_ba)
    assert any("below 1.0-6" in e for e in inc_errs)
    assert any("session_info_sha256" in e for e in inc_errs)
    assert any("installed_packages_sha256" in e for e in inc_errs)
    assert any("missing" in e and "broom" in e for e in inc_errs)
    assert any("installed_closure_verified must be True" in e for e in inc_errs)
    assert any("missing=1" in e for e in inc_errs)

    # Byte-level verify_runtime_build_evidence() against committed 118-package manifest.
    ppm_path = _REPO_ROOT / "docs" / "evidence" / "case_a_ppm_arm64_binary_2026-01-29.json"
    expected = load_expected_ppm_packages(ppm_path)
    assert len(expected) == 118

    # Attempted closure-count override MUST raise TypeError (immutable 118 requirement).
    with pytest.raises(TypeError):
        valid_rec.validate_against_build(
            manifest=ready_bm,
            auth_record=ready_ba,
            expected_closure_count=1,  # type: ignore[call-arg]
        )

    # Clean exact 118-package inventory passes byte-level check.
    clean_lines = ["Package,Version,Priority,License"]
    for pkg, ver in sorted(expected.items()):
        clean_lines.append(f"{pkg},{ver},,MIT")
    clean_lines.append("Matrix,1.7-3,recommended,GPL")
    clean_lines.append("base,4.5.0,base,Part of R")
    clean_csv = tmp_path / "installed_clean.csv"
    clean_csv.write_text("\n".join(clean_lines) + "\n", encoding="utf-8")
    clean_cmp = compare_installed_packages_to_manifest(
        expected, parse_installed_packages_csv(clean_csv.read_bytes())
    )
    clean_rep = tmp_path / "closure_clean.json"
    clean_rep.write_text(json.dumps(clean_cmp, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    # Real sessionInfo.txt evidence fixture (synthetic text, never executed R).
    session_info_file = tmp_path / "sessionInfo.txt"
    session_info_file.write_text(
        "R version 4.5.0 (2025-04-11)\nPlatform: aarch64-unknown-linux-gnu\n",
        encoding="utf-8",
    )
    clean_rec = valid_rec.model_copy(
        update={
            "session_info_sha256": sha256_file(session_info_file),
            "installed_packages_sha256": sha256_file(clean_csv),
            "installed_closure_report_sha256": sha256_file(clean_rep),
            "package_comparison_summary": clean_cmp["counts"],
        }
    )

    # CRITICAL: in-memory ready/approved objects MUST FAIL against real repo persisted files
    # while those files remain 'proposal_unbuilt' and 'pending'.
    in_mem_post_errs = verify_runtime_build_evidence(
        clean_rec,
        repo_root=_REPO_ROOT,
        manifest=ready_bm,
        auth_record=ready_ba,
        ppm_manifest_path=ppm_path,
        installed_packages_file=clean_csv,
        closure_report_file=clean_rep,
        session_info_file=session_info_file,
    )
    assert any("in-memory override rejected" in e for e in in_mem_post_errs)
    assert any("ready_for_build_approval" in e for e in in_mem_post_errs)
    assert any("must be 'approved'" in e for e in in_mem_post_errs)

    # Build isolated temp repo with persisted ready/approved files: clean check PASSES.
    iso_repo, iso_bm, iso_ba = _materialize_temp_build_repo(tmp_path / "iso")
    iso_ppm = iso_repo / iso_bm.ppm_binary_manifest_path  # type: ignore[operator]
    orig_ppm_bytes = iso_ppm.read_bytes()
    assert (
        verify_runtime_build_evidence(
            clean_rec,
            repo_root=iso_repo,
            manifest=iso_bm,
            auth_record=iso_ba,
            ppm_manifest_path=iso_ppm,
            installed_packages_file=clean_csv,
            closure_report_file=clean_rep,
            session_info_file=session_info_file,
        )
        == []
    )
    # Also passes when caller omits in-memory manifest/auth_record (loads persisted files).
    assert (
        verify_runtime_build_evidence(
            clean_rec,
            repo_root=iso_repo,
            installed_packages_file=clean_csv,
            closure_report_file=clean_rep,
            session_info_file=session_info_file,
        )
        == []
    )

    # sessionInfo.txt negative checks: missing, empty, altered, symlink -> ALL FAIL.
    missing_si_errs = verify_runtime_build_evidence(
        clean_rec,
        repo_root=iso_repo,
        installed_packages_file=clean_csv,
        closure_report_file=clean_rep,
        session_info_file=tmp_path / "nonexistent_sessionInfo.txt",
    )
    assert any("session_info_file verification failed" in e for e in missing_si_errs)

    empty_si = tmp_path / "empty_sessionInfo.txt"
    empty_si.write_text("   \n", encoding="utf-8")
    empty_si_rec = clean_rec.model_copy(update={"session_info_sha256": sha256_file(empty_si)})
    empty_si_errs = verify_runtime_build_evidence(
        empty_si_rec,
        repo_root=iso_repo,
        installed_packages_file=clean_csv,
        closure_report_file=clean_rep,
        session_info_file=empty_si,
    )
    assert any("session_info_file is empty" in e for e in empty_si_errs)

    altered_si = tmp_path / "altered_sessionInfo.txt"
    altered_si.write_text("R version 4.4.0 (tampered)\n", encoding="utf-8")
    altered_si_errs = verify_runtime_build_evidence(
        clean_rec,
        repo_root=iso_repo,
        installed_packages_file=clean_csv,
        closure_report_file=clean_rep,
        session_info_file=altered_si,
    )
    assert any("session_info_sha256 mismatch" in e for e in altered_si_errs)

    sym_si = tmp_path / "symlink_sessionInfo.txt"
    sym_si.symlink_to(session_info_file)
    sym_si_errs = verify_runtime_build_evidence(
        clean_rec,
        repo_root=iso_repo,
        installed_packages_file=clean_csv,
        closure_report_file=clean_rep,
        session_info_file=sym_si,
    )
    assert any("symlink" in e.lower() for e in sym_si_errs)

    with pytest.raises(TypeError):
        verify_runtime_build_evidence(
            clean_rec,
            repo_root=iso_repo,
            manifest=iso_bm,
            auth_record=iso_ba,
            installed_packages_file=clean_csv,
            closure_report_file=clean_rep,
            session_info_file=session_info_file,
            expected_closure_count=1,  # type: ignore[call-arg]
        )

    # Substituted self-consistent PPM manifest at an alternate path MUST FAIL.
    alt_ppm = iso_repo / "docs" / "evidence" / "alt_ppm.json"
    alt_errs = verify_runtime_build_evidence(
        clean_rec,
        repo_root=iso_repo,
        manifest=iso_bm,
        auth_record=iso_ba,
        ppm_manifest_path=alt_ppm,
        installed_packages_file=clean_csv,
        closure_report_file=clean_rep,
        session_info_file=session_info_file,
    )
    assert any("does not match approved manifest.ppm_binary_manifest_path" in e for e in alt_errs)

    # Substituted self-consistent PPM manifest replacing the approved path in iso_repo:
    # 1) Different canonical hash (valid self-consistent JSON, different packages) -> FAIL.
    fake_cd = {
        "source_canonical_sha256": iso_bm.ppm_source_canonical_sha256,
        "packages": {"fake": {"version": "1.0"}},
    }
    fake_payload = {
        "canonical_data": fake_cd,
        "canonical_sha256": sha256_canonical_json(fake_cd),
    }
    iso_ppm.write_text(json.dumps(fake_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    diff_hash_errs = verify_runtime_build_evidence(
        clean_rec,
        repo_root=iso_repo,
        manifest=iso_bm,
        auth_record=iso_ba,
        installed_packages_file=clean_csv,
        closure_report_file=clean_rep,
        session_info_file=session_info_file,
    )
    assert any("raw file SHA-256 mismatch" in e for e in diff_hash_errs)
    assert any("canonical SHA-256" in e for e in diff_hash_errs)

    # 2) Same canonical hash, reformatted raw bytes -> raw SHA-256 mismatch MUST FAIL.
    iso_ppm.write_text(orig_ppm_bytes.decode("utf-8") + "\n", encoding="utf-8")
    raw_errs = verify_runtime_build_evidence(
        clean_rec,
        repo_root=iso_repo,
        manifest=iso_bm,
        auth_record=iso_ba,
        installed_packages_file=clean_csv,
        closure_report_file=clean_rep,
        session_info_file=session_info_file,
    )
    assert any("raw file SHA-256 mismatch" in e for e in raw_errs)

    # 3) Symlinked parent directory (docs/evidence -> outside dir) -> MUST FAIL.
    iso_ppm.write_bytes(orig_ppm_bytes)
    outside_ev = tmp_path / "outside_ev"
    ev_dir = iso_repo / "docs" / "evidence"
    ev_dir.rename(outside_ev)
    ev_dir.symlink_to(outside_ev)
    parent_sym_errs = verify_runtime_build_evidence(
        clean_rec,
        repo_root=iso_repo,
        manifest=iso_bm,
        auth_record=iso_ba,
        installed_packages_file=clean_csv,
        closure_report_file=clean_rep,
        session_info_file=session_info_file,
    )
    assert any("symlink" in e.lower() for e in parent_sym_errs)

    # Restore docs/evidence directory for roguepkg test.
    ev_dir.unlink()
    outside_ev.rename(ev_dir)

    # Inventory containing roguepkg MUST fail BOTH comparator and runtime evidence validator
    # even if record.package_comparison_summary tries to forge unexpected=0!
    rogue_lines = [*clean_lines, "roguepkg,0.1.0,,MIT"]
    rogue_csv = tmp_path / "installed_rogue.csv"
    rogue_csv.write_text("\n".join(rogue_lines) + "\n", encoding="utf-8")
    rogue_cmp = compare_installed_packages_to_manifest(
        expected, parse_installed_packages_csv(rogue_csv.read_bytes())
    )
    assert rogue_cmp["closure_exact_match"] is False
    assert "roguepkg" in rogue_cmp["unexpected_packages"]
    rogue_rep = tmp_path / "closure_rogue.json"
    rogue_rep.write_text(json.dumps(rogue_cmp, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    forged_rec = clean_rec.model_copy(
        update={
            "installed_packages_sha256": sha256_file(rogue_csv),
            "installed_closure_report_sha256": sha256_file(rogue_rep),
        }
    )
    rogue_errs = verify_runtime_build_evidence(
        forged_rec,
        repo_root=iso_repo,
        manifest=iso_bm,
        auth_record=iso_ba,
        ppm_manifest_path=iso_ppm,
        installed_packages_file=rogue_csv,
        closure_report_file=rogue_rep,
        session_info_file=session_info_file,
    )
    assert any("recomputed package closure comparison failed" in e for e in rogue_errs)
    assert any("does not match recomputed comparison counts" in e for e in rogue_errs)

    # Missing + version mismatch + roguepkg + base/recommended reported separately.
    diff_lines = ["Package,Version,Priority,License"]
    for pkg, ver in sorted(expected.items()):
        if pkg == "broom":
            continue
        if pkg == "glmnet":
            ver = "5.0"
        diff_lines.append(f"{pkg},{ver},,MIT")
    diff_lines.extend(
        ["Matrix,1.7-3,recommended,GPL", "base,4.5.0,base,Part of R", "roguepkg,0.1.0,,MIT"]
    )
    diff_cmp = compare_installed_packages_to_manifest(
        expected, parse_installed_packages_csv(("\n".join(diff_lines) + "\n").encode("utf-8"))
    )
    assert diff_cmp["closure_exact_match"] is False
    assert diff_cmp["counts"] == {
        "expected_total": 118,
        "exact_matches": 116,
        "missing": 1,
        "version_mismatches": 1,
        "unexpected": 1,
        "base_recommended": 2,
    }
    assert "broom" in diff_cmp["missing_packages"]
    assert diff_cmp["version_mismatches"]["glmnet"] == {"expected": "4.1-10", "installed": "5.0"}
    assert "roguepkg" in diff_cmp["unexpected_packages"]
    assert "Matrix" in diff_cmp["base_recommended_packages"]
