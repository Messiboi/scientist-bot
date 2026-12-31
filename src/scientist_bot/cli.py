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
from scientist_bot.core.run_store import RunStore
from scientist_bot.core.security import PathValidationError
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

    parser.print_help()
    return 2
