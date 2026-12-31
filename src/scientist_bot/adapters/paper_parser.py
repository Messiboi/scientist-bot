"""Paper ingestion, local PDF parsing, and evidence-locator verification.

Supported parsers:
- ``LocalTextPaperParser``: dependency-free parser for ``.txt`` and ``.md`` files.
- ``OpenDataLoaderPaperParser``: optional free, local, offline PDF parser powered by
  ``opendataloader-pdf`` (Apache-2.0, zero Python deps, requires Java 11+).
  Does NOT invoke paid APIs or network hybrid mode.

Future optional candidates (evaluated, not yet implemented):
- Docling (MIT, secondary/hybrid parser candidate)
- GROBID (Apache-2.0, optional external metadata/bibliography service)
"""

from __future__ import annotations

import importlib.metadata
import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from scientist_bot.core.hashing import sha256_file
from scientist_bot.schemas.paper import (
    PaperElement,
    PaperFigure,
    PaperParseMetadata,
    PaperTable,
    QuoteVerificationResult,
    StructuredPaper,
)

_FIGURE_CAPTION_RE = re.compile(r"^\s*(?:Figure|Fig\.?)\s+\d+[.:]?", re.IGNORECASE)
_TABLE_CAPTION_RE = re.compile(r"^\s*Table\s+\d+[.:]?", re.IGNORECASE)
_JAVA_VERSION_RE = re.compile(
    r'(?:(?:openjdk|java)(?:\s+version)?\s+["\']?)(\d+)(?:\.(\d+))?',
    re.IGNORECASE,
)
_MIN_JAVA_MAJOR_VERSION = 11


class RuntimeDependencyError(RuntimeError):
    """Raised when an optional parser package or system runtime (e.g. Java) is missing."""


class PaperParsingError(RuntimeError):
    """Raised when a document cannot be parsed cleanly."""


@dataclass(frozen=True)
class ParsedDocument:
    """Normalized representation of an ingested paper or protocol document."""

    source_path: str
    source_sha256: str
    parser_name: str
    text: str
    sections: dict[str, str] = field(default_factory=dict)
    metadata: dict[str, str] = field(default_factory=dict)


@runtime_checkable
class PaperParser(Protocol):
    """Interface for converting PDF/text documents into verifiable text and locators."""

    name: str

    def parse(self, path: Path) -> ParsedDocument:
        """Parse a local paper document."""
        ...


class LocalTextPaperParser:
    """Minimal dependency-free parser for plain-text and Markdown documents."""

    name = "local_text_v1"

    def parse(self, path: Path) -> ParsedDocument:
        if not path.is_file():
            raise FileNotFoundError(f"document does not exist: {path}")
        if path.suffix.lower() not in {".txt", ".md"}:
            raise ValueError(
                f"LocalTextPaperParser supports only .txt and .md files, got {path.suffix!r}. "
                "Use OpenDataLoaderPaperParser for local PDF files."
            )
        content = path.read_text(encoding="utf-8")
        return ParsedDocument(
            source_path=path.name,
            source_sha256=sha256_file(path),
            parser_name=self.name,
            text=content,
            sections={"full_text": content},
        )


