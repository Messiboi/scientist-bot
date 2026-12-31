"""Bidirectional paper-versus-repository configuration reconciliation and KG builder.

Trust-boundary rules (Milestone 3.1):
1. Paper evidence is NEVER trusted because a caller supplied ``verified: true``.
   Every requirement must be checked against a parsed ``StructuredPaper`` artifact:
   - ``source_sha256`` must be present and match ``paper.source_sha256``.
   - The verbatim quote must match inside the parsed paper via
     ``verify_quote_in_structured_paper``.
   - The supplied locator must match the verified quote's page/element/bbox location.
   - Synthetic paper artifacts cannot be accepted as evidence for real reproductions.
2. Code evidence states are enforced strictly:
   - ``declared``: value exists only in a declaration; NOT resolved.
   - ``referenced``: static reference found; consumption NOT proven; NOT resolved.
   - ``confirmed_consumed``: explicit evidence that the setting reaches the experiment
     execution path; only this state may qualify as ``resolved``.
3. Absence of static evidence is reported honestly as "no static evidence found",
   never claimed as proof that runtime code does not exist.
"""

from __future__ import annotations

import math
import re
from datetime import datetime, timezone
from pathlib import Path

from scientist_bot.adapters.paper_parser import verify_quote_in_structured_paper
from scientist_bot.core.hashing import sha256_file
from scientist_bot.schemas.audit import (
    ConfigurationAudit,
    ExecutionPathStep,
    ScientificConfigurationItem,
    ScientificFinding,
)
from scientist_bot.schemas.evidence import CodeEvidence, ScientificRequirement, TargetContract
from scientist_bot.schemas.knowledge_graph import (
    KGEdge,
    KGNode,
    KnowledgeGraph,
    ProvenanceMetadata,
)
from scientist_bot.schemas.paper import QuoteVerificationResult, StructuredPaper
from scientist_bot.schemas.repository import (
    ExtractedSetting,
    ReconciliationItem,
    ReconciliationReport,
    RepositoryIntelligenceReport,
)

_LOCATOR_PAGE_RE = re.compile(r"\bpage:(\d+)\b")
_LOCATOR_EL_RE = re.compile(r"\bel:([^:\s]+)\b")
_LOCATOR_BBOX_RE = re.compile(r"\bbbox:([0-9.,-]+)\b")

_KEY_ALIASES: dict[str, tuple[str, ...]] = {
    "learning_rate": ("lr", "learning_rate", "init_lr", "base_lr"),
    "batch_size": ("batch_size", "batch", "per_device_train_batch_size"),
    "epochs": ("epochs", "num_epochs", "max_epochs"),
    "seed": ("seed", "random_seed", "random_state", "rng_seed"),
    "optimizer": ("optimizer", "optim"),
    "weight_decay": ("weight_decay", "wd", "l2_reg"),
    "dropout": ("dropout", "dropout_rate"),
    "dataset": ("dataset", "dataset_name", "data_path", "data_dir"),
    "sample_count": ("n_samples", "sample_count", "num_samples"),
    "metric": ("metric", "primary_metric", "eval_metric"),
}

_SCIENTIFIC_CATEGORIES = {
    "dataset",
    "preprocessing",
    "model",
    "checkpoint",
    "optimization",
    "training",
    "inference",
    "simulation",
    "evaluation",
    "metric",
    "aggregation",
    "seed",
    "sample_count",
    "threshold",
}


def _norm(value: str) -> str:
    return value.strip().lower().replace("-", "_").replace(" ", "_")


def _candidate_keys(name: str) -> set[str]:
    base = _norm(name)
    keys = {base}
    for canonical, aliases in _KEY_ALIASES.items():
        if base == canonical or base in aliases:
            keys.update(aliases)
            keys.add(canonical)
    return keys


def _values_match(paper_val: str, code_val: str) -> bool:
    p_clean = paper_val.strip().strip("'\"")
    c_clean = code_val.strip().strip("'\"")
    if p_clean.lower() == c_clean.lower():
        return True
    try:
        p_num = float(p_clean)
        c_num = float(c_clean)
    except ValueError:
        return False
    return (
        math.isfinite(p_num)
        and math.isfinite(c_num)
        and math.isclose(p_num, c_num, rel_tol=1e-9, abs_tol=1e-12)
    )


