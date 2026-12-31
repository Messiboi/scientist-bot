"""Offline tests for M4D.8 image identity separation, build auth, and wrapper contract."""

from __future__ import annotations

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
)
from scientist_bot.core.hashing import sha256_file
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

    # Real byte-level preflight verification against committed repo files passes cleanly.
    assert verify_build_authorization_preflight(_REPO_ROOT, ready_bm, ready_ba) == []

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
    bs_bm = ready_bm.model_copy(
        update={
            "build_script_path": "docker/case_a/Dockerfile",
            "build_script_sha256": "9" * 64,
        }
    )
    bs_ba = ready_ba.model_copy(update={"build_manifest_sha256": hash_build_manifest(bs_bm)})
    bs_errs = verify_build_authorization_preflight(_REPO_ROOT, bs_bm, bs_ba)
    assert any("build script SHA-256 mismatch" in e for e in bs_errs)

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


def test_build_preflight_rejects_symlinks_and_undeclared_dockerignore(tmp_path: Path) -> None:
    bm = BuildAuthorizationManifest.model_validate_json(
        (_REPO_ROOT / "docker" / "case_a" / "build_authorization_manifest.json").read_text()
    )
    # Build an isolated copy of the minimal build context inside tmp_path.
    df = tmp_path / "docker" / "case_a" / "Dockerfile"
    df.parent.mkdir(parents=True)
    df.write_bytes((_REPO_ROOT / "docker" / "case_a" / "Dockerfile").read_bytes())

    ppm_dest = tmp_path / "docs" / "evidence" / "case_a_ppm_arm64_binary_2026-01-29.json"
    apt_dest = tmp_path / "docs" / "evidence" / "case_a_ubuntu_arm64_apt_20260129T000000Z.json"
    ppm_dest.parent.mkdir(parents=True)
    ppm_dest.write_bytes((_REPO_ROOT / bm.ppm_binary_manifest_path).read_bytes())  # type: ignore[operator]
    apt_dest.write_bytes((_REPO_ROOT / bm.ubuntu_apt_manifest_path).read_bytes())  # type: ignore[operator]

    # Case 1: .dockerignore allowlists an undeclared secret/data file -> MUST FAIL.
    bad_di = tmp_path / ".dockerignore"
    bad_di.write_text(
        "*\n!docker/case_a/Dockerfile\n"
        "!docs/evidence/case_a_ppm_arm64_binary_2026-01-29.json\n"
        "!data.csv\n",
        encoding="utf-8",
    )
    ready_bm = bm.model_copy(
        update={
            "status": "ready_for_build_approval",
            "dockerignore_sha256": sha256_file(bad_di),
        }
    )
    ready_ba = BuildAuthorizationRecord(
        build_id=ready_bm.build_id,
        status="approved",
        build_manifest_sha256=hash_build_manifest(ready_bm),
        approver="alice",
        decided_at_utc="2026-12-31T12:00:00+00:00",
    )
    di_errs = verify_build_authorization_preflight(tmp_path, ready_bm, ready_ba)
    assert any("undeclared file(s): data.csv" in e for e in di_errs)

    # Case 2: Dockerfile replaced with a symlink -> MUST FAIL.
    outside = tmp_path / "outside_dockerfile"
    outside.write_bytes(df.read_bytes())
    df.unlink()
    df.symlink_to(outside)
    sym_errs = verify_build_authorization_preflight(tmp_path, ready_bm, ready_ba)
    assert any("symlink" in e.lower() for e in sym_errs)


def test_runtime_build_record_and_118_package_closure_comparator() -> None:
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

    # Complete valid post-build record passes.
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
            "exact_matches": 118,
            "missing": 0,
            "version_mismatches": 0,
            "unexpected": 0,
        },
    )
    assert valid_rec.validate_against_build(manifest=ready_bm, auth_record=ready_ba) == []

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
                "exact_matches": 117,
                "missing": 1,
                "version_mismatches": 0,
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

    # Exercise deterministic comparator directly against committed 118-package manifest.
    expected = load_expected_ppm_packages(
        _REPO_ROOT / "docs" / "evidence" / "case_a_ppm_arm64_binary_2026-01-29.json"
    )
    assert len(expected) == 118

    csv_lines = ["Package,Version,Priority,License"]
    for pkg, ver in sorted(expected.items()):
        if pkg == "broom":
            continue  # simulate missing package
        if pkg == "glmnet":
            ver = "5.0"  # simulate version mismatch
        csv_lines.append(f"{pkg},{ver},,MIT")
    csv_lines.append("Matrix,1.7-3,recommended,GPL")
    csv_lines.append("base,4.5.0,base,Part of R")
    csv_lines.append("roguepkg,0.1.0,,MIT")

    parsed_rows = parse_installed_packages_csv(("\n".join(csv_lines) + "\n").encode("utf-8"))
    cmp_res = compare_installed_packages_to_manifest(expected, parsed_rows)
    assert cmp_res["closure_exact_match"] is False
    assert cmp_res["counts"] == {
        "expected_total": 118,
        "exact_matches": 116,
        "missing": 1,
        "version_mismatches": 1,
        "unexpected": 1,
        "base_recommended": 2,
    }
    assert "broom" in cmp_res["missing_packages"]
    assert cmp_res["version_mismatches"]["glmnet"] == {"expected": "4.1-10", "installed": "5.0"}
    assert "roguepkg" in cmp_res["unexpected_packages"]
    assert "Matrix" in cmp_res["base_recommended_packages"]