def _normalize_whitespace(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def _format_locator(page_number: int, element_id: str, bbox: list[float] | None) -> str:
    if bbox and len(bbox) == 4:
        coords = ",".join(f"{coord:.1f}" for coord in bbox)
        return f"page:{page_number}:el:{element_id}:bbox:{coords}"
    return f"page:{page_number}:el:{element_id}"


def _extract_cell_text(cell: dict[str, Any]) -> str:
    direct = cell.get("content")
    if isinstance(direct, str) and direct.strip():
        return _normalize_whitespace(direct)
    parts: list[str] = []
    for kid in cell.get("kids", []) or []:
        if isinstance(kid, dict):
            text = _collect_node_text(kid)
            if text:
                parts.append(text)
    return _normalize_whitespace(" ".join(parts))


def _collect_node_text(node: dict[str, Any]) -> str:
    parts: list[str] = []
    content = node.get("content")
    if isinstance(content, str) and content.strip():
        parts.append(content.strip())
    for list_item in node.get("list items", []) or []:
        if isinstance(list_item, dict):
            t = _collect_node_text(list_item)
            if t:
                parts.append(t)
    for kid in node.get("kids", []) or []:
        if isinstance(kid, dict):
            t = _collect_node_text(kid)
            if t:
                parts.append(t)
    return _normalize_whitespace(" ".join(parts))


def _find_java_binary() -> str | None:
    on_path = shutil.which("java")
    if on_path:
        return on_path
    java_home = os.environ.get("JAVA_HOME", "").strip()
    if java_home:
        candidate = Path(java_home) / "bin" / "java"
        if candidate.is_file():
            return str(candidate)
    return None


def parse_java_major_version(version_output: str | None) -> int | None:
    """Parse a major Java version number from ``java -version`` output.

    Handles modern versions (11, 17, 21, 11-ea, ``openjdk 21.0.2``) and legacy
    ``1.x`` numbering (e.g. ``1.8.0_402`` -> ``8``). Returns ``None`` when the
    output is missing or unparseable.
    """
    if not version_output or not version_output.strip():
        return None
    match = _JAVA_VERSION_RE.search(version_output)
    if not match:
        return None
    first = int(match.group(1))
    second = int(match.group(2)) if match.group(2) is not None else None
    if first == 1 and second is not None:
        return second
    return first


def _detect_java_version(java_bin: str) -> str | None:
    try:
        proc = subprocess.run(  # noqa: S603
            [java_bin, "-version"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
            shell=False,
        )
        output = (proc.stderr or proc.stdout).strip()
        return output.splitlines()[0] if output else None
    except OSError:
        return None


def verify_quote_in_structured_paper(
    paper: StructuredPaper,
    quote: str,
) -> QuoteVerificationResult:
    """Deterministically verify that ``quote`` appears in a ``StructuredPaper``."""
    cleaned = _normalize_whitespace(quote)
    if not cleaned:
        return QuoteVerificationResult(
            quote=quote,
            verified=False,
            reason="quote is empty after whitespace normalization",
        )

    for element in paper.elements:
        if cleaned in _normalize_whitespace(element.text):
            return QuoteVerificationResult(
                quote=quote,
                verified=True,
                matched_page=element.page_number,
                matched_locator=element.locator,
                matched_bbox=element.bbox,
                matched_element_id=element.element_id,
                reason=f"exact normalized match in {element.element_type} on page "
                f"{element.page_number}",
            )

    for table in paper.tables:
        flat_table = _normalize_whitespace(" ".join(" ".join(row) for row in table.rows))
        if cleaned in flat_table:
            return QuoteVerificationResult(
                quote=quote,
                verified=True,
                matched_page=table.page_number,
                matched_locator=table.locator,
                matched_bbox=table.bbox,
                matched_element_id=table.table_id,
                reason=f"exact normalized match inside table on page {table.page_number}",
            )

    if cleaned in _normalize_whitespace(paper.full_text):
        return QuoteVerificationResult(
            quote=quote,
            verified=True,
            matched_page=None,
            matched_locator="full_text",
            matched_bbox=None,
            matched_element_id=None,
            reason="quote spans multiple elements; matched in combined full_text",
        )

    return QuoteVerificationResult(
        quote=quote,
        verified=False,
        reason="quote was not found in any extracted element, table, or full_text",
    )


class OpenDataLoaderPaperParser:
    """Offline local PDF parser backed by ``opendataloader-pdf`` (Apache-2.0, Java 11+).

    Guaranteed zero-cost & offline: never invokes ``hybrid`` mode, external APIs, or
    cloud services. Preserves page numbers, bounding boxes, tables, and figure metadata.
    """

    name = "opendataloader_pdf"

    def __init__(self, *, timeout_seconds: float = 120.0, min_chars_per_page: int = 20) -> None:
        self.timeout_seconds = timeout_seconds
        self.min_chars_per_page = min_chars_per_page

    def check_runtime(self) -> tuple[Any, str, str]:
        """Verify optional Python package and Java 11+ runtime are installed."""
        try:
            import opendataloader_pdf  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeDependencyError(
                "Optional dependency 'opendataloader-pdf' is not installed. "
                "Install it with: python -m pip install -e '.[pdf-opendataloader]'"
            ) from exc

        java_bin = _find_java_binary()
        if java_bin is None:
            raise RuntimeDependencyError(
                "Java 11+ runtime ('java') was not found on PATH or in JAVA_HOME. "
                "OpenDataLoader PDF requires a free local JDK (e.g., OpenJDK 17 or 21)."
            )

        java_version = _detect_java_version(java_bin)
        if not java_version:
            raise RuntimeDependencyError(
                f"Could not determine Java version from '{java_bin} -version'. "
                f"OpenDataLoader PDF requires Java {_MIN_JAVA_MAJOR_VERSION}+."
            )

        major_version = parse_java_major_version(java_version)
        if major_version is None:
            raise RuntimeDependencyError(
                f"Unrecognized Java version output: {java_version!r}. "
                f"OpenDataLoader PDF requires Java {_MIN_JAVA_MAJOR_VERSION}+."
            )
        if major_version < _MIN_JAVA_MAJOR_VERSION:
            raise RuntimeDependencyError(
                f"Unsupported Java version {major_version} ({java_version}). "
                f"OpenDataLoader PDF requires Java {_MIN_JAVA_MAJOR_VERSION}+."
            )

        return opendataloader_pdf, java_bin, java_version

    def parse_structured(self, path: Path) -> StructuredPaper:
        """Parse a local PDF into a fully traceable ``StructuredPaper`` contract."""
        pdf_path = path.expanduser().resolve()
        if not pdf_path.is_file():
            raise FileNotFoundError(f"PDF file does not exist: {path}")
        if pdf_path.suffix.lower() != ".pdf":
            raise ValueError(
                f"OpenDataLoaderPaperParser accepts only .pdf files, got {pdf_path.suffix!r}"
            )
        if pdf_path.stat().st_size == 0:
            raise PaperParsingError(f"PDF file is empty (0 bytes): {pdf_path.name}")

        odl, _java_bin, java_version = self.check_runtime()
        source_sha256 = sha256_file(pdf_path)

        try:
            parser_version = importlib.metadata.version("opendataloader-pdf")
        except importlib.metadata.PackageNotFoundError:
            parser_version = None

        warnings: list[str] = []
        errors: list[str] = []

        with tempfile.TemporaryDirectory(prefix="scientist-bot-odl-") as out_dir:
            try:
                odl.convert(
                    input_path=str(pdf_path),
                    output_dir=out_dir,
                    format=["json", "markdown"],
                    quiet=True,
                    hybrid=None,  # Strictly local & offline; never call external hybrid servers.
                    timeout=self.timeout_seconds,
                )
            except Exception as exc:
                raise PaperParsingError(
                    f"OpenDataLoader PDF failed to parse {pdf_path.name}: {exc}"
                ) from exc

            out_path = Path(out_dir)
            json_files = sorted(out_path.glob("*.json"))
            if not json_files:
                raise PaperParsingError(
                    f"OpenDataLoader PDF produced no JSON output for {pdf_path.name}"
                )

            try:
                raw_data = json.loads(json_files[0].read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                raise PaperParsingError(
                    f"OpenDataLoader PDF emitted invalid JSON for {pdf_path.name}: {exc}"
                ) from exc

            md_files = sorted(out_path.glob("*.md"))
            markdown_text = md_files[0].read_text(encoding="utf-8") if md_files else ""

        elements: list[PaperElement] = []
        tables: list[PaperTable] = []
        figures: list[PaperFigure] = []
        last_table_caption: str | None = None
        last_table_page: int | None = None

        def _append_element(node: dict[str, Any], text_override: str | None = None) -> None:
            nonlocal last_table_caption, last_table_page
            node_type = str(node.get("type", "unknown"))
            page_num = max(1, int(node.get("page number") or 1))
            el_id = str(node.get("id", f"el_{len(elements) + 1}"))
            bbox_raw = node.get("bounding box")
            bbox = (
                [float(v) for v in bbox_raw]
                if isinstance(bbox_raw, list) and len(bbox_raw) == 4
                else None
            )
            text = _normalize_whitespace(
                text_override if text_override is not None else str(node.get("content") or "")
            )
            heading_level_raw = node.get("heading level")
            heading_level = int(heading_level_raw) if isinstance(heading_level_raw, int) else None
            locator = _format_locator(page_num, el_id, bbox)

            if text:
                elements.append(
                    PaperElement(
                        element_id=el_id,
                        element_type=node_type,
                        page_number=page_num,
                        bbox=bbox,
                        text=text,
                        locator=locator,
                        heading_level=heading_level,
                    )
                )
                if _TABLE_CAPTION_RE.match(text):
                    last_table_caption = text
                    last_table_page = page_num
                if _FIGURE_CAPTION_RE.match(text):
                    figures.append(
                        PaperFigure(
                            figure_id=f"fig_cap_{el_id}",
                            page_number=page_num,
                            bbox=bbox,
                            caption=text,
                            extraction_mode="caption_only",
                            locator=locator,
                        )
                    )

        def _walk(node: dict[str, Any]) -> None:
            nonlocal last_table_caption, last_table_page
            node_type = str(node.get("type", "unknown"))
            page_num = max(1, int(node.get("page number") or 1))
            el_id = str(node.get("id", f"node_{len(elements) + 1}"))
            bbox_raw = node.get("bounding box")
            bbox = (
                [float(v) for v in bbox_raw]
                if isinstance(bbox_raw, list) and len(bbox_raw) == 4
                else None
            )
            locator = _format_locator(page_num, el_id, bbox)

            if node_type == "table":
                parsed_rows: list[list[str]] = []
                for row in node.get("rows", []) or []:
                    if not isinstance(row, dict):
                        continue
                    cells = [
                        _extract_cell_text(cell)
                        for cell in (row.get("cells", []) or [])
                        if isinstance(cell, dict)
                    ]
                    if cells:
                        parsed_rows.append(cells)
                caption = last_table_caption if last_table_page == page_num else None
                last_table_caption = None
                last_table_page = None
                tables.append(
                    PaperTable(
                        table_id=el_id,
                        page_number=page_num,
                        bbox=bbox,
                        num_rows=int(node.get("number of rows") or len(parsed_rows)),
                        num_columns=int(
                            node.get("number of columns")
                            or (max(len(r) for r in parsed_rows) if parsed_rows else 0)
                        ),
                        rows=parsed_rows,
                        locator=locator,
                        caption=caption,
                    )
                )
                return

            if node_type == "image":
                img_path = node.get("source") or node.get("image path")
                figures.append(
                    PaperFigure(
                        figure_id=el_id,
                        page_number=page_num,
                        bbox=bbox,
                        caption=node.get("alt text") or node.get("caption"),
                        image_path=str(img_path) if img_path else None,
                        extraction_mode="embedded_image",
                        locator=locator,
                    )
                )
                return

            if node_type == "list":
                for item in node.get("list items", []) or []:
                    if isinstance(item, dict):
                        _append_element(item, text_override=_collect_node_text(item))
                return

            if isinstance(node.get("content"), str) and node["content"].strip():
                _append_element(node)
            for kid in node.get("kids", []) or []:
                if isinstance(kid, dict):
                    _walk(kid)

        for top_node in raw_data.get("kids", []) or []:
            if isinstance(top_node, dict):
                _walk(top_node)

        text_chunks = [el.text for el in elements]
        for table in tables:
            text_chunks.extend(" | ".join(row) for row in table.rows)
        full_text = "\n".join(text_chunks)
        page_count = int(raw_data.get("number of pages") or 0)
        char_count = len(full_text.strip())

        is_complete = True
        if page_count == 0:
            is_complete = False
            warnings.append("PDF reported 0 pages.")
        elif char_count == 0:
            is_complete = False
            warnings.append(
                "No text was extracted (PDF may be scanned/image-only; local non-OCR mode "
                "cannot read rasterized text)."
            )
        elif char_count < self.min_chars_per_page * page_count:
            is_complete = False
            warnings.append(
                f"Low extracted text volume ({char_count} chars across {page_count} page(s)); "
                "extraction may be incomplete."
            )

        if any(fig.extraction_mode == "caption_only" for fig in figures):
            warnings.append(
                "One or more figures were detected as captions only; vector drawings or "
                "unembedded visuals are not converted to images in local non-hybrid mode."
            )

        title = raw_data.get("title") or None
        if not title:
            headings = [el.text for el in elements if el.element_type == "heading"]
            if headings:
                title = headings[0]
        author = raw_data.get("author") or None

        metadata = PaperParseMetadata(
            parser_name=self.name,
            parser_version=parser_version,
            runtime_info=java_version,
            page_count=page_count,
            element_count=len(elements),
            table_count=len(tables),
            figure_count=len(figures),
            character_count=char_count,
            extracted_at_utc=datetime.now(timezone.utc).isoformat(),
            is_complete=is_complete,
            warnings=warnings,
            errors=errors,
        )

        return StructuredPaper(
            source_path=pdf_path.name,
            source_sha256=source_sha256,
            title=str(title) if title else None,
            author=str(author) if author else None,
            metadata=metadata,
            markdown=markdown_text,
            full_text=full_text,
            elements=elements,
            tables=tables,
            figures=figures,
        )

    def parse(self, path: Path) -> ParsedDocument:
        """Implement the ``PaperParser`` protocol using ``parse_structured``."""
        structured = self.parse_structured(path)
        sections: dict[str, str] = {}
        for el in structured.elements:
            key = f"page_{el.page_number}"
            sections[key] = (sections[key] + "\n" + el.text) if key in sections else el.text
        return ParsedDocument(
            source_path=structured.source_path,
            source_sha256=structured.source_sha256,
            parser_name=structured.metadata.parser_name,
            text=structured.full_text,
            sections=sections,
            metadata={
                "parser_version": structured.metadata.parser_version or "unknown",
                "page_count": str(structured.metadata.page_count),
                "table_count": str(structured.metadata.table_count),
                "figure_count": str(structured.metadata.figure_count),
                "is_complete": str(structured.metadata.is_complete),
            },
        )
