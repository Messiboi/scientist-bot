"""Deterministic tool audit evaluation and registry.

Scientist Bot never trusts or activates a scientific tool merely because an LLM
or a self-declared manifest claims it is free. Every candidate must pass explicit,
evidence-backed licence, zero-cost, KYC, security, compatibility, and integration
test checks before it can be approved for activation.
"""

from __future__ import annotations

from scientist_bot.schemas.tools import (
    ToolAuditEvidence,
    ToolCapabilityManifest,
    ToolEvaluationResult,
    ToolLifecycleState,
)

_DISALLOWED_LICENSES = {"PROPRIETARY", "UNKNOWN", "NONE", "NOASSERTION", ""}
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


def _compute_recommended_state(
    manifest: ToolCapabilityManifest, *, hard_rejected: bool
) -> ToolLifecycleState:
    if hard_rejected:
        return "rejected"
    if manifest.license_spdx.strip().upper() in _DISALLOWED_LICENSES:
        return "discovered"
    if not manifest.licence_verified:
        return "licence_identified"
    if not manifest.pricing_access_checked or manifest.zero_cost_compliant is not True:
        return "licence_verified"
    if not manifest.security_reviewed:
        return "pricing_access_checked"
    if not manifest.compatibility_checked:
        return "security_reviewed"
    if not manifest.installed:
        return "compatibility_checked"
    if not manifest.integration_tested:
        return "installed"
    if not manifest.audit_evidence:
        return "integration_tested"
    return "approved_for_use"


def evaluate_tool_manifest(manifest: ToolCapabilityManifest) -> ToolEvaluationResult:
    """Evaluate a tool capability manifest against explicit audit and zero-cost gates."""
    passed: list[str] = []
    blocking: list[str] = []
    warnings: list[str] = []
    hard_rejected = False

    # 1. Zero-cost, payment, and KYC checks (unknowns NEVER pass silently).
    if manifest.requires_paid_api is True:
        blocking.append("requires paid API (violates zero-cost policy)")
        hard_rejected = True
    elif manifest.requires_paid_api is None:
        blocking.append("requires_paid_api is unknown/unverified")

    if manifest.requires_payment_card is True:
        blocking.append("requires payment card (violates zero-cost policy)")
        hard_rejected = True
    elif manifest.requires_payment_card is None:
        blocking.append("requires_payment_card is unknown/unverified")

    if manifest.requires_kyc is True:
        blocking.append("requires KYC or identity verification (violates access policy)")
        hard_rejected = True
    elif manifest.requires_kyc is None:
        blocking.append("requires_kyc is unknown/unverified")

    if manifest.zero_cost_compliant is not True:
        blocking.append("zero_cost_compliant is not verified as True")

    if not manifest.pricing_access_checked:
        blocking.append("pricing and access conditions have not been checked")

    if manifest.requires_free_registration is None:
        warnings.append("free registration requirement is unknown")
    elif manifest.requires_free_registration is True:
        warnings.append("requires free registration (optional connector only; never core)")

    cost_ok = not blocking
    if cost_ok:
        passed.append("zero_cost_and_no_kyc_verified")

    # 2. Code licence & separate terms verification.
    if manifest.license_spdx.strip().upper() in _DISALLOWED_LICENSES:
        blocking.append(f"missing or disallowed code license: {manifest.license_spdx!r}")
    else:
        passed.append("code_license_identified")
        if not manifest.licence_verified:
            blocking.append("code license has not been verified from upstream source")
        else:
            passed.append("code_license_verified")

    if "http_api" in manifest.interfaces and not manifest.api_service_terms:
        warnings.append("http_api tool is missing documented api_service_terms")

    # 3. Security review (mandatory when risks are declared, and required for approval).
    if manifest.security_risks and not manifest.security_reviewed:
        blocking.append(
            "declared security risks require explicit security review before activation"
        )
    elif not manifest.security_reviewed:
        blocking.append("security review has not been completed")
    else:
        passed.append("security_reviewed")

    if manifest.telemetry_default is True:
        warnings.append("tool enables telemetry by default; disable in adapter")
    elif manifest.telemetry_default is None:
        warnings.append("telemetry default behavior is unverified")

    # 4. Compatibility, installation, tests, and audit evidence.
    if not manifest.compatibility_checked:
        blocking.append("platform/dependency compatibility has not been checked")
    else:
        passed.append("compatibility_checked")

    if not manifest.validation_tests:
        warnings.append("no validation_tests declared yet")
    else:
        passed.append("validation_tests_declared")

    if not manifest.integration_tested:
        blocking.append("tool has not passed an integration test")
    else:
        passed.append("integration_tested")

    if not manifest.audit_evidence:
        blocking.append("no dated ToolAuditEvidence records attached")
    else:
        passed.append("audit_evidence_present")

    recommended = _compute_recommended_state(manifest, hard_rejected=hard_rejected)

    policy_blocks = [
        b
        for b in blocking
        if any(
            token in b
            for token in (
                "paid API",
                "payment card",
                "KYC",
                "unknown/unverified",
                "zero_cost_compliant",
                "pricing and access",
                "code license",
                "security",
            )
        )
    ]
    eligible_optional = not hard_rejected and not policy_blocks
    eligible_core = (
        eligible_optional
        and manifest.requires_free_registration is False
        and not manifest.gpu_required
        and manifest.license_spdx in _CORE_ALLOWED_LICENSES
    )
    approved_for_activation = not blocking and manifest.installed and not hard_rejected

    return ToolEvaluationResult(
        tool_id=manifest.tool_id,
        listed_in_registry=True,
        lifecycle_state=manifest.lifecycle_state,
        recommended_lifecycle_state=recommended,
        eligible_for_core=eligible_core,
        eligible_as_optional=eligible_optional,
        approved_for_activation=approved_for_activation,
        checks_passed=passed,
        blocking_reasons=blocking,
        warnings=warnings,
    )


