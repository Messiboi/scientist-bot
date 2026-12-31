"""Paper ingestion and parsing interfaces.

Future optional adapters (not installed in v0.1 core):
- OpenDataLoader PDF (Apache-2.0, primary local parser candidate)
- Docling (MIT, secondary/hybrid parser candidate)
- GROBID (Apache-2.0, optional external metadata/bibliography service)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable

from scientist_bot.core.hashing import sha256_file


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
                "PDF parsing adapters (OpenDataLoader PDF, Docling, GROBID) are planned."
            )
        content = path.read_text(encoding="utf-8")
        return ParsedDocument(
            source_path=path.name,
            source_sha256=sha256_file(path),
            parser_name=self.name,
            text=content,
            sections={"full_text": content},
        )