def _select_best_setting(matches: list[ExtractedSetting]) -> ExtractedSetting:
    """Prefer literal, confirmed_consumed, referenced settings deterministically."""
    rank = {"literal": 0, "inherited": 1, "env_var": 2, "computed_expression": 3, "unresolved": 4}
    state_rank = {"confirmed_consumed": 0, "referenced": 1, "declared": 2}
    return sorted(
        matches,
        key=lambda s: (
            rank.get(s.value_kind, 5),
            state_rank.get(s.evidence_state, 3),
            s.file_path,
            s.line_locator,
        ),
    )[0]


def _locator_matches(supplied: str, result: QuoteVerificationResult) -> bool:
    """Strictly verify that ``supplied`` identifies the verified element or table.

    Page-only or bbox-only locators are rejected. Callers must provide either an
    exact match to ``result.matched_locator`` or a structured locator containing the
    matching element ID (plus matching page and bbox when supplied).
    """
    cleaned = supplied.strip()
    if not cleaned or not result.matched_locator:
        return False
    if cleaned == result.matched_locator:
        return True

    # If the quote matched only across combined full_text, only "full_text" matches.
    if result.matched_locator == "full_text":
        return cleaned == "full_text"

    page_m = _LOCATOR_PAGE_RE.search(cleaned)
    el_m = _LOCATOR_EL_RE.search(cleaned)
    bbox_m = _LOCATOR_BBOX_RE.search(cleaned)

    # Require an explicit element identifier; page-only or bbox-only MUST fail.
    if not el_m:
        return False
    if result.matched_element_id is None or el_m.group(1) != result.matched_element_id:
        return False

    if page_m and (result.matched_page is None or int(page_m.group(1)) != result.matched_page):
        return False
    if bbox_m:
        matched_bbox_m = _LOCATOR_BBOX_RE.search(result.matched_locator)
        if not matched_bbox_m or bbox_m.group(1) != matched_bbox_m.group(1):
            return False
    return True


def verify_paper_requirement_evidence(
    requirement: ScientificRequirement,
    *,
    target: TargetContract,
    paper: StructuredPaper | None,
    original_pdf_path: Path | None = None,
    explicit_quote_verifications: dict[str, bool] | None = None,
) -> tuple[bool, list[str]]:
    """Independently verify a requirement's paper evidence against original PDF + parse.

    Caller-supplied ``requirement.evidence.verified`` is NEVER trusted.
    For non-synthetic targets, the original PDF bytes must exist and their SHA-256
    must match both ``paper.source_sha256`` and ``requirement.evidence.source_sha256``.
    """
    issues: list[str] = []

    if explicit_quote_verifications is not None and (
        explicit_quote_verifications.get(requirement.id) is False
    ):
        issues.append("explicit quote verification reported False")

    if paper is None:
        issues.append("no parsed StructuredPaper artifact provided for this run")
        return False, issues

    # Synthetic evidence MUST NEVER be accepted for a real-reproduction/benchmark target.
    if target.run_kind != "synthetic_demo" and paper.metadata.is_synthetic:
        issues.append(
            "synthetic paper artifact cannot be accepted as evidence for a real reproduction"
        )

    actual_pdf_sha: str | None = None
    if original_pdf_path is not None:
        if not original_pdf_path.is_file():
            issues.append(f"original paper PDF does not exist: {original_pdf_path.name}")
        else:
            actual_pdf_sha = sha256_file(original_pdf_path)
            if actual_pdf_sha != paper.source_sha256:
                issues.append(
                    f"StructuredPaper source_sha256 ({paper.source_sha256[:12]}...) does not "
                    f"match original PDF SHA-256 ({actual_pdf_sha[:12]}...)"
                )
    elif target.run_kind != "synthetic_demo":
        issues.append(
            "missing original paper PDF artifact; cannot bind StructuredPaper to source bytes"
        )

    evidence = requirement.evidence
    if not evidence.source_sha256:
        issues.append("missing source_sha256 on PaperEvidence")
    elif evidence.source_sha256 != paper.source_sha256:
        issues.append(
            f"source_sha256 mismatch (evidence={evidence.source_sha256[:12]}... vs "
            f"paper={paper.source_sha256[:12]}...)"
        )
    elif actual_pdf_sha is not None and evidence.source_sha256 != actual_pdf_sha:
        issues.append(
            f"evidence source_sha256 ({evidence.source_sha256[:12]}...) does not match "
            f"original PDF SHA-256 ({actual_pdf_sha[:12]}...)"
        )

    quote_result = verify_quote_in_structured_paper(paper, evidence.quote)
    if not quote_result.verified:
        issues.append(f"quote verification failed: {quote_result.reason}")
    elif not _locator_matches(evidence.locator, quote_result):
        issues.append(
            f"evidence locator {evidence.locator!r} does not match verified location "
            f"{quote_result.matched_locator!r}"
        )

    return not issues, issues