class ToolRegistry:
    """In-memory registry for audited scientific tool capability manifests."""

    def __init__(self) -> None:
        self._manifests: dict[str, ToolCapabilityManifest] = {}

    def register(self, manifest: ToolCapabilityManifest) -> ToolEvaluationResult:
        """Register a manifest if its ID is unique and return its audit verdict."""
        if manifest.tool_id in self._manifests:
            raise ValueError(f"tool already registered: {manifest.tool_id}")
        evaluation = evaluate_tool_manifest(manifest)
        self._manifests[manifest.tool_id] = manifest
        return evaluation

    def evaluate(self, tool_id: str) -> ToolEvaluationResult:
        return evaluate_tool_manifest(self.get(tool_id))

    def get(self, tool_id: str) -> ToolCapabilityManifest:
        if tool_id not in self._manifests:
            raise KeyError(f"unknown tool: {tool_id}")
        return self._manifests[tool_id]

    def list_tools(
        self,
        *,
        domain: str | None = None,
        status: str | None = None,
        lifecycle_state: ToolLifecycleState | None = None,
    ) -> list[ToolCapabilityManifest]:
        items = [self._manifests[key] for key in sorted(self._manifests)]
        if domain is not None:
            items = [m for m in items if m.domain == domain]
        if status is not None:
            items = [m for m in items if m.status == status]
        if lifecycle_state is not None:
            items = [m for m in items if m.lifecycle_state == lifecycle_state]
        return items


