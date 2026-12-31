"""Negative and state tests for paper evidence verification and code-resolution semantics."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scientist_bot.analysis.reconciliation import (
    build_reconciliation_knowledge_graph,
    reconcile_paper_and_repo,
)
from scientist_bot.cli import main
from scientist_bot.core.hashing import sha256_bytes, sha256_canonical_json
from scientist_bot.schemas.evidence import PaperEvidence, ScientificRequirement, TargetContract
from scientist_bot.schemas.paper import PaperElement, PaperParseMetadata, StructuredPaper
from scientist_bot.schemas.repository import (
    ExtractedSetting,
    RepoAcquisitionRecord,
    RepositoryIntelligenceReport,
)


def _make_paper_and_pdf(
    tmp_path: Path,
    *,
    quote_text: str = "We train with learning rate = 0.001.",
    is_synthetic: bool = False,
) -> tuple[StructuredPaper, Path]:
    pdf_bytes = b"%PDF-1.4\n% synthetic byte fixture for hash binding\n" + quote_text.encode(
        "utf-8"
    )
    pdf_path = tmp_path / "original.pdf"
    pdf_path.write_bytes(pdf_bytes)
    sha = sha256_bytes(pdf_bytes)
    el = PaperElement(
        element_id="e1",
        element_type="paragraph",
        page_number=1,
        bbox=[72.0, 600.0, 420.0, 612.0],
        text=quote_text,
        locator="page:1:el:e1:bbox:72.0,600.0,420.0,612.0",
    )
    paper = StructuredPaper(
        source_path="paper.pdf",
        source_sha256=sha,
        title="Test Paper",
        metadata=PaperParseMetadata(
            parser_name="opendataloader_pdf" if not is_synthetic else "synthetic_fixture",
            page_count=1,
            element_count=1,
            table_count=0,
            figure_count=0,
            character_count=len(quote_text),
            extracted_at_utc="2026-12-31T00:00:00+00:00",
            is_complete=True,
            is_synthetic=is_synthetic,
        ),
        full_text=quote_text,
        elements=[el],
    )
    return paper, pdf_path


def _make_paper(
    *,
    quote_text: str = "We train with learning rate = 0.001.",
    is_synthetic: bool = False,
) -> StructuredPaper:
    sha = sha256_bytes(quote_text.encode("utf-8"))
    el = PaperElement(
        element_id="e1",
        element_type="paragraph",
        page_number=1,
        bbox=[72.0, 600.0, 420.0, 612.0],
        text=quote_text,
        locator="page:1:el:e1:bbox:72.0,600.0,420.0,612.0",
    )
    return StructuredPaper(
        source_path="paper.pdf",
        source_sha256=sha,
        title="Test Paper",
        metadata=PaperParseMetadata(
            parser_name="opendataloader_pdf" if not is_synthetic else "synthetic_fixture",
            page_count=1,
            element_count=1,
            table_count=0,
            figure_count=0,
            character_count=len(quote_text),
            extracted_at_utc="2026-12-31T00:00:00+00:00",
            is_complete=True,
            is_synthetic=is_synthetic,
        ),
        full_text=quote_text,
        elements=[el],
    )


def _make_target(
    *,
    evidence: PaperEvidence,
    run_kind: str = "real_reproduction",
    is_synthetic: bool = False,
) -> TargetContract:
    return TargetContract(
        run_kind=run_kind,  # type: ignore[arg-type]
        is_synthetic=is_synthetic,
        status="ready",
        selected_experiment="exp_test",
        contribution="Test contribution",
        result_location="Table 1",
        metric_name="rmse",
        metric_value="0.1",
        metric_definition="root mean squared error",
        aggregation="single run",
        selection_reason="trust-boundary test",
        requirements=[
            ScientificRequirement(
                id="lr",
                category="optimization",
                name="learning_rate",
                value="0.001",
                evidence=evidence,
            )
        ],
    )


def _make_repo_report(settings: list[ExtractedSetting]) -> RepositoryIntelligenceReport:
    return RepositoryIntelligenceReport(
        run_id="tb-run",
        acquisition=RepoAcquisitionRecord(
            repository_url="https://github.com/example/repo.git",
            resolved_commit="a" * 40,
            acquisition_method="git_https_no_checkout",
            acquired_at_utc="2026-12-31T00:00:00+00:00",
            file_count=1,
            total_bytes=120,
        ),
        files_inspected=["train.py"],
        file_hashes={"train.py": "b" * 64},
        extracted_settings=settings,
    )


def _lr_setting(
    *,
    value: str | None = "0.001",
    value_kind: str = "literal",
    evidence_state: str = "confirmed_consumed",
    locator: str = "train.py:L10",
    raw_expression: str | None = None,
) -> ExtractedSetting:
    return ExtractedSetting(
        key="learning_rate",
        value=value,
        raw_expression=raw_expression,
        value_kind=value_kind,  # type: ignore[arg-type]
        evidence_state=evidence_state,  # type: ignore[arg-type]
        file_path="train.py",
        line_locator=locator,
        source_sha256="b" * 64,
        parser_type="python_ast",
        extraction_method="test",
        category_hint="optimization",
    )


def test_fabricated_quote_with_verified_true_is_rejected() -> None:
    paper = _make_paper()
    ev = PaperEvidence(
        quote="Completely fabricated claim learning rate = 0.001.",
        locator="page:1:el:e1:bbox:72.0,600.0,420.0,612.0",
        source_sha256=paper.source_sha256,
        verified=True,  # Caller lies!
    )
    target = _make_target(evidence=ev)
    _, recon = reconcile_paper_and_repo(
        run_id="r1",
        target=target,
        target_sha256=sha256_canonical_json(target.model_dump()),
        repo_report=_make_repo_report([_lr_setting()]),
        paper=paper,
    )
    item = recon.items[0]
    assert item.paper_evidence_verified is False
    assert item.paper_evidence is not None and item.paper_evidence.verified is False
    assert item.finding != "match"
    assert item.resolution_status == "needs_review"
    assert recon.direction_a_matched == 0
    assert recon.paper_unverified_count == 1
    assert any("quote verification failed" in i for i in item.paper_evidence_issues)


def test_correct_quote_with_wrong_source_hash_is_rejected() -> None:
    paper = _make_paper()
    ev = PaperEvidence(
        quote="We train with learning rate = 0.001.",
        locator="page:1:el:e1:bbox:72.0,600.0,420.0,612.0",
        source_sha256="0" * 64,
        verified=True,
    )
    target = _make_target(evidence=ev)
    _, recon = reconcile_paper_and_repo(
        run_id="r2",
        target=target,
        target_sha256=sha256_canonical_json(target.model_dump()),
        repo_report=_make_repo_report([_lr_setting()]),
        paper=paper,
    )
    item = recon.items[0]
    assert item.paper_evidence_verified is False
    assert recon.direction_a_matched == 0
    assert any("source_sha256 mismatch" in i for i in item.paper_evidence_issues)


@pytest.mark.parametrize("bad_locator", ["page:2:el:e1", "page:1:el:wrong", "Sec 1"])
def test_correct_quote_with_wrong_locator_is_rejected(bad_locator: str) -> None:
    paper = _make_paper()
    ev = PaperEvidence(
        quote="We train with learning rate = 0.001.",
        locator=bad_locator,
        source_sha256=paper.source_sha256,
        verified=True,
    )
    target = _make_target(evidence=ev)
    _, recon = reconcile_paper_and_repo(
        run_id="r3",
        target=target,
        target_sha256=sha256_canonical_json(target.model_dump()),
        repo_report=_make_repo_report([_lr_setting()]),
        paper=paper,
    )
    item = recon.items[0]
    assert item.paper_evidence_verified is False
    assert recon.direction_a_matched == 0
    assert any("locator" in i for i in item.paper_evidence_issues)


def test_missing_source_hash_is_rejected() -> None:
    paper = _make_paper()
    ev = PaperEvidence(
        quote="We train with learning rate = 0.001.",
        locator="page:1:el:e1:bbox:72.0,600.0,420.0,612.0",
        source_sha256=None,
        verified=True,
    )
    target = _make_target(evidence=ev)
    _, recon = reconcile_paper_and_repo(
        run_id="r4",
        target=target,
        target_sha256=sha256_canonical_json(target.model_dump()),
        repo_report=_make_repo_report([_lr_setting()]),
        paper=paper,
    )
    item = recon.items[0]
    assert item.paper_evidence_verified is False
    assert recon.direction_a_matched == 0
    assert any("missing source_sha256" in i for i in item.paper_evidence_issues)


def test_missing_structured_paper_artifact_is_rejected() -> None:
    ev = PaperEvidence(
        quote="We train with learning rate = 0.001.",
        locator="page:1:el:e1:bbox:72.0,600.0,420.0,612.0",
        source_sha256="c" * 64,
        verified=True,
    )
    target = _make_target(evidence=ev)
    _, recon = reconcile_paper_and_repo(
        run_id="r5",
        target=target,
        target_sha256=sha256_canonical_json(target.model_dump()),
        repo_report=_make_repo_report([_lr_setting()]),
        paper=None,
    )
    item = recon.items[0]
    assert item.paper_evidence_verified is False
    assert item.finding != "match"
    assert recon.direction_a_matched == 0
    assert recon.overall_status == "needs_review"

    kg = build_reconciliation_knowledge_graph(
        graph_id="kg-unverified",
        target=target,
        target_sha256=sha256_canonical_json(target.model_dump()),
        repo_report=_make_repo_report([_lr_setting()]),
        recon_report=recon,
    )
    assert all(n.epistemic_category != "independently_verified_conclusion" for n in kg.nodes)
    assert all(n.epistemic_category != "published_claim" for n in kg.nodes)


def test_explicit_false_quote_verification_is_rejected() -> None:
    paper = _make_paper()
    ev = PaperEvidence(
        quote="We train with learning rate = 0.001.",
        locator="page:1:el:e1:bbox:72.0,600.0,420.0,612.0",
        source_sha256=paper.source_sha256,
        verified=True,
    )
    target = _make_target(evidence=ev)
    _, recon = reconcile_paper_and_repo(
        run_id="r6",
        target=target,
        target_sha256=sha256_canonical_json(target.model_dump()),
        repo_report=_make_repo_report([_lr_setting()]),
        paper=paper,
        paper_quote_verifications={"lr": False},
    )
    assert recon.items[0].paper_evidence_verified is False
    assert recon.direction_a_matched == 0


def test_synthetic_paper_rejected_for_real_reproduction_target() -> None:
    syn_paper = _make_paper(is_synthetic=True)
    ev = PaperEvidence(
        quote="We train with learning rate = 0.001.",
        locator="page:1:el:e1:bbox:72.0,600.0,420.0,612.0",
        source_sha256=syn_paper.source_sha256,
        verified=True,
    )
    real_target = _make_target(evidence=ev, run_kind="real_reproduction", is_synthetic=False)
    _, recon = reconcile_paper_and_repo(
        run_id="r-syn-reject",
        target=real_target,
        target_sha256=sha256_canonical_json(real_target.model_dump()),
        repo_report=_make_repo_report([_lr_setting()]),
        paper=syn_paper,
    )
    assert recon.items[0].paper_evidence_verified is False
    assert any("synthetic paper" in i for i in recon.items[0].paper_evidence_issues)


@pytest.mark.parametrize(
    ("evidence_state", "expected_status", "expected_matched", "expected_candidates"),
    [
        ("declared", "needs_review", 0, 1),
        ("referenced", "needs_review", 0, 1),
        ("confirmed_consumed", "resolved", 1, 0),
    ],
)
def test_code_resolution_requires_confirmed_consumed(
    tmp_path: Path,
    evidence_state: str,
    expected_status: str,
    expected_matched: int,
    expected_candidates: int,
) -> None:
    paper, pdf_path = _make_paper_and_pdf(tmp_path)
    ev = PaperEvidence(
        quote="We train with learning rate = 0.001.",
        locator="page:1:el:e1:bbox:72.0,600.0,420.0,612.0",
        source_sha256=paper.source_sha256,
        verified=False,
    )
    target = _make_target(evidence=ev)
    _, recon = reconcile_paper_and_repo(
        run_id=f"state-{evidence_state}",
        target=target,
        target_sha256=sha256_canonical_json(target.model_dump()),
        repo_report=_make_repo_report([_lr_setting(evidence_state=evidence_state)]),
        paper=paper,
        original_pdf_path=pdf_path,
    )
    item = recon.items[0]
    assert item.paper_evidence_verified is True
    assert recon.original_pdf_sha256 == paper.source_sha256
    assert item.finding == "match"
    assert item.resolution_status == expected_status
    assert recon.direction_a_matched == expected_matched
    assert recon.direction_a_candidate_matches == expected_candidates
    expected_overall = "reconciled" if expected_status == "resolved" else "needs_review"
    assert recon.overall_status == expected_overall


@pytest.mark.parametrize(
    ("bad_locator", "description"),
    [
        ("page:1", "page-only"),
        ("bbox:72.0,600.0,420.0,612.0", "bbox-only"),
        ("page:1:bbox:72.0,600.0,420.0,612.0", "page+bbox without element"),
        ("page:1:el:wrong_el", "correct page wrong element"),
        ("page:2:el:e1", "correct element wrong page"),
    ],
)
def test_strict_locator_rejects_incomplete_or_mismatched_locators(
    tmp_path: Path, bad_locator: str, description: str
) -> None:
    paper, pdf_path = _make_paper_and_pdf(tmp_path)
    ev = PaperEvidence(
        quote="We train with learning rate = 0.001.",
        locator=bad_locator,
        source_sha256=paper.source_sha256,
        verified=True,
    )
    target = _make_target(evidence=ev)
    _, recon = reconcile_paper_and_repo(
        run_id="loc-strict",
        target=target,
        target_sha256=sha256_canonical_json(target.model_dump()),
        repo_report=_make_repo_report([_lr_setting()]),
        paper=paper,
        original_pdf_path=pdf_path,
    )
    assert recon.items[0].paper_evidence_verified is False, description
    assert recon.direction_a_matched == 0


def test_real_reproduction_rejects_missing_pdf_and_tampered_structured_hash(
    tmp_path: Path,
) -> None:
    paper, pdf_path = _make_paper_and_pdf(tmp_path)
    ev = PaperEvidence(
        quote="We train with learning rate = 0.001.",
        locator="page:1:el:e1:bbox:72.0,600.0,420.0,612.0",
        source_sha256=paper.source_sha256,
        verified=True,
    )
    target = _make_target(evidence=ev)

    # Missing original PDF for real reproduction MUST fail.
    _, recon_missing = reconcile_paper_and_repo(
        run_id="missing-pdf",
        target=target,
        target_sha256=sha256_canonical_json(target.model_dump()),
        repo_report=_make_repo_report([_lr_setting()]),
        paper=paper,
        original_pdf_path=None,
    )
    assert recon_missing.items[0].paper_evidence_verified is False
    assert any("original paper PDF" in i for i in recon_missing.items[0].paper_evidence_issues)

    # Tampered PDF bytes (hash mismatch vs StructuredPaper) MUST fail.
    tampered_pdf = tmp_path / "tampered.pdf"
    tampered_pdf.write_bytes(pdf_path.read_bytes() + b"%tampered")
    _, recon_tampered = reconcile_paper_and_repo(
        run_id="tampered-pdf",
        target=target,
        target_sha256=sha256_canonical_json(target.model_dump()),
        repo_report=_make_repo_report([_lr_setting()]),
        paper=paper,
        original_pdf_path=tampered_pdf,
    )
    assert recon_tampered.items[0].paper_evidence_verified is False
    assert any(
        "does not match original PDF" in i for i in recon_tampered.items[0].paper_evidence_issues
    )

    # CLI audit-config must reject mismatched original PDF vs StructuredPaper loudly.
    runs_dir = tmp_path / "runs"
    run_dir = runs_dir / "cli-tampered"
    run_dir.mkdir(parents=True)
    paper_file = tmp_path / "paper.json"
    paper_file.write_text(json.dumps(paper.model_dump()), encoding="utf-8")
    target_file = tmp_path / "target.json"
    target_file.write_text(json.dumps(target.model_dump()), encoding="utf-8")
    (run_dir / "repository_intelligence.json").write_text(
        json.dumps(_make_repo_report([_lr_setting()]).model_dump()), encoding="utf-8"
    )
    rc = main(
        [
            "--runs-dir",
            str(runs_dir),
            "audit-config",
            "cli-tampered",
            "--target",
            str(target_file),
            "--paper",
            str(paper_file),
            "--paper-pdf",
            str(tampered_pdf),
        ]
    )
    assert rc == 2


def test_multiple_conflicting_definitions_and_env_var_stay_needs_review() -> None:
    paper = _make_paper()
    ev = PaperEvidence(
        quote="We train with learning rate = 0.001.",
        locator="page:1:el:e1:bbox:72.0,600.0,420.0,612.0",
        source_sha256=paper.source_sha256,
        verified=False,
    )
    target = _make_target(evidence=ev)
    settings = [
        _lr_setting(value="0.001", evidence_state="confirmed_consumed", locator="train.py:L10"),
        _lr_setting(value="0.01", evidence_state="declared", locator="config.yaml:L2"),
    ]
    _, recon = reconcile_paper_and_repo(
        run_id="conflict-defs",
        target=target,
        target_sha256=sha256_canonical_json(target.model_dump()),
        repo_report=_make_repo_report(settings),
        paper=paper,
    )
    item = recon.items[0]
    assert item.resolution_status == "needs_review"
    assert recon.direction_a_matched == 0
    assert recon.overall_status == "needs_review"

    env_settings = [
        _lr_setting(
            value=None,
            value_kind="env_var",
            raw_expression="os.environ.get('LR')",
            evidence_state="referenced",
        )
    ]
    _, env_recon = reconcile_paper_and_repo(
        run_id="env-var",
        target=target,
        target_sha256=sha256_canonical_json(target.model_dump()),
        repo_report=_make_repo_report(env_settings),
        paper=paper,
    )
    assert env_recon.items[0].finding == "paper_partially_implemented"
    assert env_recon.items[0].resolution_status == "needs_review"


def test_undocumented_declared_setting_not_marked_resolved() -> None:
    paper = _make_paper()
    ev = PaperEvidence(
        quote="We train with learning rate = 0.001.",
        locator="page:1:el:e1:bbox:72.0,600.0,420.0,612.0",
        source_sha256=paper.source_sha256,
        verified=False,
    )
    target = _make_target(evidence=ev)
    unused_seed = ExtractedSetting(
        key="seed",
        value="42",
        value_kind="literal",
        evidence_state="declared",
        file_path="train.py",
        line_locator="train.py:L2",
        source_sha256="b" * 64,
        parser_type="python_ast",
        extraction_method="test",
        category_hint="seed",
    )
    _, recon = reconcile_paper_and_repo(
        run_id="undoc-declared",
        target=target,
        target_sha256=sha256_canonical_json(target.model_dump()),
        repo_report=_make_repo_report([_lr_setting(), unused_seed]),
        paper=paper,
    )
    seed_item = next(i for i in recon.items if i.setting_name == "seed")
    assert seed_item.finding == "paper_missing"
    assert seed_item.resolution_status == "needs_review"


def test_cli_audit_config_rejects_synthetic_paper_for_real_target(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    run_dir = runs_dir / "real-vs-syn"
    run_dir.mkdir(parents=True)
    syn_paper = _make_paper(is_synthetic=True)
    paper_path = tmp_path / "syn_paper.json"
    paper_path.write_text(json.dumps(syn_paper.model_dump()), encoding="utf-8")

    ev = PaperEvidence(
        quote="We train with learning rate = 0.001.",
        locator="page:1:el:e1:bbox:72.0,600.0,420.0,612.0",
        source_sha256=syn_paper.source_sha256,
        verified=True,
    )
    real_target = _make_target(evidence=ev, run_kind="real_reproduction", is_synthetic=False)
    target_path = tmp_path / "target.json"
    target_path.write_text(json.dumps(real_target.model_dump()), encoding="utf-8")

    intel = _make_repo_report([_lr_setting()])
    (run_dir / "repository_intelligence.json").write_text(
        json.dumps(intel.model_dump()), encoding="utf-8"
    )

    rc = main(
        [
            "--runs-dir",
            str(runs_dir),
            "audit-config",
            "real-vs-syn",
            "--target",
            str(target_path),
            "--paper",
            str(paper_path),
        ]
    )
    assert rc == 2
