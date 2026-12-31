"""Deterministic tool capability evaluation and registry.

Scientist Bot never trusts or activates a scientific tool merely because an LLM
recommends it. Every candidate must pass licence, zero-cost, KYC, security, and
compatibility checks before integration.
"""

from __future__ import annotations

from scientist_bot.schemas.tools import ToolCapabilityManifest, ToolEvaluationResult

_DISALLOWED_LICENSES = {"PROPRIETARY", "UNKNOWN", "NONE", ""}
_CORE_ALLOWED_LICENSES = {
    "Apache-2.0",
    "MIT",
    "BSD-2-Clause",
    "BSD-3-Clause",
    "ISC",
    "CC0-1.0",
    "MPL-2.0",
    "LGPL-3.0-or-later",
}


def evaluate_tool_manifest(manifest: ToolCapabilityManifest) -> ToolEvaluationResult:
    """Evaluate a tool capability manifest against zero-cost and governance gates."""
    passed: list[str] = []
    blocking: list[str] = []
    warnings: list[str] = []

    if manifest.requires_paid_api:
        blocking.append("requires paid API (violates zero-cost policy)")
    if manifest.requires_payment_card:
        blocking.append("requires payment card (violates zero-cost policy)")
    if manifest.requires_kyc:
        blocking.append("requires KYC or identity verification (violates access policy)")
    if not manifest.zero_cost_compliant:
        blocking.append("manifest is not marked zero_cost_compliant")
    if not blocking:
        passed.append("zero_cost_and_no_kyc")

    if manifest.license_spdx.strip().upper() in _DISALLOWED_LICENSES:
        blocking.append(f"missing or disallowed license: {manifest.license_spdx!r}")
    else:
        passed.append("license_identified")

    if not manifest.validation_tests:
        warnings.append("no validation_tests declared yet")
    else:
        passed.append("validation_tests_declared")

    if manifest.requires_free_registration:
        warnings.append("requires free registration (optional connector only; never core)")
    if manifest.telemetry_default:
        warnings.append("tool enables telemetry by default; disable in adapter")
    if manifest.security_risks:
        warnings.append("declared security risks require review before execution")

    eligible_optional = not blocking
    eligible_core = (
        eligible_optional
        and not manifest.requires_free_registration
        and not manifest.gpu_required
        and manifest.license_spdx in _CORE_ALLOWED_LICENSES
    )
    return ToolEvaluationResult(
        tool_id=manifest.tool_id,
        eligible_for_core=eligible_core,
        eligible_as_optional=eligible_optional,
        checks_passed=passed,
        blocking_reasons=blocking,
        warnings=warnings,
    )


class ToolRegistry:
    """In-memory registry for evaluated scientific tool capability manifests."""

    def __init__(self) -> None:
        self._manifests: dict[str, ToolCapabilityManifest] = {}

    def register(self, manifest: ToolCapabilityManifest) -> ToolEvaluationResult:
        """Register a manifest if it does not duplicate an existing ID."""
        if manifest.tool_id in self._manifests:
            raise ValueError(f"tool already registered: {manifest.tool_id}")
        evaluation = evaluate_tool_manifest(manifest)
        self._manifests[manifest.tool_id] = manifest
        return evaluation

    def get(self, tool_id: str) -> ToolCapabilityManifest:
        if tool_id not in self._manifests:
            raise KeyError(f"unknown tool: {tool_id}")
        return self._manifests[tool_id]

    def list_tools(
        self,
        *,
        domain: str | None = None,
        status: str | None = None,
    ) -> list[ToolCapabilityManifest]:
        items = [self._manifests[key] for key in sorted(self._manifests)]
        if domain is not None:
            items = [m for m in items if m.domain == domain]
        if status is not None:
            items = [m for m in items if m.status == status]
        return items


