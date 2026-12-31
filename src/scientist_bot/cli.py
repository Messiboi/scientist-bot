"""Command-line interface for Scientist Bot (``scientist``)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from scientist_bot import __version__
from scientist_bot.adapters.paper_parser import (
    OpenDataLoaderPaperParser,
    PaperParsingError,
    RuntimeDependencyError,
    verify_quote_in_structured_paper,
)
from scientist_bot.adapters.r_analyzer import (
    analyze_r_file,
    build_r_runtime_spec,
)
from scientist_bot.adapters.repo_acquisition import (
    GitHubRepoAcquirer,
    RepositoryAcquisitionError,
)
from scientist_bot.analysis import (
    analyze_repository_directory,
    audit_csv_dataset,
    build_reconciliation_knowledge_graph,
    compare_csv_datasets,
    reconcile_paper_and_repo,
)
from scientist_bot.core.hashing import sha256_file
from scientist_bot.core.run_store import RunStore
from scientist_bot.core.security import PathValidationError
from scientist_bot.planning import (
    build_deterministic_research_plan,
    hash_research_brief,
    hash_research_plan,
    validate_research_plan,
)
from scientist_bot.schemas.evidence import TargetContract
from scientist_bot.schemas.paper import StructuredPaper
from scientist_bot.schemas.planning import ResearchBrief, ResearchPlan, ResearchPlanValidation
from scientist_bot.schemas.repository import ReconciliationReport, RepositoryIntelligenceReport
from scientist_bot.tools import build_default_tool_registry
from scientist_bot.verification.validators import validate_run_directory
from scientist_bot.workflows.synthetic_demo import SYNTHETIC_DISCLAIMER, run_synthetic_demo


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="scientist",
        description=(
            "Scientist Bot — evidence-backed scientific research and reproducibility workbench. "
            "v0.1 includes the core typed contracts, SHA-256 provenance, independent evaluator, "
            "and a deterministic SYNTHETIC demonstration."
        ),
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"scientist-bot {__version__}",
    )
    parser.add_argument(
        "--runs-dir",
        type=Path,
        default=None,
        help="Override base directory for persistent runs (default: ~/.scientist-bot/runs).",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    demo_parser = subparsers.add_parser(
        "demo",
        help="Run the deterministic SYNTHETIC OLS demonstration (not a real paper reproduction).",
    )
    demo_parser.add_argument(
        "--run-id",
        default=None,
        help="Optional explicit run ID (must be unique and path-safe).",
    )
    demo_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON summary.",
    )

    inspect_parser = subparsers.add_parser(
        "inspect-run",
        help="Inspect a persisted run manifest, report, and provenance summary.",
    )
    inspect_parser.add_argument("run_id", help="Identifier of the persisted run.")
    inspect_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit full structured JSON summary.",
    )

    validate_parser = subparsers.add_parser(
        "validate",
        help="Deterministically validate schemas, SHA-256 hashes, approval, and provenance.",
    )
    validate_parser.add_argument("run_id", help="Identifier of the persisted run.")
    validate_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON validation report.",
    )

    parse_parser = subparsers.add_parser(
        "parse-paper",
        help="Locally parse a PDF with OpenDataLoader PDF (zero-cost, offline, no APIs).",
    )
    parse_parser.add_argument("pdf_path", type=Path, help="Path to a local PDF file.")
    parse_parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Optional path to write the structured JSON representation.",
    )
    parse_parser.add_argument(
        "--verify-quote",
        default=None,
        help="Optional quote string to verify deterministically against extracted content.",
    )
    parse_parser.add_argument(
        "--json",
        action="store_true",
        help="Emit full structured JSON summary to stdout.",
    )

    repo_parser = subparsers.add_parser(
        "inspect-repo",
        help="Acquire a public GitHub repo (no checkout/execution) and inspect it statically.",
    )
    repo_parser.add_argument("github_url", help="Public https://github.com/<owner>/<repo> URL.")
    repo_ref_group = repo_parser.add_mutually_exclusive_group()
    repo_ref_group.add_argument("--ref", default=None, help="Branch or tag name to resolve.")
    repo_ref_group.add_argument("--commit", default=None, help="Pinned 40-char commit SHA.")
    repo_parser.add_argument("--run-id", required=True, help="New unique run identifier.")
    repo_parser.add_argument("--json", action="store_true", help="Emit JSON summary.")

    audit_parser = subparsers.add_parser(
        "audit-config",
        help="Reconcile a frozen target.json contract against an inspected run's repository.",
    )
    audit_parser.add_argument("run_id", help="Run ID created by inspect-repo.")
    audit_parser.add_argument("--target", type=Path, required=True, help="Path to target.json.")
    audit_parser.add_argument(
        "--paper",
        type=Path,
        default=None,
        help=(
            "Optional path to parsed StructuredPaper JSON (defaults to "
            "<run_dir>/paper/structured_paper.json if present)."
        ),
    )
    audit_parser.add_argument(
        "--paper-pdf",
        type=Path,
        default=None,
        help=(
            "Optional path to the original source PDF bytes to bind StructuredPaper SHA-256 "
            "(defaults to <run_dir>/paper/original.pdf if present)."
        ),
    )
    audit_parser.add_argument("--json", action="store_true", help="Emit JSON summary.")

    inspect_cfg_parser = subparsers.add_parser(
        "inspect-config",
        help="Display extracted static configuration settings and entrypoints for a run.",
    )
    inspect_cfg_parser.add_argument(
        "run_id", help="Run ID containing repository_intelligence.json."
    )
    inspect_cfg_parser.add_argument("--json", action="store_true", help="Emit JSON output.")

    audit_report_parser = subparsers.add_parser(
        "audit-report",
        help="Display bidirectional paper-vs-code reconciliation findings for a run.",
    )
    audit_report_parser.add_argument("run_id", help="Run ID containing reconciliation_report.json.")
    audit_report_parser.add_argument("--json", action="store_true", help="Emit JSON output.")

    plan_parser = subparsers.add_parser(
        "plan-research",
        help="Generate, validate, and persist a dependency-aware ResearchPlan from a brief.",
    )
    plan_parser.add_argument("--brief", type=Path, required=True, help="Path to brief JSON.")
    plan_parser.add_argument("--run-id", required=True, help="New unique run identifier.")
    plan_parser.add_argument("--json", action="store_true", help="Emit JSON output.")

    inspect_plan_parser = subparsers.add_parser(
        "inspect-plan",
        help="Display summary of a persisted ResearchPlan, tools, and gaps.",
    )
    inspect_plan_parser.add_argument("run_id", help="Run ID containing validated_plan.json.")
    inspect_plan_parser.add_argument("--json", action="store_true", help="Emit JSON output.")

    val_plan_parser = subparsers.add_parser(
        "validate-plan",
        help="Re-validate a persisted ResearchPlan DAG, hashes, and tool gates.",
    )
    val_plan_parser.add_argument("run_id", help="Run ID containing brief and plan artifacts.")
    val_plan_parser.add_argument("--json", action="store_true", help="Emit JSON output.")

    inspect_r_parser = subparsers.add_parser(
        "inspect-r",
        help="Statically analyze an R source file without executing Rscript or package installs.",
    )
    inspect_r_parser.add_argument("r_path", type=Path, help="Path to a local .R source file.")
    inspect_r_parser.add_argument(
        "--desired-r-version",
        default=None,
        help="Optional paper-reported R version (e.g. 4.5.0) to compare against local runtime.",
    )
    inspect_r_parser.add_argument("--json", action="store_true", help="Emit JSON output.")

    audit_ds_parser = subparsers.add_parser(
        "audit-dataset",
        help="Independently audit a CSV dataset (and optionally compare against a second CSV).",
    )
    audit_ds_parser.add_argument("csv_path", type=Path, help="Path to canonical CSV dataset.")
    audit_ds_parser.add_argument(
        "--no-header",
        action="store_true",
        help="Treat the first row as data rather than column headers.",
    )
    audit_ds_parser.add_argument("--id-col", default=None, help="Optional ID column name.")
    audit_ds_parser.add_argument("--target-col", default=None, help="Optional target column name.")
    audit_ds_parser.add_argument(
        "--expected-sha256",
        default=None,
        help="Optional expected SHA-256 hex digest to verify.",
    )
    audit_ds_parser.add_argument(
        "--compare",
        type=Path,
        default=None,
        help="Optional candidate CSV path for cell-by-cell comparison.",
    )
    audit_ds_parser.add_argument(
        "--cand-no-header",
        action="store_true",
        help="Treat the candidate CSV first row as data (default expects header).",
    )
    audit_ds_parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    return parser


def _cmd_demo(store: RunStore, args: argparse.Namespace) -> int:
    try:
        outcome = run_synthetic_demo(store=store, run_id=args.run_id)
    except (FileExistsError, PathValidationError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    payload = {
        "run_id": outcome.run_id,
        "run_dir": str(outcome.run_dir),
        "is_synthetic": True,
        "disclaimer": SYNTHETIC_DISCLAIMER,
        "target_rmse": outcome.target_rmse,
        "independently_computed_rmse": outcome.computed_rmse,
        "verdict": outcome.verdict,
        "validation_valid": outcome.validation.valid,
    }
    if args.json:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print("=== SYNTHETIC DEMONSTRATION (NOT A REAL SCIENTIFIC REPRODUCTION) ===")
        print(f"Run ID:        {outcome.run_id}")
        print(f"Run Directory: {outcome.run_dir}")
        print(f"Target RMSE:   {outcome.target_rmse:.8f}")
        print(f"Computed RMSE: {outcome.computed_rmse:.8f}")
        print(f"Verdict:       {outcome.verdict}")
        print(f"Validation:    {'PASS' if outcome.validation.valid else 'FAIL'}")
        print("")
        print(f"Inspect:  scientist inspect-run {outcome.run_id}")
        print(f"Validate: scientist validate {outcome.run_id}")
    return 0 if outcome.validation.valid else 1


def _cmd_inspect_run(store: RunStore, args: argparse.Namespace) -> int:
    try:
        run_dir = store.run_dir(args.run_id)
    except PathValidationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if not run_dir.is_dir():
        print(
            f"ERROR: run not found: {args.run_id} (searched in {store.base_dir})",
            file=sys.stderr,
        )
        return 1

    report_path = run_dir / "final_report.json"
    manifest_path = run_dir / "execution_manifest.json"
    prov_path = run_dir / "provenance.json"

    summary: dict[str, object] = {
        "run_id": args.run_id,
        "run_dir": str(run_dir),
        "files": sorted(
            p.relative_to(run_dir).as_posix() for p in run_dir.rglob("*") if p.is_file()
        ),
    }
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        summary["manifest"] = {
            "run_kind": manifest.get("run_kind"),
            "is_synthetic": manifest.get("is_synthetic"),
            "status": manifest.get("status"),
            "backend": manifest.get("backend"),
            "selected_experiment": manifest.get("selected_experiment"),
        }
    if report_path.is_file():
        report = json.loads(report_path.read_text(encoding="utf-8"))
        summary["report"] = {
            "disclaimer": report.get("disclaimer"),
            "metric_name": report.get("metric_name"),
            "target_value": report.get("paper_target_value"),
            "achieved_value": report.get("achieved_value"),
            "independently_computed_value": report.get("independently_computed_value"),
            "execution_status": report.get("execution_status"),
            "verdict": report.get("comparison", {}).get("verdict"),
        }
    if prov_path.is_file():
        prov = json.loads(prov_path.read_text(encoding="utf-8"))
        summary["provenance_entry_count"] = len(prov.get("entries", []))

    if args.json:
        print(json.dumps(summary, indent=2, sort_keys=True))
    else:
        print(f"Run ID:        {summary['run_id']}")
        print(f"Run Directory: {summary['run_dir']}")
        if "manifest" in summary:
            m = summary["manifest"]
            assert isinstance(m, dict)
            print(f"Run Kind:      {m['run_kind']} (synthetic={m['is_synthetic']})")
            print(f"Experiment:    {m['selected_experiment']}")
            print(f"Backend:       {m['backend']}")
        if "report" in summary:
            r = summary["report"]
            assert isinstance(r, dict)
            print(f"Status:        {r['execution_status']}")
            print(
                f"Metric ({r['metric_name']}): target={r['target_value']} "
                f"computed={r['independently_computed_value']} verdict={r['verdict']}"
            )
            print(f"Disclaimer:    {r['disclaimer']}")
        if "provenance_entry_count" in summary:
            print(f"Provenance:    {summary['provenance_entry_count']} hashed artifacts")
        files = summary["files"]
        assert isinstance(files, list)
        print(f"Files ({len(files)}):")
        for rel in files:
            print(f"  - {rel}")
    return 0


def _cmd_validate(store: RunStore, args: argparse.Namespace) -> int:
    try:
        run_dir = store.run_dir(args.run_id)
    except PathValidationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    result = validate_run_directory(run_dir)
    if args.json:
        print(json.dumps(result.to_dict(), indent=2, sort_keys=True))
    else:
        status_label = "VALID" if result.valid else "INVALID"
        print(f"Validation for {result.run_id}: {status_label}")
        if result.checks_passed:
            print("Checks passed:")
            for check in result.checks_passed:
                print(f"  [PASS] {check}")
        if result.errors:
            print("Errors:")
            for error in result.errors:
                print(f"  [FAIL] {error}")
        if result.warnings:
            print("Warnings:")
            for warning in result.warnings:
                print(f"  [WARN] {warning}")
    return 0 if result.valid else 1


def _cmd_parse_paper(args: argparse.Namespace) -> int:
    parser = OpenDataLoaderPaperParser()
    try:
        paper = parser.parse_structured(args.pdf_path)
    except (FileNotFoundError, ValueError, RuntimeDependencyError, PaperParsingError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    quote_result = (
        verify_quote_in_structured_paper(paper, args.verify_quote)
        if args.verify_quote is not None
        else None
    )

    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(paper.model_dump(), indent=2, sort_keys=True, ensure_ascii=True) + "\n",
            encoding="utf-8",
        )

    if args.json:
        payload: dict[str, object] = {
            "paper": paper.model_dump(),
        }
        if quote_result is not None:
            payload["quote_verification"] = quote_result.model_dump()
        print(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=True))
    else:
        meta = paper.metadata
        print(f"Source:       {paper.source_path}")
        print(f"SHA-256:      {paper.source_sha256}")
        print(f"Title:        {paper.title or '(not detected)'}")
        print(f"Parser:       {meta.parser_name} ({meta.parser_version or 'unknown'})")
        print(f"Runtime:      {meta.runtime_info or 'unknown'}")
        print(
            f"Counts:       pages={meta.page_count} elements={meta.element_count} "
            f"tables={meta.table_count} figures={meta.figure_count} chars={meta.character_count}"
        )
        print(f"Complete:     {meta.is_complete}")
        if args.output is not None:
            print(f"Saved JSON:   {args.output}")
        if quote_result is not None:
            status = "VERIFIED" if quote_result.verified else "NOT FOUND"
            print(f"Quote Check:  {status} ({quote_result.reason})")
            if quote_result.matched_locator:
                print(f"Locator:      {quote_result.matched_locator}")
        if meta.warnings:
            print("Warnings:")
            for warning in meta.warnings:
                print(f"  [WARN] {warning}")

    if quote_result is not None and not quote_result.verified:
        return 1
    return 0


def _cmd_inspect_repo(store: RunStore, args: argparse.Namespace) -> int:
    try:
        run_dir = store.create_run(args.run_id)
        repo_dest = run_dir / "workspace" / "repo"
        acquisition = GitHubRepoAcquirer().acquire(
            args.github_url,
            repo_dest,
            ref=args.ref,
            commit=args.commit,
        )
        store.write_json(args.run_id, "repo_acquisition.json", acquisition.model_dump())
        report = analyze_repository_directory(
            repo_dest,
            run_id=args.run_id,
            acquisition=acquisition,
        )
        store.write_json(args.run_id, "repository_intelligence.json", report.model_dump())
    except (FileExistsError, PathValidationError, RepositoryAcquisitionError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report.model_dump(), indent=2, sort_keys=True, ensure_ascii=True))
    else:
        print(f"Run ID:         {report.run_id}")
        print(f"Repository:     {acquisition.repository_url}")
        print(f"Resolved SHA:   {acquisition.resolved_commit}")
        print(f"Files:          {len(report.files_inspected)} ({acquisition.total_bytes} bytes)")
        print(f"Configs:        {len(report.config_files)}")
        print(f"Entrypoints:    {len(report.entrypoint_candidates)}")
        print(f"Settings:       {len(report.extracted_settings)}")
        print(f"Dependencies:   {len(report.dependency_declarations)}")
        print(f"LFS Pointers:   {len(acquisition.lfs_pointers_detected)}")
        print(f"Symlinks Skip:  {len(acquisition.symlinks_detected)}")
        if report.warnings:
            print("Warnings:")
            for w in report.warnings[:10]:
                print(f"  [WARN] {w}")
    return 0


def _cmd_audit_config(store: RunStore, args: argparse.Namespace) -> int:
    try:
        run_dir = store.run_dir(args.run_id)
        if not args.target.is_file():
            print(f"ERROR: target file not found: {args.target}", file=sys.stderr)
            return 2
        intel_path = run_dir / "repository_intelligence.json"
        if not intel_path.is_file():
            print(
                f"ERROR: repository_intelligence.json not found for run {args.run_id!r}",
                file=sys.stderr,
            )
            return 1
        target_raw = json.loads(args.target.read_text(encoding="utf-8"))
        target = TargetContract.model_validate(target_raw)
        target_sha = sha256_file(args.target)
        store.write_bytes(args.run_id, "target.json", args.target.read_bytes())

        paper_path: Path | None = args.paper
        if paper_path is not None and not paper_path.is_file():
            print(f"ERROR: paper artifact not found: {paper_path}", file=sys.stderr)
            return 2
        if paper_path is None:
            default_paper_path = run_dir / "paper" / "structured_paper.json"
            if default_paper_path.is_file():
                paper_path = default_paper_path

        pdf_path: Path | None = args.paper_pdf
        if pdf_path is not None and not pdf_path.is_file():
            print(f"ERROR: original PDF not found: {pdf_path}", file=sys.stderr)
            return 2
        if pdf_path is None:
            default_pdf_path = run_dir / "paper" / "original.pdf"
            if default_pdf_path.is_file():
                pdf_path = default_pdf_path

        structured_paper: StructuredPaper | None = None
        if paper_path is not None:
            structured_paper = StructuredPaper.model_validate(
                json.loads(paper_path.read_text(encoding="utf-8"))
            )
            if target.run_kind != "synthetic_demo" and structured_paper.metadata.is_synthetic:
                print(
                    "ERROR: synthetic StructuredPaper artifact cannot be used for a "
                    f"{target.run_kind!r} target.",
                    file=sys.stderr,
                )
                return 2
            if pdf_path is not None:
                actual_pdf_sha = sha256_file(pdf_path)
                if structured_paper.source_sha256 != actual_pdf_sha:
                    print(
                        "ERROR: StructuredPaper source_sha256 does not match original PDF bytes "
                        f"({structured_paper.source_sha256[:12]}... vs {actual_pdf_sha[:12]}...).",
                        file=sys.stderr,
                    )
                    return 2
                store.write_bytes(args.run_id, "paper/original.pdf", pdf_path.read_bytes())
            store.write_bytes(args.run_id, "paper/structured_paper.json", paper_path.read_bytes())
        elif pdf_path is not None:
            store.write_bytes(args.run_id, "paper/original.pdf", pdf_path.read_bytes())

        repo_report = RepositoryIntelligenceReport.model_validate(
            json.loads(intel_path.read_text(encoding="utf-8"))
        )
        audit, recon = reconcile_paper_and_repo(
            run_id=args.run_id,
            target=target,
            target_sha256=target_sha,
            repo_report=repo_report,
            paper=structured_paper,
            original_pdf_path=pdf_path,
        )
        kg = build_reconciliation_knowledge_graph(
            graph_id=f"kg-{args.run_id}",
            target=target,
            target_sha256=target_sha,
            repo_report=repo_report,
            recon_report=recon,
        )
        store.write_json(args.run_id, "configuration_audit.json", audit.model_dump())
        store.write_json(args.run_id, "reconciliation_report.json", recon.model_dump())
        store.write_json(args.run_id, "knowledge_graph.json", kg.model_dump())
    except (PathValidationError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(recon.model_dump(), indent=2, sort_keys=True, ensure_ascii=True))
    else:
        print(f"Run ID:         {recon.run_id}")
        print(f"Overall Status: {recon.overall_status}")
        print(f"Commit:         {recon.repository_commit}")
        print(
            f"Paper Evidence: {recon.paper_verified_count} verified, "
            f"{recon.paper_unverified_count} unverified"
        )
        print(
            f"Direction A:    {recon.direction_a_matched}/{recon.direction_a_total} "
            f"verified+consumed matches ({recon.direction_a_candidate_matches} candidate)"
        )
        print(f"Direction B:    {recon.direction_b_undocumented} undocumented repo settings")
        print(f"Code States:    {recon.code_state_counts}")
        print(f"Summary:        {recon.summary_counts}")
    return 0


def _cmd_inspect_config(store: RunStore, args: argparse.Namespace) -> int:
    try:
        run_dir = store.run_dir(args.run_id)
    except PathValidationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    intel_path = run_dir / "repository_intelligence.json"
    if not intel_path.is_file():
        print(f"ERROR: repository_intelligence.json not found for {args.run_id!r}", file=sys.stderr)
        return 1
    report = RepositoryIntelligenceReport.model_validate(
        json.loads(intel_path.read_text(encoding="utf-8"))
    )
    if args.json:
        print(json.dumps(report.model_dump(), indent=2, sort_keys=True, ensure_ascii=True))
    else:
        print(f"Run ID: {report.run_id} ({report.acquisition.resolved_commit[:12]})")
        print(f"Config files ({len(report.config_files)}): {', '.join(report.config_files)}")
        print(f"Extracted settings ({len(report.extracted_settings)}):")
        for s in report.extracted_settings:
            val_display = s.value if s.value is not None else (s.raw_expression or "<unresolved>")
            print(
                f"  - [{s.category_hint}] {s.key} = {val_display} "
                f"({s.value_kind}, {s.evidence_state}) @ {s.line_locator}"
            )
    return 0


def _cmd_audit_report(store: RunStore, args: argparse.Namespace) -> int:
    try:
        run_dir = store.run_dir(args.run_id)
    except PathValidationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    recon_path = run_dir / "reconciliation_report.json"
    if not recon_path.is_file():
        print(f"ERROR: reconciliation_report.json not found for {args.run_id!r}", file=sys.stderr)
        return 1
    recon = ReconciliationReport.model_validate(json.loads(recon_path.read_text(encoding="utf-8")))
    if args.json:
        print(json.dumps(recon.model_dump(), indent=2, sort_keys=True, ensure_ascii=True))
    else:
        print(f"Reconciliation Report: {recon.run_id}")
        print(f"Overall Status:        {recon.overall_status}")
        print(f"Repository Commit:     {recon.repository_commit}")
        print(f"Counts:                {recon.summary_counts}")
        print("Findings:")
        for item in recon.items:
            print(
                f"  - [{item.finding} | {item.resolution_status}] {item.setting_name}: "
                f"paper={item.paper_value!r} code={item.code_value!r}"
            )
    return 0


def _cmd_plan_research(store: RunStore, args: argparse.Namespace) -> int:
    try:
        if not args.brief.is_file():
            print(f"ERROR: research brief not found: {args.brief}", file=sys.stderr)
            return 2
        brief = ResearchBrief.model_validate(json.loads(args.brief.read_text(encoding="utf-8")))
        store.create_run(args.run_id)
        registry = build_default_tool_registry()
        plan = build_deterministic_research_plan(
            brief, plan_id=f"plan-{args.run_id}", registry=registry
        )
        validation = validate_research_plan(plan, brief, registry=registry)
        brief_sha = hash_research_brief(brief)
        plan_sha = hash_research_plan(plan)

        store.write_json(args.run_id, "research_brief.json", brief.model_dump())
        store.write_json(args.run_id, "candidate_plan.json", plan.model_dump())
        store.write_json(args.run_id, "validated_plan.json", plan.model_dump())
        store.write_json(args.run_id, "plan_validation.json", validation.model_dump())
        store.write_json(
            args.run_id,
            "tool_selections.json",
            {
                "selections": [
                    t.tool_selection.model_dump() for t in plan.tasks if t.tool_selection
                ],
                "tool_gaps": [g.model_dump() for g in plan.tool_gaps],
            },
        )
        store.write_json(
            args.run_id,
            "plan_provenance.json",
            {
                "run_id": args.run_id,
                "brief_sha256": brief_sha,
                "plan_sha256": plan_sha,
                "planner_source": plan.planner_source,
                "is_synthetic": plan.is_synthetic,
            },
        )
    except (FileExistsError, PathValidationError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(
            json.dumps(
                {
                    "plan": plan.model_dump(),
                    "validation": validation.model_dump(),
                },
                indent=2,
                sort_keys=True,
                ensure_ascii=True,
            )
        )
    else:
        print(f"Run ID:           {args.run_id}")
        print(f"Plan ID:          {plan.plan_id} (sha256={plan_sha[:12]}...)")
        print(f"Valid DAG:        {validation.valid}")
        print(
            f"Tasks:            {len(plan.tasks)} across {len(validation.parallel_stages)} stages"
        )
        print(f"Ready:            {validation.ready_tasks}")
        print(f"Blocked:          {validation.blocked_tasks}")
        print(f"Awaiting Appr.:   {validation.awaiting_approval_tasks}")
        print(f"Tool Gaps:        {len(plan.tool_gaps)}")
    return 0 if validation.valid else 1


def _cmd_inspect_plan(store: RunStore, args: argparse.Namespace) -> int:
    try:
        run_dir = store.run_dir(args.run_id)
    except PathValidationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    plan_path = run_dir / "validated_plan.json"
    if not plan_path.is_file():
        print(f"ERROR: validated_plan.json not found for {args.run_id!r}", file=sys.stderr)
        return 1
    plan = ResearchPlan.model_validate(json.loads(plan_path.read_text(encoding="utf-8")))
    if args.json:
        print(json.dumps(plan.model_dump(), indent=2, sort_keys=True, ensure_ascii=True))
    else:
        print(f"Plan ID: {plan.plan_id} ({plan.planner_source}, synthetic={plan.is_synthetic})")
        print(f"Title:   {plan.title}")
        print(f"Tasks ({len(plan.tasks)}):")
        for task in plan.tasks:
            tool_note = (
                f"tool={task.tool_selection.selection_status}" if task.tool_selection else "no-tool"
            )
            deps = [d.task_id for d in task.dependencies]
            print(f"  - [{task.status}] {task.task_id} ({task.category}, {tool_note}) deps={deps}")
        if plan.tool_gaps:
            print(f"Tool Gaps ({len(plan.tool_gaps)}):")
            for gap in plan.tool_gaps:
                print(f"  - {gap.gap_id}: missing {gap.missing_capability}")
    return 0


def _cmd_validate_plan(store: RunStore, args: argparse.Namespace) -> int:
    try:
        run_dir = store.run_dir(args.run_id)
    except PathValidationError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    brief_path = run_dir / "research_brief.json"
    plan_path = run_dir / "validated_plan.json"
    if not brief_path.is_file() or not plan_path.is_file():
        print(f"ERROR: missing brief or plan artifacts for {args.run_id!r}", file=sys.stderr)
        return 1
    brief = ResearchBrief.model_validate(json.loads(brief_path.read_text(encoding="utf-8")))
    plan = ResearchPlan.model_validate(json.loads(plan_path.read_text(encoding="utf-8")))
    result: ResearchPlanValidation = validate_research_plan(
        plan, brief, registry=build_default_tool_registry()
    )
    if args.json:
        print(json.dumps(result.model_dump(), indent=2, sort_keys=True, ensure_ascii=True))
    else:
        print(f"Plan Validation for {result.plan_id}: {'VALID' if result.valid else 'INVALID'}")
        print(f"Parallel stages: {result.parallel_stages}")
        if result.errors:
            print("Errors:")
            for err in result.errors:
                print(f"  [FAIL] {err}")
        if result.warnings:
            print("Warnings:")
            for w in result.warnings:
                print(f"  [WARN] {w}")
    return 0 if result.valid else 1


def _cmd_inspect_r(args: argparse.Namespace) -> int:
    try:
        report = analyze_r_file(args.r_path)
        runtime_spec = build_r_runtime_spec(
            report,
            desired_r_version=args.desired_r_version,
            desired_version_source="cli_flag" if args.desired_r_version else "",
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(
            json.dumps(
                {
                    "analysis": report.model_dump(),
                    "runtime_spec": runtime_spec.model_dump(),
                },
                indent=2,
                sort_keys=True,
                ensure_ascii=True,
            )
        )
        return 0 if report.is_complete else 1

    print(f"R Source:      {report.source_path} ({report.line_count} lines, {report.size_bytes} B)")
    print(f"SHA-256:       {report.source_sha256}")
    print(f"Parser Mode:   {report.parser_mode} (complete={report.is_complete})")
    print(
        f"Counts:        functions={len(report.functions)} assignments={len(report.assignments)} "
        f"calls={len(report.calls)} pkgs={len({p.package_name for p in report.packages})}"
    )
    print(
        f"Runtime:       desired={runtime_spec.desired_r_version or 'unspecified'} "
        f"detected={runtime_spec.detected_r_version or 'NOT FOUND'} "
        f"unresolved_pkgs={len(runtime_spec.dependency_manifest.unresolved_packages)}"
    )
    if report.methodology_findings:
        print(f"Methodology Findings ({len(report.methodology_findings)}):")
        for f in report.methodology_findings:
            print(f"  [{f.severity.upper()}] {f.category}: {f.title} ({f.line_locator})")
    if report.security_risks:
        print(f"Security Risks (NOT executed, {len(report.security_risks)}):")
        for s in report.security_risks:
            print(f"  [{s.severity.upper()}] {s.title} ({s.line_locator})")
    if report.errors:
        print("Syntax/Scan Errors:")
        for err in report.errors:
            print(f"  [ERROR] {err}")
    return 0 if report.is_complete else 1


def _cmd_audit_dataset(args: argparse.Namespace) -> int:
    try:
        report = audit_csv_dataset(
            args.csv_path,
            has_header=not args.no_header,
            id_column=args.id_col,
            target_column=args.target_col,
            expected_sha256=args.expected_sha256,
        )
        comparison = (
            compare_csv_datasets(
                args.csv_path,
                args.compare,
                ref_has_header=not args.no_header,
                cand_has_header=not args.cand_no_header,
            )
            if args.compare is not None
            else None
        )
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.json:
        payload: dict[str, object] = {"audit": report.model_dump()}
        if comparison is not None:
            payload["comparison"] = comparison.model_dump()
        print(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=True))
    else:
        print(f"Dataset:       {report.file_name} ({report.size_bytes} bytes)")
        print(f"SHA-256:       {report.sha256}")
        print(
            f"Shape:         rows={report.row_count} cols={report.column_count} "
            f"header={report.header_present} valid={report.is_valid}"
        )
        print(
            f"Integrity:     missing={report.missing_total} dup_rows={report.duplicate_row_count} "
            f"row_len_mismatches={report.row_length_mismatches}"
        )
        if report.trailing_empty_columns:
            print(f"Trailing Empty: {report.trailing_empty_columns}")
        if report.target_distribution:
            print(
                f"Target Dist:   {report.target_distribution} "
                f"(balance={report.class_balance_ratio})"
            )
        if comparison is not None:
            print(
                f"Compare vs {comparison.candidate_name}: "
                f"identical_substantive={comparison.identical_substantive_data} "
                f"row_mm={comparison.row_mismatches} cell_mm={comparison.cell_mismatches} "
                f"max_diff={comparison.max_abs_numeric_diff}"
            )
            for diff in comparison.structural_differences:
                print(f"  [STRUCT] {diff}")
        for w in report.warnings:
            print(f"  [WARN] {w}")
        for e in report.errors:
            print(f"  [ERROR] {e}")

    ok = report.is_valid and (comparison is None or comparison.identical_substantive_data)
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    """Entry point for the ``scientist`` CLI."""
    parser = _build_parser()
    args = parser.parse_args(argv)
    store = RunStore(base_dir=args.runs_dir)

    if args.command == "demo":
        return _cmd_demo(store, args)
    if args.command == "inspect-run":
        return _cmd_inspect_run(store, args)
    if args.command == "validate":
        return _cmd_validate(store, args)
    if args.command == "parse-paper":
        return _cmd_parse_paper(args)
    if args.command == "inspect-repo":
        return _cmd_inspect_repo(store, args)
    if args.command == "audit-config":
        return _cmd_audit_config(store, args)
    if args.command == "inspect-config":
        return _cmd_inspect_config(store, args)
    if args.command == "audit-report":
        return _cmd_audit_report(store, args)
    if args.command == "plan-research":
        return _cmd_plan_research(store, args)
    if args.command == "inspect-plan":
        return _cmd_inspect_plan(store, args)
    if args.command == "validate-plan":
        return _cmd_validate_plan(store, args)
    if args.command == "inspect-r":
        return _cmd_inspect_r(args)
    if args.command == "audit-dataset":
        return _cmd_audit_dataset(args)

    parser.print_help()
    return 2