def _consumption_explanation(state: str) -> str:
    if state == "confirmed_consumed":
        return "Consumption is confirmed by explicit evidence."
    if state == "referenced":
        return (
            "Static analysis found a reference (evidence_state='referenced'), "
            "but cannot confirm the value reaches the executed experiment path."
        )
    return (
        "Static analysis found a declaration only (evidence_state='declared'); "
        "no reference or consumption in the experiment path was proven."
    )


def reconcile_paper_and_repo(
    *,
    run_id: str,
    target: TargetContract,
    target_sha256: str,
    repo_report: RepositoryIntelligenceReport,
    paper: StructuredPaper | None = None,
    original_pdf_path: Path | None = None,
    paper_quote_verifications: dict[str, bool] | None = None,
) -> tuple[ConfigurationAudit, ReconciliationReport]:
    """Reconcile a frozen ``TargetContract`` against a static ``RepositoryIntelligenceReport``."""
    warnings: list[str] = list(repo_report.warnings)
    recon_items: list[ReconciliationItem] = []
    audit_items: list[ScientificConfigurationItem] = []
    matched_setting_keys: set[tuple[str, str]] = set()
    code_state_counts: dict[str, int] = {}

    paper_verified_count = 0
    paper_unverified_count = 0
    direction_a_matched = 0
    direction_a_candidate_matches = 0
    original_pdf_sha: str | None = (
        sha256_file(original_pdf_path)
        if original_pdf_path is not None and original_pdf_path.is_file()
        else None
    )

    if paper is None:
        warnings.append(
            "No parsed StructuredPaper artifact supplied; no paper requirement can be "
            "marked verified (caller-supplied verified=True flags are ignored)."
        )

    # --- Direction A: Paper -> Code ---
    for req in target.requirements:
        ev_verified, ev_issues = verify_paper_requirement_evidence(
            req,
            target=target,
            paper=paper,
            original_pdf_path=original_pdf_path,
            explicit_quote_verifications=paper_quote_verifications,
        )
        if ev_verified:
            paper_verified_count += 1
        else:
            paper_unverified_count += 1
            warnings.append(
                f"Requirement {req.id!r} paper evidence failed verification: "
                + "; ".join(ev_issues)
            )

        unverified_prefix = (
            f"UNVERIFIED PAPER EVIDENCE ({'; '.join(ev_issues)}). " if not ev_verified else ""
        )

        # Store an honest copy of paper evidence whose verified flag reflects our actual check.
        honest_paper_ev = req.evidence.model_copy(update={"verified": ev_verified})

        candidates = _candidate_keys(req.name)
        setting_matches = [s for s in repo_report.extracted_settings if _norm(s.key) in candidates]
        metric_symbol = None
        if not setting_matches and req.category == "metric":
            req_val_norm = _norm(req.value)
            for sym in repo_report.metric_definitions:
                if req_val_norm in _norm(sym.name) or _norm(req.name) in _norm(sym.name):
                    metric_symbol = sym
                    break

        if not setting_matches and metric_symbol is None:
            recon_items.append(
                ReconciliationItem(
                    id=f"req_{req.id}",
                    direction="paper_to_code",
                    category=req.category,
                    setting_name=req.name,
                    requirement_ids=[req.id],
                    paper_value=req.value,
                    paper_evidence=honest_paper_ev,
                    code_value=None,
                    code_value_kind=None,
                    code_evidence=None,
                    code_evidence_state=None,
                    finding="paper_not_implemented",
                    resolution_status="unresolved",
                    paper_evidence_verified=ev_verified,
                    paper_evidence_issues=ev_issues,
                    explanation=(
                        f"{unverified_prefix}"
                        f"No static evidence for paper requirement {req.name}={req.value!r} "
                        "was found in inspected files. This does not prove the logic is absent "
                        "at runtime (e.g., it may be dynamically constructed or outside limits)."
                    ),
                )
            )
            audit_items.append(
                ScientificConfigurationItem(
                    id=f"req_{req.id}",
                    category=req.category,
                    name=req.name,
                    requirement_ids=[req.id],
                    paper_value=req.value,
                    paper_evidence=honest_paper_ev,
                    finding="paper_not_implemented",
                    notes=f"{unverified_prefix}No static evidence found in inspected snapshot.",
                )
            )
            continue

        if metric_symbol is not None:
            code_ev = CodeEvidence(
                path=metric_symbol.file_path,
                locator=metric_symbol.locator,
                snippet=metric_symbol.name,
            )
            code_state_counts[metric_symbol.evidence_state] = (
                code_state_counts.get(metric_symbol.evidence_state, 0) + 1
            )
            direction_a_candidate_matches += 1
            recon_items.append(
                ReconciliationItem(
                    id=f"req_{req.id}",
                    direction="paper_to_code",
                    category=req.category,
                    setting_name=req.name,
                    requirement_ids=[req.id],
                    paper_value=req.value,
                    paper_evidence=honest_paper_ev,
                    code_value=metric_symbol.name,
                    code_value_kind="unresolved",
                    code_evidence=code_ev,
                    code_evidence_state=metric_symbol.evidence_state,
                    finding="paper_partially_implemented",
                    resolution_status="needs_review",
                    paper_evidence_verified=ev_verified,
                    paper_evidence_issues=ev_issues,
                    explanation=(
                        f"{unverified_prefix}"
                        f"Found metric function candidate {metric_symbol.name!r} at "
                        f"{metric_symbol.locator}, but static AST inspection cannot confirm "
                        "mathematical equivalence with the paper metric. "
                        f"{_consumption_explanation(metric_symbol.evidence_state)}"
                    ),
                )
            )
            audit_items.append(
                ScientificConfigurationItem(
                    id=f"req_{req.id}",
                    category=req.category,
                    name=req.name,
                    requirement_ids=[req.id],
                    paper_value=req.value,
                    paper_evidence=honest_paper_ev,
                    code_experiment_value=metric_symbol.name,
                    code_evidence=code_ev,
                    finding="paper_partially_implemented",
                    notes=(
                        f"{unverified_prefix}"
                        "Metric function located statically; formula and consumption review "
                        "required."
                    ),
                )
            )
            continue

        chosen = _select_best_setting(setting_matches)
        for m in setting_matches:
            matched_setting_keys.add((m.file_path, m.line_locator))
        code_state_counts[chosen.evidence_state] = (
            code_state_counts.get(chosen.evidence_state, 0) + 1
        )
        code_ev = CodeEvidence(
            path=chosen.file_path,
            locator=chosen.line_locator,
            snippet=f"{chosen.key} = {chosen.value or chosen.raw_expression or '<unresolved>'}",
        )

        # Ambiguity: non-literal (env_var / computed_expression / unresolved).
        if chosen.value_kind != "literal" or chosen.value is None:
            recon_items.append(
                ReconciliationItem(
                    id=f"req_{req.id}",
                    direction="paper_to_code",
                    category=req.category,
                    setting_name=req.name,
                    requirement_ids=[req.id],
                    paper_value=req.value,
                    paper_evidence=honest_paper_ev,
                    code_value=chosen.raw_expression,
                    code_value_kind=chosen.value_kind,
                    code_evidence=code_ev,
                    code_evidence_state=chosen.evidence_state,
                    finding="paper_partially_implemented",
                    resolution_status="needs_review",
                    paper_evidence_verified=ev_verified,
                    paper_evidence_issues=ev_issues,
                    explanation=(
                        f"{unverified_prefix}"
                        f"Repository declares {chosen.key!r} at {chosen.line_locator}, "
                        f"but value is {chosen.value_kind} ({chosen.raw_expression!r}) and "
                        "cannot be statically resolved to verify against paper value "
                        f"{req.value!r}. {_consumption_explanation(chosen.evidence_state)}"
                    ),
                )
            )
            audit_items.append(
                ScientificConfigurationItem(
                    id=f"req_{req.id}",
                    category=req.category,
                    name=req.name,
                    requirement_ids=[req.id],
                    paper_value=req.value,
                    paper_evidence=honest_paper_ev,
                    code_default=chosen.raw_expression,
                    code_evidence=code_ev,
                    finding="paper_partially_implemented",
                    notes=(
                        f"{unverified_prefix}"
                        f"Non-literal ({chosen.value_kind}); manual/runtime review required."
                    ),
                )
            )
            continue

        distinct_literals = {
            m.value for m in setting_matches if m.value_kind == "literal" and m.value is not None
        }
        has_conflict_across_files = len(distinct_literals) > 1
        values_equal = _values_match(req.value, chosen.value)

        if values_equal and not ev_verified:
            # NEVER report a verified 'match' when paper evidence failed verification!
            finding: ScientificFinding = "paper_partially_implemented"
            resolution = "needs_review"
            direction_a_candidate_matches += 1
            explanation = (
                f"{unverified_prefix}"
                f"Candidate static code value {chosen.key}={chosen.value!r} at "
                f"{chosen.line_locator} agrees with claimed value {req.value!r}, "
                "but cannot be counted as a verified match because paper evidence is unverified. "
                f"{_consumption_explanation(chosen.evidence_state)}"
            )
            audit_items.append(
                ScientificConfigurationItem(
                    id=f"req_{req.id}",
                    category=req.category,
                    name=req.name,
                    requirement_ids=[req.id],
                    paper_value=req.value,
                    paper_evidence=honest_paper_ev,
                    code_default=chosen.value,
                    code_evidence=code_ev,
                    chosen_value=None,
                    finding=finding,
                    notes=explanation,
                )
            )
        elif values_equal:
            finding = "match"
            is_consumed = chosen.evidence_state == "confirmed_consumed"
            if not has_conflict_across_files and is_consumed:
                resolution = "resolved"
                direction_a_matched += 1
            else:
                resolution = "needs_review"
                direction_a_candidate_matches += 1

            explanation = (
                f"Paper evidence verified. Static code value {chosen.key}={chosen.value!r} at "
                f"{chosen.line_locator} equals paper value {req.value!r}. "
                f"{_consumption_explanation(chosen.evidence_state)}"
            )
            if has_conflict_across_files:
                explanation += (
                    f" Multiple conflicting literal definitions detected: "
                    f"{sorted(distinct_literals)}."
                )
                warnings.append(
                    f"Multiple literal definitions for {req.name!r}: {sorted(distinct_literals)}"
                )
            audit_items.append(
                ScientificConfigurationItem(
                    id=f"req_{req.id}",
                    category=req.category,
                    name=req.name,
                    requirement_ids=[req.id],
                    paper_value=req.value,
                    paper_evidence=honest_paper_ev,
                    code_default=chosen.value,
                    code_evidence=code_ev,
                    chosen_value=chosen.value,
                    finding="match",
                    notes=explanation,
                )
            )
        else:
            finding = "conflict_detected"
            resolution = "needs_review"
            explanation = (
                f"{unverified_prefix}"
                f"CONFLICT: paper states {req.name}={req.value!r}, whereas repository "
                f"specifies {chosen.key}={chosen.value!r} at {chosen.line_locator}. "
                f"{_consumption_explanation(chosen.evidence_state)}"
            )
            if has_conflict_across_files:
                explanation += f" Other literals seen: {sorted(distinct_literals)}."
            audit_items.append(
                ScientificConfigurationItem(
                    id=f"req_{req.id}",
                    category=req.category,
                    name=req.name,
                    requirement_ids=[req.id],
                    paper_value=req.value,
                    paper_evidence=honest_paper_ev,
                    code_default=chosen.value,
                    code_evidence=code_ev,
                    chosen_value=None,
                    finding="conflict_detected",
                    notes=explanation,
                )
            )

        recon_items.append(
            ReconciliationItem(
                id=f"req_{req.id}",
                direction="bidirectional",
                category=req.category,
                setting_name=req.name,
                requirement_ids=[req.id],
                paper_value=req.value,
                paper_evidence=honest_paper_ev,
                code_value=chosen.value,
                code_value_kind=chosen.value_kind,
                code_evidence=code_ev,
                code_evidence_state=chosen.evidence_state,
                finding=finding,
                resolution_status=resolution,
                paper_evidence_verified=ev_verified,
                paper_evidence_issues=ev_issues,
                explanation=explanation,
            )
        )

    # --- Direction B: Code -> Paper (undocumented repository settings) ---
    seen_undoc_keys: set[str] = set()
    direction_b_undoc = 0
    for setting in repo_report.extracted_settings:
        if setting.category_hint not in _SCIENTIFIC_CATEGORIES:
            continue
        if (setting.file_path, setting.line_locator) in matched_setting_keys:
            continue
        norm_key = _norm(setting.key)
        if norm_key in seen_undoc_keys:
            continue
        seen_undoc_keys.add(norm_key)
        direction_b_undoc += 1
        code_state_counts[setting.evidence_state] = (
            code_state_counts.get(setting.evidence_state, 0) + 1
        )
        code_ev = CodeEvidence(
            path=setting.file_path,
            locator=setting.line_locator,
            snippet=f"{setting.key} = {setting.value or setting.raw_expression or '<unresolved>'}",
        )
        fallback_val = setting.value or setting.raw_expression or "<unresolved>"
        is_resolved = (
            setting.value_kind == "literal" and setting.evidence_state == "confirmed_consumed"
        )
        explanation = (
            f"Repository defines scientific setting {setting.key}={fallback_val!r} at "
            f"{setting.line_locator} ({setting.value_kind}), which is not specified in "
            f"the frozen target requirements. {_consumption_explanation(setting.evidence_state)}"
        )
        recon_items.append(
            ReconciliationItem(
                id=f"code_{norm_key}",
                direction="code_to_paper",
                category=setting.category_hint,
                setting_name=setting.key,
                code_value=setting.value or setting.raw_expression,
                code_value_kind=setting.value_kind,
                code_evidence=code_ev,
                code_evidence_state=setting.evidence_state,
                finding="paper_missing",
                resolution_status="resolved" if is_resolved else "needs_review",
                paper_evidence_verified=False,
                paper_evidence_issues=[],
                explanation=explanation,
            )
        )
        audit_items.append(
            ScientificConfigurationItem(
                id=f"code_{norm_key}",
                category=setting.category_hint,
                name=setting.key,
                paper_value=None,
                code_default=fallback_val,
                code_evidence=code_ev,
                chosen_value=fallback_val,
                finding="paper_missing",
                notes=explanation,
            )
        )

    entry_points = list(repo_report.entrypoint_candidates)
    if not entry_points and repo_report.experiment_scripts:
        entry_points.append(
            CodeEvidence(
                path=repo_report.experiment_scripts[0],
                locator=f"{repo_report.experiment_scripts[0]}:L1",
                snippet="experiment script candidate",
            )
        )
    if not entry_points and repo_report.files_inspected:
        entry_points.append(
            CodeEvidence(
                path=repo_report.files_inspected[0],
                locator=f"{repo_report.files_inspected[0]}:L1",
                snippet="fallback inspected file (no entrypoint detected)",
            )
        )

    execution_path = [
        ExecutionPathStep(
            order=1,
            role="static_entrypoint_candidate",
            evidence=entry_points[0],
            inputs=["paper target contract"],
            outputs=["configuration audit"],
        )
    ]

    if not audit_items:
        audit_items.append(
            ScientificConfigurationItem(
                id="empty_placeholder",
                category="other",
                name="no_settings_detected",
                code_evidence=entry_points[0],
                chosen_value="unknown",
                finding="paper_missing",
                notes="No scientific settings were statically extracted.",
            )
        )

    audit = ConfigurationAudit(
        target_sha256=target_sha256,
        repository_path="workspace/repo",
        repository_commit=repo_report.acquisition.resolved_commit,
        experiment_kind=target.selected_experiment,
        entry_points=entry_points,
        execution_path=execution_path,
        configuration=audit_items,
        warnings=list(dict.fromkeys(warnings)),
    )

    counts: dict[str, int] = {}
    for item in recon_items:
        counts[item.finding] = counts.get(item.finding, 0) + 1

    if counts.get("conflict_detected", 0) > 0:
        overall = "conflicts_detected"
    elif counts.get("paper_not_implemented", 0) > 0:
        overall = "incomplete"
    elif paper_unverified_count > 0 or any(
        item.resolution_status != "resolved" for item in recon_items
    ):
        overall = "needs_review"
    else:
        overall = "reconciled"

    report = ReconciliationReport(
        run_id=run_id,
        target_sha256=target_sha256,
        original_pdf_sha256=original_pdf_sha,
        repository_url=repo_report.acquisition.repository_url,
        repository_commit=repo_report.acquisition.resolved_commit,
        overall_status=overall,
        paper_verified_count=paper_verified_count,
        paper_unverified_count=paper_unverified_count,
        direction_a_total=len(target.requirements),
        direction_a_matched=direction_a_matched,
        direction_a_candidate_matches=direction_a_candidate_matches,
        direction_b_undocumented=direction_b_undoc,
        code_state_counts=dict(sorted(code_state_counts.items())),
        summary_counts=dict(sorted(counts.items())),
        items=recon_items,
        warnings=list(dict.fromkeys(warnings)),
        generated_at_utc=datetime.now(timezone.utc).isoformat(),
    )
    return audit, report


