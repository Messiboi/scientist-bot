"""Structured, evidence-traceable paper representation and quote verification contracts."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .common import SHA256Str


class PaperElement(BaseModel):
    """One extracted document element with page and bounding-box provenance."""

    model_config = ConfigDict(extra="forbid")

    element_id: str = Field(..., min_length=1)
    element_type: str = Field(..., min_length=1)
    page_number: int = Field(..., ge=1)
    bbox: list[float] | None = None
    text: str
    locator: str = Field(..., min_length=1)
    heading_level: int | None = None


class PaperTable(BaseModel):
    """Structured table extracted from a scientific document."""

    model_config = ConfigDict(extra="forbid")

    table_id: str = Field(..., min_length=1)
    page_number: int = Field(..., ge=1)
    bbox: list[float] | None = None
    num_rows: int = Field(..., ge=0)
    num_columns: int = Field(..., ge=0)
    rows: list[list[str]] = Field(default_factory=list)
    locator: str = Field(..., min_length=1)
    caption: str | None = None


class PaperFigure(BaseModel):
    """Figure entry extracted from a scientific document (image or caption-only)."""

    model_config = ConfigDict(extra="forbid")

    figure_id: str = Field(..., min_length=1)
    page_number: int = Field(..., ge=1)
    bbox: list[float] | None = None
    caption: str | None = None
    image_path: str | None = None
    extraction_mode: Literal["embedded_image", "caption_only"]
    locator: str = Field(..., min_length=1)


class PaperParseMetadata(BaseModel):
    """Provenance and completeness diagnostics for a document parse."""

    model_config = ConfigDict(extra="forbid")

    parser_name: str = Field(..., min_length=1)
    parser_version: str | None = None
    runtime_info: str | None = None
    page_count: int = Field(..., ge=0)
    element_count: int = Field(..., ge=0)
    table_count: int = Field(..., ge=0)
    figure_count: int = Field(..., ge=0)
    character_count: int = Field(..., ge=0)
    extracted_at_utc: str = Field(..., min_length=1)
    is_complete: bool
    is_synthetic: bool = False
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class StructuredPaper(BaseModel):
    """Machine-readable representation of a locally parsed scientific paper."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1] = 1
    source_path: str = Field(..., min_length=1)
    source_sha256: SHA256Str
    title: str | None = None
    author: str | None = None
    metadata: PaperParseMetadata
    markdown: str = ""
    full_text: str = ""
    elements: list[PaperElement] = Field(default_factory=list)
    tables: list[PaperTable] = Field(default_factory=list)
    figures: list[PaperFigure] = Field(default_factory=list)


class QuoteVerificationResult(BaseModel):
    """Outcome of deterministically checking a quote against a parsed paper."""

    model_config = ConfigDict(extra="forbid")

    quote: str = Field(..., min_length=1)
    verified: bool
    matched_page: int | None = None
    matched_locator: str | None = None
    matched_bbox: list[float] | None = None
    matched_element_id: str | None = None
    reason: str = Field(..., min_length=1)
