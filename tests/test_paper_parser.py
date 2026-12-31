"""Tests for local PDF parsing via OpenDataLoaderPaperParser and quote verification."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from scientist_bot.adapters.paper_parser import (
    LocalTextPaperParser,
    OpenDataLoaderPaperParser,
    PaperParsingError,
    RuntimeDependencyError,
    verify_quote_in_structured_paper,
)
from scientist_bot.cli import main
from scientist_bot.core.hashing import sha256_file
from scientist_bot.schemas.paper import PaperElement, PaperParseMetadata, StructuredPaper

FIXTURE_PDF = Path(__file__).parent / "fixtures" / "synthetic_paper.pdf"


def _odl_available() -> bool:
    try:
        import opendataloader_pdf  # noqa: F401
    except ImportError:
        return False
    return shutil.which("java") is not None


def test_local_text_parser_rejects_pdf() -> None:
    with pytest.raises(ValueError, match="OpenDataLoaderPaperParser"):
        LocalTextPaperParser().parse(FIXTURE_PDF)


def test_opendataloader_missing_pdf_and_empty_pdf(tmp_path: Path) -> None:
    parser = OpenDataLoaderPaperParser()
    with pytest.raises(FileNotFoundError):
        parser.parse_structured(tmp_path / "does_not_exist.pdf")

    empty_pdf = tmp_path / "empty.pdf"
    empty_pdf.write_bytes(b"")
    with pytest.raises(PaperParsingError, match="empty"):
        parser.parse_structured(empty_pdf)

    wrong_ext = tmp_path / "notes.txt"
    wrong_ext.write_text("hello", encoding="utf-8")
    with pytest.raises(ValueError, match=r"only \.pdf"):
        parser.parse_structured(wrong_ext)


def test_opendataloader_reports_missing_java_gracefully(monkeypatch: pytest.MonkeyPatch) -> None:
    parser = OpenDataLoaderPaperParser()
    monkeypatch.setattr("scientist_bot.adapters.paper_parser._find_java_binary", lambda: None)
    with pytest.raises(RuntimeDependencyError, match="Java 11\\+"):
        parser.check_runtime()


def test_quote_verification_unit() -> None:
    paper = StructuredPaper(
        source_path="sample.pdf",
        source_sha256="a" * 64,
        title="Sample",
        metadata=PaperParseMetadata(
            parser_name="test",
            page_count=1,
            element_count=1,
            table_count=0,
            figure_count=0,
            character_count=55,
            extracted_at_utc="2026-12-31T00:00:00+00:00",
            is_complete=True,
        ),
        full_text="Closed-form OLS achieves RMSE = 0.295258 on n = 60.",
        elements=[
            PaperElement(
                element_id="e1",
                element_type="paragraph",
                page_number=1,
                bbox=[72.0, 600.0, 400.0, 612.0],
                text="Closed-form OLS achieves RMSE = 0.295258 on n = 60.",
                locator="page:1:el:e1:bbox:72.0,600.0,400.0,612.0",
            )
        ],
    )
    hit = verify_quote_in_structured_paper(paper, "OLS achieves   RMSE = 0.295258")
    assert hit.verified is True
    assert hit.matched_page == 1
    assert hit.matched_bbox == [72.0, 600.0, 400.0, 612.0]
    assert hit.matched_locator == "page:1:el:e1:bbox:72.0,600.0,400.0,612.0"

    miss = verify_quote_in_structured_paper(paper, "RMSE = 0.999999")
    assert miss.verified is False
    assert miss.matched_locator is None


@pytest.mark.skipif(not _odl_available(), reason="opendataloader-pdf or Java not installed")
def test_opendataloader_parses_synthetic_pdf_fixture(tmp_path: Path) -> None:
    parser = OpenDataLoaderPaperParser()
    structured = parser.parse_structured(FIXTURE_PDF)

    assert structured.source_sha256 == sha256_file(FIXTURE_PDF)
    assert structured.metadata.parser_name == "opendataloader_pdf"
    assert structured.metadata.page_count == 2
    assert structured.metadata.is_complete is True
    assert structured.metadata.element_count >= 5
    assert structured.metadata.table_count == 1
    assert structured.metadata.figure_count >= 1

    # Verify table content extracted properly.
    table = structured.tables[0]
    assert table.page_number == 1
    assert table.bbox is not None and len(table.bbox) == 4
    assert table.num_rows == 3
    assert table.num_columns == 4
    assert any("Closed-Form OLS" in row[0] for row in table.rows)
    assert any("0.295258" in " ".join(row) for row in table.rows)

    # Verify figure caption detected honestly as caption_only for vector line art.
    assert any(fig.extraction_mode == "caption_only" for fig in structured.figures)
    assert any("captions only" in w for w in structured.metadata.warnings)

    # Verify quote grounding returns exact page and bounding-box locator.
    q_hit = verify_quote_in_structured_paper(structured, "RMSE = 0.295258")
    assert q_hit.verified is True
    assert q_hit.matched_page == 1
    assert q_hit.matched_locator is not None and "page:1:" in q_hit.matched_locator

    q_miss = verify_quote_in_structured_paper(structured, "this quote is fabricated 999")
    assert q_miss.verified is False

    # Verify PaperParser protocol compatibility.
    parsed_doc = parser.parse(FIXTURE_PDF)
    assert parsed_doc.source_sha256 == structured.source_sha256
    assert "page_1" in parsed_doc.sections
    assert "page_2" in parsed_doc.sections

    # Verify CLI parse-paper subcommand with --output and --verify-quote.
    out_json = tmp_path / "parsed_paper.json"
    rc = main(
        [
            "parse-paper",
            str(FIXTURE_PDF),
            "--output",
            str(out_json),
            "--verify-quote",
            "seed = 42",
            "--json",
        ]
    )
    assert rc == 0
    assert out_json.is_file()
    saved = json.loads(out_json.read_text(encoding="utf-8"))
    assert saved["source_sha256"] == structured.source_sha256

    rc_miss = main(["parse-paper", str(FIXTURE_PDF), "--verify-quote", "nonexistent xyzzy claim"])
    assert rc_miss == 1