def build_default_tool_registry() -> ToolRegistry:
    """Return the initial registry with honest lifecycle and audit evidence statuses.

    Only ``opendataloader-pdf`` is verified, installed, and integration-tested as an
    optional adapter. All other entries are honestly recorded as planned/deferred
    candidates awaiting full audit before activation.
    """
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
            data_license_spdx=None,
            api_service_terms="Not applicable (runs strictly offline locally; hybrid=None).",
            access_requirements="Anonymous free local download via PyPI + local OpenJDK 11+.",
            known_limitations=[
                "Vector line art without embedded raster images is extracted as caption only.",
                "Scanned/image-only PDFs yield empty text in local non-OCR mode.",
                "Requires Python >=3.11 and Java 11+ runtime.",
            ],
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
            provenance_notes="Zero Python deps in local mode; hybrid mode disabled (hybrid=None).",
            zero_cost_compliant=True,
            requires_paid_api=False,
            requires_payment_card=False,
            requires_kyc=False,
            requires_free_registration=False,
            offline_capable=True,
            telemetry_default=False,
            lifecycle_state="approved_for_use",
            licence_verified=True,
            pricing_access_checked=True,
            security_reviewed=True,
            compatibility_checked=True,
            installed=True,
            integration_tested=True,
            audit_evidence=[
                ToolAuditEvidence(
                    stage="licence_verified",
                    verified_by="upstream_inspection",
                    audited_at_utc="2026-12-31",
                    evidence_url=(
                        "https://github.com/opendataloader-project/opendataloader-pdf/blob/main/NOTICE"
                    ),
                    notes=(
                        "Verified Apache-2.0 license for v2.0+ (Copyright 2025-2026 Hancom, Inc.)."
                    ),
                ),
                ToolAuditEvidence(
                    stage="security_reviewed",
                    verified_by="source_inspection",
                    audited_at_utc="2026-12-31",
                    evidence_url=(
                        "https://github.com/opendataloader-project/opendataloader-pdf/blob/main/"
                        "python/opendataloader-pdf/src/opendataloader_pdf/runner.py"
                    ),
                    notes=(
                        "Inspected runner.py and convert_generated.py; no telemetry or network "
                        "calls when hybrid=None. Timeout enforced via adapter."
                    ),
                ),
                ToolAuditEvidence(
                    stage="integration_tested",
                    verified_by="automated_pytest",
                    audited_at_utc="2026-12-31",
                    notes=(
                        "Tested locally on OpenJDK 21.0.13.1 with synthetic_paper.pdf "
                        "including table extraction, bbox locators, and quote rejection."
                    ),
                ),
            ],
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
            api_service_terms=(
                "Local library; optional external OCR weights carry separate licenses."
            ),
            access_requirements="Free PyPI install; not installed in Scientist Bot yet.",
            known_limitations=["Full layout/OCR mode requires heavy ML dependencies and weights."],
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
            provenance_notes="Deferred secondary parser; not installed or security-reviewed yet.",
            zero_cost_compliant=None,
            requires_paid_api=False,
            requires_payment_card=False,
            requires_kyc=False,
            requires_free_registration=False,
            offline_capable=True,
            telemetry_default=None,
            lifecycle_state="compatibility_checked",
            licence_verified=True,
            pricing_access_checked=False,
            security_reviewed=False,
            compatibility_checked=True,
            installed=False,
            integration_tested=False,
            audit_evidence=[
                ToolAuditEvidence(
                    stage="licence_verified",
                    verified_by="upstream_inspection",
                    audited_at_utc="2026-12-31",
                    evidence_url="https://github.com/docling-project/docling/blob/main/pyproject.toml",
                    notes="Verified MIT license and docling-slim dependencies via GitHub API.",
                )
            ],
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
            data_license_spdx="CC0-1.0",
            api_service_terms=(
                "Pending formal terms & rate-limit audit before adapter implementation."
            ),
            access_requirements="Anonymous public API (polite pool recommended); not audited yet.",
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
            provenance_notes="Listed for future evaluation; no adapter implemented yet.",
            lifecycle_state="discovered",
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
            data_license_spdx="Publisher-dependent metadata terms",
            api_service_terms=(
                "Pending formal terms & rate-limit audit before adapter implementation."
            ),
            access_requirements="Public pool; not formally audited yet.",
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
            provenance_notes="Listed for future evaluation; no adapter implemented yet.",
            lifecycle_state="discovered",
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
            data_license_spdx="Per-article license (verify CC-BY/CC0 before redistribution)",
            api_service_terms=(
                "Pending formal terms & rate-limit audit before adapter implementation."
            ),
            access_requirements="Anonymous public API; not formally audited yet.",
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
            provenance_notes="Listed for future evaluation; no adapter implemented yet.",
            lifecycle_state="discovered",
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
            data_license_spdx="Per-preprint license (verify before redistribution)",
            api_service_terms=(
                "Pending formal terms & >=3s spacing check before adapter implementation."
            ),
            access_requirements="Anonymous public API; not formally audited yet.",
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
            provenance_notes="Listed for future evaluation; no adapter implemented yet.",
            lifecycle_state="discovered",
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
            api_service_terms="Open specification; offline local packaging.",
            access_requirements="Local library/JSON-LD export; not audited or implemented yet.",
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
            provenance_notes="Listed for future evaluation; natural export for provenance.json.",
            lifecycle_state="discovered",
            status="planned",
        ),
        ToolCapabilityManifest(
            tool_id="r-static-analyzer",
            name="Scientist Bot R Static Analyzer",
            domain="repository_intelligence",
            purpose=(
                "Zero-execution pure-Python lexical/structural static analyzer for R source "
                "files (extracts packages, calls, paths, seeds, findings, and settings)."
            ),
            supported_tasks=["r_static_analysis", "r_dependency_inspection"],
            upstream_repository="https://github.com/Messiboi/scientist-bot",
            license_spdx="Apache-2.0",
            data_license_spdx=None,
            api_service_terms="Not applicable (built-in offline local module).",
            access_requirements="Included in scientist-bot core; zero external dependencies.",
            known_limitations=[
                "Lexical/structural subset (r_lexical_static_v1), not full R grammar equivalence.",
                "Never proves runtime consumption ('confirmed_consumed').",
            ],
            version="0.1.0",
            installation_requirements=["Included with scientist-bot core."],
            os_compatibility=["linux", "macos", "windows"],
            cpu_required=True,
            gpu_required=False,
            cuda_compatible=None,
            input_formats=["r"],
            output_formats=["json"],
            interfaces=["python", "cli"],
            required_permissions=["read_local_source_file"],
            resource_requirements="Minimal CPU/RAM; zero network access",
            security_risks=["Reads untrusted R source text as inert characters only."],
            validation_tests=["tests/test_r_analyzer.py"],
            citation_requirement="Preserve Scientist Bot Apache-2.0 attribution.",
            provenance_notes="Pure stdlib implementation; no Rscript/eval/source executed.",
            zero_cost_compliant=True,
            requires_paid_api=False,
            requires_payment_card=False,
            requires_kyc=False,
            requires_free_registration=False,
            offline_capable=True,
            telemetry_default=False,
            lifecycle_state="approved_for_use",
            licence_verified=True,
            pricing_access_checked=True,
            security_reviewed=True,
            compatibility_checked=True,
            installed=True,
            integration_tested=True,
            audit_evidence=[
                ToolAuditEvidence(
                    stage="licence_verified",
                    verified_by="first_party_source",
                    audited_at_utc="2026-12-31",
                    notes="First-party Apache-2.0 module using Python standard library only.",
                ),
                ToolAuditEvidence(
                    stage="security_reviewed",
                    verified_by="source_inspection",
                    audited_at_utc="2026-12-31",
                    notes=(
                        "Refuses symlinks, enforces max_bytes, never invokes Rscript/eval/source "
                        "or installs packages."
                    ),
                ),
                ToolAuditEvidence(
                    stage="integration_tested",
                    verified_by="automated_pytest",
                    audited_at_utc="2026-12-31",
                    notes="Covered by tests/test_r_analyzer.py and live Case A R Script.R audit.",
                ),
            ],
            status="implemented",
        ),
        ToolCapabilityManifest(
            tool_id="dataset-auditor",
            name="Scientist Bot CSV Dataset Auditor",
            domain="data_quality",
            purpose=(
                "Independent read-only CSV dataset schema, hash, missingness, duplicate, "
                "trailing-column, class-balance, and cell-by-cell comparator."
            ),
            supported_tasks=["dataset_audit", "dataset_comparison"],
            upstream_repository="https://github.com/Messiboi/scientist-bot",
            license_spdx="Apache-2.0",
            data_license_spdx=None,
            api_service_terms="Not applicable (built-in offline local module).",
            access_requirements="Included in scientist-bot core; zero external dependencies.",
            known_limitations=[
                "Supports CSV/delimited tabular files only in v0.1.",
                "Does not fetch remote datasets or infer licensing automatically.",
            ],
            version="0.1.0",
            installation_requirements=["Included with scientist-bot core."],
            os_compatibility=["linux", "macos", "windows"],
            cpu_required=True,
            gpu_required=False,
            cuda_compatible=None,
            input_formats=["csv"],
            output_formats=["json"],
            interfaces=["python", "cli"],
            required_permissions=["read_local_dataset"],
            resource_requirements="Minimal CPU/RAM; zero network access",
            security_risks=["Reads untrusted CSV files; symlinks refused, max_bytes enforced."],
            validation_tests=["tests/test_dataset_audit.py"],
            citation_requirement="Preserve Scientist Bot Apache-2.0 attribution.",
            provenance_notes="Pure stdlib csv/hashlib implementation; preserves separate licenses.",
            zero_cost_compliant=True,
            requires_paid_api=False,
            requires_payment_card=False,
            requires_kyc=False,
            requires_free_registration=False,
            offline_capable=True,
            telemetry_default=False,
            lifecycle_state="approved_for_use",
            licence_verified=True,
            pricing_access_checked=True,
            security_reviewed=True,
            compatibility_checked=True,
            installed=True,
            integration_tested=True,
            audit_evidence=[
                ToolAuditEvidence(
                    stage="licence_verified",
                    verified_by="first_party_source",
                    audited_at_utc="2026-12-31",
                    notes="First-party Apache-2.0 module using Python standard library only.",
                ),
                ToolAuditEvidence(
                    stage="security_reviewed",
                    verified_by="source_inspection",
                    audited_at_utc="2026-12-31",
                    notes="Refuses symlinks, enforces max_bytes, strictly read-only.",
                ),
                ToolAuditEvidence(
                    stage="integration_tested",
                    verified_by="automated_pytest",
                    audited_at_utc="2026-12-31",
                    notes="Covered by tests/test_dataset_audit.py and live UCI vs GitHub check.",
                ),
            ],
            status="implemented",
        ),
    ]
    for item in builtins:
        registry.register(item)
    return registry