def build_default_tool_registry() -> ToolRegistry:
    """Return the initial registry of audited core and optional Scientist Bot tools."""
    registry = ToolRegistry()
    builtins = [
        ToolCapabilityManifest(
            tool_id="opendataloader-pdf",
            name="OpenDataLoader PDF",
            domain="document_intelligence",
            purpose="Deterministic local PDF-to-JSON/Markdown extraction with bounding boxes.",
            supported_tasks=["pdf_text_extraction", "table_extraction", "locator_grounding"],
            upstream_repository="https://github.com/opendataloader-project/opendataloader-pdf",
            license_spdx="Apache-2.0",
            version="2.7.0",
            installation_requirements=[
                "Python >=3.11 (optional extra: pdf-opendataloader)",
                "Java 11+ (OpenJDK)",
            ],
            os_compatibility=["linux", "macos", "windows"],
            cpu_required=True,
            gpu_required=False,
            cuda_compatible=None,
            input_formats=["pdf"],
            output_formats=["json", "markdown", "html", "text"],
            interfaces=["python", "cli"],
            required_permissions=["read_local_pdf", "write_temp_output_dir"],
            resource_requirements="CPU only; local JVM subprocess; ~250-512 MB RAM",
            security_risks=["Parses untrusted third-party PDF files in JVM subprocess."],
            validation_tests=["tests/test_paper_parser.py"],
            citation_requirement="Preserve OpenDataLoader PDF Apache-2.0 NOTICE attribution.",
            provenance_notes="Zero Python deps in local mode; hybrid mode NOT enabled.",
            zero_cost_compliant=True,
            offline_capable=True,
            telemetry_default=False,
            status="optional_adapter",
        ),
        ToolCapabilityManifest(
            tool_id="docling",
            name="Docling",
            domain="document_intelligence",
            purpose="Multi-format document parsing (PDF, DOCX, HTML, layout/tables).",
            supported_tasks=["pdf_parsing", "layout_analysis", "table_extraction"],
            upstream_repository="https://github.com/docling-project/docling",
            license_spdx="MIT",
            version="2.159.2",
            installation_requirements=["Python >=3.10", "Optional ML weights for OCR/layout"],
            os_compatibility=["linux", "macos", "windows"],
            cpu_required=True,
            gpu_required=False,
            cuda_compatible=True,
            input_formats=["pdf", "docx", "html", "pptx", "xlsx"],
            output_formats=["json", "markdown"],
            interfaces=["python", "cli"],
            required_permissions=["read_local_document"],
            resource_requirements="Light in slim mode; heavy with layout/OCR ML extras",
            security_risks=["Optional model downloads; untrusted document input."],
            validation_tests=[],
            citation_requirement="Cite Docling MIT license and IBM Research attribution.",
            provenance_notes="Deferred secondary parser behind PaperParser interface.",
            zero_cost_compliant=True,
            offline_capable=True,
            telemetry_default=False,
            status="evaluated_deferred",
        ),
        ToolCapabilityManifest(
            tool_id="openalex",
            name="OpenAlex",
            domain="literature_discovery",
            purpose="Open scholarly catalog of papers, authors, venues, DOIs, and citations.",
            supported_tasks=["metadata_lookup", "literature_search", "citation_graph"],
            upstream_repository="https://github.com/ourresearch/openalex-api-tutorials",
            license_spdx="CC0-1.0",
            version="public-api",
            installation_requirements=["HTTP client; optional polite email parameter"],
            os_compatibility=["linux", "macos", "windows"],
            cpu_required=True,
            gpu_required=False,
            input_formats=["http_query", "doi"],
            output_formats=["json"],
            interfaces=["http_api"],
            required_permissions=["outbound_https_openalex"],
            resource_requirements="Minimal CPU/network; respect API rate limits",
            security_risks=["External network dependency; untrusted bibliographic text."],
            validation_tests=[],
            citation_requirement="Attribute OpenAlex CC0 catalog and original work DOIs.",
            provenance_notes="Anonymous public access permitted within rate limits.",
            zero_cost_compliant=True,
            offline_capable=False,
            telemetry_default=False,
            status="planned",
        ),
        ToolCapabilityManifest(
            tool_id="crossref",
            name="Crossref REST API",
            domain="literature_discovery",
            purpose="DOI resolution and bibliographic metadata verification.",
            supported_tasks=["doi_resolution", "citation_verification"],
            upstream_repository="https://github.com/CrossRef/rest-api-doc",
            license_spdx="MIT",
            version="public-api",
            installation_requirements=["HTTP client"],
            os_compatibility=["linux", "macos", "windows"],
            cpu_required=True,
            gpu_required=False,
            input_formats=["doi", "http_query"],
            output_formats=["json"],
            interfaces=["http_api"],
            required_permissions=["outbound_https_crossref"],
            resource_requirements="Minimal CPU/network; respect polite pool rate limits",
            security_risks=["External network dependency."],
            validation_tests=[],
            citation_requirement="Preserve publisher metadata terms and work DOI.",
            provenance_notes="Public pool requires no payment or KYC.",
            zero_cost_compliant=True,
            offline_capable=False,
            telemetry_default=False,
            status="planned",
        ),
        ToolCapabilityManifest(
            tool_id="europe-pmc",
            name="Europe PMC",
            domain="literature_discovery",
            purpose="Open-access biomedical literature search and full-text XML access.",
            supported_tasks=["literature_search", "fulltext_xml_retrieval", "license_check"],
            upstream_repository="https://github.com/EuropePMC",
            license_spdx="CC0-1.0",
            version="public-api",
            installation_requirements=["HTTP client"],
            os_compatibility=["linux", "macos", "windows"],
            cpu_required=True,
            gpu_required=False,
            input_formats=["http_query", "pmcid", "doi"],
            output_formats=["json", "xml"],
            interfaces=["http_api"],
            required_permissions=["outbound_https_europepmc"],
            resource_requirements="Minimal CPU/network; respect API rate limits",
            security_risks=["Check individual article licence before redistributing text."],
            validation_tests=[],
            citation_requirement="Retain article PMCID, DOI, and individual OA license.",
            provenance_notes="Anonymous public access permitted; no KYC required.",
            zero_cost_compliant=True,
            offline_capable=False,
            telemetry_default=False,
            status="planned",
        ),
        ToolCapabilityManifest(
            tool_id="arxiv",
            name="arXiv API",
            domain="literature_discovery",
            purpose="Preprint search and metadata across physics, math, CS, and biology.",
            supported_tasks=["preprint_search", "metadata_lookup"],
            upstream_repository="https://info.arxiv.org/help/api/index.html",
            license_spdx="CC0-1.0",
            version="public-api",
            installation_requirements=["HTTP client; obey >=3s spacing between requests"],
            os_compatibility=["linux", "macos", "windows"],
            cpu_required=True,
            gpu_required=False,
            input_formats=["http_query", "arxiv_id"],
            output_formats=["xml"],
            interfaces=["http_api"],
            required_permissions=["outbound_https_arxiv"],
            resource_requirements="Minimal CPU/network; strict rate limiting",
            security_risks=["Individual preprint licenses vary; check before redistribution."],
            validation_tests=[],
            citation_requirement="Cite arXiv identifier, version, and author license.",
            provenance_notes="Public API; no payment or KYC required.",
            zero_cost_compliant=True,
            offline_capable=False,
            telemetry_default=False,
            status="planned",
        ),
        ToolCapabilityManifest(
            tool_id="ro-crate",
            name="RO-Crate",
            domain="reproducibility",
            purpose="Standard JSON-LD packaging format for research objects and provenance.",
            supported_tasks=["artifact_packaging", "provenance_export"],
            upstream_repository="https://github.com/ResearchObject/ro-crate",
            license_spdx="Apache-2.0",
            version="1.1",
            installation_requirements=["Pure JSON-LD export or optional ro-crate-py"],
            os_compatibility=["linux", "macos", "windows"],
            cpu_required=True,
            gpu_required=False,
            input_formats=["json"],
            output_formats=["json-ld", "zip"],
            interfaces=["library", "python"],
            required_permissions=["read_run_dir", "write_export_bundle"],
            resource_requirements="Minimal CPU/RAM",
            security_risks=["Do not package restricted datasets or secrets."],
            validation_tests=[],
            citation_requirement="Cite RO-Crate specification version.",
            provenance_notes="Natural export format for Scientist Bot provenance.json.",
            zero_cost_compliant=True,
            offline_capable=True,
            telemetry_default=False,
            status="planned",
        ),
    ]
    for item in builtins:
        registry.register(item)
    return registry