def build_reconciliation_knowledge_graph(
    *,
    graph_id: str,
    target: TargetContract,
    target_sha256: str,
    repo_report: RepositoryIntelligenceReport,
    recon_report: ReconciliationReport,
) -> KnowledgeGraph:
    """Build a valid provenance-aware KnowledgeGraph from paper + repo + reconciliation."""
    nodes: list[KGNode] = []
    edges: list[KGEdge] = []
    repo_commit = repo_report.acquisition.resolved_commit
    repo_url = repo_report.acquisition.repository_url

    paper_id = "paper_target"
    paper_node_epistemic = (
        "published_claim" if recon_report.paper_unverified_count == 0 else "unknown_or_disputed"
    )
    nodes.append(
        KGNode(
            node_id=paper_id,
            node_type="paper",
            epistemic_category=paper_node_epistemic,  # type: ignore[arg-type]
            label=target.selected_experiment,
            summary=target.contribution,
            provenance=ProvenanceMetadata(
                file_sha256=target_sha256,
                evidence_locator=target.result_location,
            ),
        )
    )

    exp_id = "experiment_target"
    nodes.append(
        KGNode(
            node_id=exp_id,
            node_type="experiment",
            epistemic_category=paper_node_epistemic,  # type: ignore[arg-type]
            label=target.selected_experiment,
            summary=f"Target metric {target.metric_name}={target.metric_value}",
            provenance=ProvenanceMetadata(evidence_locator=target.result_location),
        )
    )
    edges.append(
        KGEdge(
            edge_id="e_paper_exp",
            source_id=paper_id,
            target_id=exp_id,
            edge_type="proposes",
            epistemic_category=paper_node_epistemic,  # type: ignore[arg-type]
            rationale="Target experiment defined in frozen TargetContract.",
        )
    )

    for idx, script_path in enumerate(repo_report.experiment_scripts[:25]):
        script_id = f"script_{idx}"
        script_sha = repo_report.file_hashes.get(script_path)
        nodes.append(
            KGNode(
                node_id=script_id,
                node_type="software",
                epistemic_category="repository_implementation",
                label=script_path,
                summary=f"Statically identified experiment script ({script_path}).",
                provenance=ProvenanceMetadata(
                    source_url=repo_url,
                    repository_commit=repo_commit,
                    file_sha256=script_sha,
                    evidence_locator=script_path,
                ),
            )
        )
        edges.append(
            KGEdge(
                edge_id=f"e_exp_script_{idx}",
                source_id=exp_id,
                target_id=script_id,
                edge_type="implemented_by",
                epistemic_category="repository_implementation",
                rationale="Experiment script discovered via static repository scan.",
                evidence_locator=script_path,
            )
        )

    for idx, ds_sym in enumerate(repo_report.dataset_loaders[:25]):
        ds_id = f"ds_ref_{idx}"
        nodes.append(
            KGNode(
                node_id=ds_id,
                node_type="dataset",
                epistemic_category="repository_implementation",
                label=ds_sym.name,
                summary=f"Static dataset loader reference in {ds_sym.file_path}",
                provenance=ProvenanceMetadata(
                    source_url=repo_url,
                    repository_commit=repo_commit,
                    file_sha256=ds_sym.source_sha256,
                    evidence_locator=ds_sym.locator,
                ),
            )
        )
        edges.append(
            KGEdge(
                edge_id=f"e_exp_ds_{idx}",
                source_id=exp_id,
                target_id=ds_id,
                edge_type="uses_dataset",
                epistemic_category="repository_implementation",
                rationale="Static dataset-loading call reference (runtime not executed).",
                evidence_locator=ds_sym.locator,
            )
        )

    for idx, metric_sym in enumerate(repo_report.metric_definitions[:25]):
        m_id = f"metric_sym_{idx}"
        nodes.append(
            KGNode(
                node_id=m_id,
                node_type="metric",
                epistemic_category="repository_implementation",
                label=metric_sym.name,
                summary=f"Static metric/evaluation definition in {metric_sym.file_path}",
                provenance=ProvenanceMetadata(
                    source_url=repo_url,
                    repository_commit=repo_commit,
                    file_sha256=metric_sym.source_sha256,
                    evidence_locator=metric_sym.locator,
                ),
            )
        )
        edges.append(
            KGEdge(
                edge_id=f"e_exp_metric_{idx}",
                source_id=exp_id,
                target_id=m_id,
                edge_type="reports_metric",
                epistemic_category="repository_implementation",
                rationale="Static evaluation/metric definition detected in repository source.",
                evidence_locator=metric_sym.locator,
            )
        )

    for idx, dep in enumerate(repo_report.dependency_declarations[:50]):
        dep_id = f"dep_{idx}"
        nodes.append(
            KGNode(
                node_id=dep_id,
                node_type="software",
                epistemic_category="repository_implementation",
                label=f"{dep.name}{dep.specifier}",
                summary=f"Declared dependency in {dep.source_file}",
                provenance=ProvenanceMetadata(
                    source_url=repo_url,
                    repository_commit=repo_commit,
                    software_version=dep.specifier or None,
                    file_sha256=dep.source_sha256,
                    evidence_locator=dep.line_locator,
                ),
            )
        )
        edges.append(
            KGEdge(
                edge_id=f"e_exp_dep_{idx}",
                source_id=exp_id,
                target_id=dep_id,
                edge_type="implemented_by",
                epistemic_category="repository_implementation",
                rationale="Static dependency declaration found in repository metadata.",
                evidence_locator=dep.line_locator,
            )
        )

    for idx, item in enumerate(recon_report.items):
        cfg_node_id = f"cfg_{idx}"
        if (
            item.finding == "match"
            and item.paper_evidence_verified
            and item.resolution_status == "resolved"
        ):
            epistemic = "repository_implementation"
            edge_type = "supports"
        elif item.finding == "conflict_detected":
            epistemic = "unknown_or_disputed"
            edge_type = "contradicts"
        else:
            epistemic = "unknown_or_disputed"
            edge_type = "configured_by"

        nodes.append(
            KGNode(
                node_id=cfg_node_id,
                node_type="configuration",
                epistemic_category=epistemic,  # type: ignore[arg-type]
                label=item.setting_name,
                summary=item.explanation,
                provenance=ProvenanceMetadata(
                    source_url=repo_url,
                    repository_commit=repo_commit,
                    evidence_locator=(
                        item.code_evidence.locator
                        if item.code_evidence and item.code_evidence.locator
                        else (item.paper_evidence.locator if item.paper_evidence else None)
                    ),
                ),
                attributes={
                    "finding": item.finding,
                    "resolution_status": item.resolution_status,
                    "paper_evidence_verified": str(item.paper_evidence_verified),
                },
            )
        )
        edges.append(
            KGEdge(
                edge_id=f"e_exp_cfg_{idx}",
                source_id=exp_id,
                target_id=cfg_node_id,
                edge_type=edge_type,  # type: ignore[arg-type]
                epistemic_category=epistemic,  # type: ignore[arg-type]
                rationale=item.explanation,
                evidence_locator=(item.code_evidence.locator if item.code_evidence else None),
            )
        )

    return KnowledgeGraph(
        graph_id=graph_id,
        is_synthetic=target.is_synthetic,
        nodes=nodes,
        edges=edges,
    )
