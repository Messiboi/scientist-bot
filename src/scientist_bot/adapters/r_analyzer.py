"""Zero-execution pure-Python R static analyzer (``r_lexical_static_v1``).

Security guarantees:
- NEVER executes ``Rscript``, ``source()``, ``eval()``, ``library()``, ``require()``,
  ``install.packages()``, or any shell command on repository content.
- Refuses symlinks and oversized files cleanly.
- Uses a lexical/structural scanner (comments, strings, balanced delimiters, top-level
  and block statements). This is intentionally documented as a subset of R syntax,
  NOT full R grammar equivalence.
- Only assigns ``evidence_state`` values ``"declared"`` or ``"referenced"``; NEVER
  manufactures ``"confirmed_consumed"`` from static lexical analysis.
- ``build_r_dependency_manifest()`` and ``build_r_runtime_spec()`` NEVER invent or
  guess unverified package versions and NEVER generate a misleading ``renv.lock``.
"""

from __future__ import annotations

import platform
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from scientist_bot.core.hashing import sha256_bytes
from scientist_bot.schemas.common import ScientificCategory
from scientist_bot.schemas.r_analysis import (
    RAssignment,
    RDependencyManifest,
    RFunctionCall,
    RFunctionDef,
    RMethodologyFinding,
    RPackageDependency,
    RPackageRef,
    RRuntimeSpec,
    RStaticAnalysisReport,
)
from scientist_bot.schemas.repository import CodeSymbolRecord, ExtractedSetting, ValueKind

DEFAULT_MAX_R_BYTES = 5 * 1024 * 1024

_DATASET_LOADER_CALLEES = frozenset(
    {
        "read.csv",
        "read.csv2",
        "read.table",
        "read.delim",
        "read_csv",
        "read_csv2",
        "read_tsv",
        "read_delim",
        "fread",
        "readRDS",
        "read_rds",
        "read_excel",
        "read_parquet",
        "load",
    }
)
_PREPROCESSING_CALLEES = frozenset(
    {
        "select",
        "mutate",
        "filter",
        "drop_na",
        "na.omit",
        "scale",
        "colMeans",
        "apply",
        "lapply",
        "sapply",
        "sweep",
        "rename",
        "clean_names",
        "initial_split",
        "training",
        "testing",
        "preProcess",
        "recipe",
        "step_normalize",
        "factor",
        "as.factor",
        "ifelse",
        "case_when",
    }
)
_MODEL_CALLEES = frozenset(
    {
        "glm",
        "lm",
        "glmnet",
        "cv.glmnet",
        "randomForest",
        "ranger",
        "xgboost",
        "xgb.train",
        "svm",
        "train",
        "lrm",
        "logistf",
    }
)
_CV_CALLEES = frozenset({"cv.glmnet", "vfold_cv", "createFolds", "trainControl"})
_SEED_CALLEES = frozenset({"set.seed", "RNGkind"})
_METRIC_CALLEES = frozenset(
    {
        "roc",
        "auc",
        "ci.auc",
        "coords",
        "roc_auc",
        "brier",
        "brier_score",
        "eval_binary",
        "best_threshold_youden",
        "confusionMatrix",
        "logLoss",
        "mean",
    }
)
_OUTPUT_CALLEES = frozenset(
    {
        "write.csv",
        "write.csv2",
        "write_csv",
        "write_tsv",
        "write.table",
        "saveRDS",
        "write_rds",
        "save",
        "ggsave",
        "pdf",
        "png",
        "tiff",
        "svg",
        "writeLines",
        "sink",
    }
)
_INSTALL_CALLEES = frozenset(
    {
        "install.packages",
        "BiocManager::install",
        "devtools::install_github",
        "remotes::install_github",
        "remotes::install_version",
        "pak::pkg_install",
    }
)
_NETWORK_CALLEES = frozenset(
    {
        "download.file",
        "url",
        "curl",
        "curl_download",
        "httr::GET",
        "httr2::request",
        "readLines",
    }
)
_ENV_CALLEES = frozenset({"Sys.getenv", "Sys.setenv"})

_SECURITY_CALLEES: dict[str, tuple[str, str]] = {
    "system": ("critical", "Arbitrary OS command execution via system()"),
    "system2": ("critical", "Arbitrary OS command execution via system2()"),
    "shell": ("critical", "Arbitrary shell execution via shell()"),
    "pipe": ("critical", "Subprocess pipe creation via pipe()"),
    "unlink": ("critical", "Filesystem deletion via unlink()"),
    "file.remove": ("critical", "Filesystem deletion via file.remove()"),
    "source": ("warning", "Dynamic R code execution via source()"),
    "eval": ("critical", "Dynamic expression evaluation via eval()"),
    "parse": ("warning", "Dynamic R code parsing via parse()"),
    "install.packages": ("warning", "Automatic package installation/network fetch at runtime"),
    "BiocManager::install": ("warning", "Automatic Bioconductor package installation at runtime"),
    "devtools::install_github": ("critical", "Unpinned remote GitHub code install at runtime"),
    "remotes::install_github": ("critical", "Unpinned remote GitHub code install at runtime"),
    "download.file": ("warning", "Network file download at runtime"),
    "Sys.getenv": ("info", "Environment variable read"),
    "Sys.setenv": ("warning", "Environment variable mutation"),
}

_ASSIGN_RE = re.compile(
    r"^\s*(`[^`]+`|[A-Za-z.][A-Za-z0-9._]*)\s*(<<-|<-|=)\s*(.+)$",
    re.DOTALL,
)
_FUNC_DEF_RE = re.compile(
    r"^\s*(`[^`]+`|[A-Za-z.][A-Za-z0-9._]*)\s*(?:<<-|<-|=)\s*function\s*\(([^)]*)\)",
    re.DOTALL,
)
_CALL_RE = re.compile(
    r"(?<![A-Za-z0-9._`])((?:[A-Za-z.][A-Za-z0-9._]*::+)?[A-Za-z.][A-Za-z0-9._]*)\s*\("
)
_NS_REF_RE = re.compile(r"\b([A-Za-z][A-Za-z0-9.]*)::([A-Za-z.][A-Za-z0-9._]*)")
_STR_LIT_RE = re.compile(r"""^(?:"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')$""", re.DOTALL)
_NUM_LIT_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?L?$")
_BOOL_NULL_RE = re.compile(r"^(?:TRUE|FALSE|T|F|NULL|NA|NA_integer_|NA_real_|NA_character_)$")
_QUOTED_TOKEN_RE = re.compile(r"""(?:"([^"\\]*(?:\\.[^"\\]*)*)"|'([^'\\]*(?:\\.[^'\\]*)*)')""")
_HARDCODED_PATH_RE = re.compile(
    r"""(?:[A-Za-z]:[\\/]|/Users/|/home/|/Volumes/|/mnt/|/tmp/|OneDrive|Desktop)""",
    re.IGNORECASE,
)
_URL_RE = re.compile(r"""https?://[^\s"'`)]+""", re.IGNORECASE)
_KEYWORDS = frozenset(
    {"if", "else", "for", "while", "repeat", "function", "in", "next", "break", "return"}
)
_STABILITY_GE_RE = re.compile(r">=\s*(?:pi_star|pi_thr|stab_thr|0\.7\d?)", re.IGNORECASE)
_STABILITY_GT_RE = re.compile(r"(?<![=<>!])>\s*(?:pi_star|pi_thr|stab_thr)", re.IGNORECASE)
_YOUDEN_TEST_RE = re.compile(r"\by_?test\b|\btest_?y\b|\btest_?dat\b", re.IGNORECASE)


@dataclass
class _Token:
    kind: str  # "string", "comment", "code"
    text: str
    line: int


def _strip_quotes(raw: str) -> str:
    s = raw.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in {"'", '"', "`"}:
        return s[1:-1]
    return s


def _infer_r_category(name: str, raw_value: str) -> ScientificCategory:
    low = name.lower()
    if "seed" in low or "rng" in low:
        return "seed"
    if any(tok in low for tok in ("alpha", "lambda", "penalty", "lr", "learning_rate")):
        return "optimization"
    if any(tok in low for tok in ("pi_star", "thr", "threshold", "youden", "tol")):
        return "threshold"
    if any(tok in low for tok in ("fold", "cv", "boot", "iter", "epoch")):
        return "aggregation"
    if any(tok in low for tok in ("brier", "auc", "roc", "metric", "score", "loss")):
        return "metric"
    if any(tok in low for tok in ("root", "data", "path", "dir", "file", "csv", "split", "train")):
        return "dataset"
    if any(tok in low for tok in ("model", "glm", "ridge", "lasso", "enet", "elastic")):
        return "model"
    if any(tok in low for tok in ("scale", "std", "norm", "prep", "clean")):
        return "preprocessing"
    if "y_test" in raw_value.lower():
        return "evaluation"
    return "other"


def _scan_r_source(source: str) -> tuple[list[tuple[int, int, str, str]], list[str]]:
    """Scan R source into (line_start, line_end, raw_text, code_only_text) statements.

    Returns lexical errors (e.g., unclosed string or unbalanced delimiter) without
    ever evaluating code.
    """
    errors: list[str] = []
    n = len(source)
    i = 0
    line = 1
    paren_depth = 0
    brace_depth = 0
    bracket_depth = 0

    cleaned_lines: list[str] = []
    current_code: list[str] = []

    while i < n:
        ch = source[i]
        if ch == "\n":
            cleaned_lines.append("".join(current_code))
            current_code = []
            line += 1
            i += 1
            continue
        if ch == "#":
            while i < n and source[i] != "\n":
                i += 1
            continue
        if ch in {'"', "'"}:
            quote = ch
            start_line = line
            buf = [ch]
            i += 1
            closed = False
            while i < n:
                c = source[i]
                buf.append(c)
                if c == "\n":
                    cleaned_lines.append("".join(current_code))
                    current_code = []
                    line += 1
                if c == "\\" and i + 1 < n:
                    nxt = source[i + 1]
                    buf.append(nxt)
                    if nxt == "\n":
                        line += 1
                    i += 2
                    continue
                if c == quote:
                    closed = True
                    i += 1
                    break
                i += 1
            if not closed:
                errors.append(f"Unclosed string literal starting at line {start_line}")
            else:
                flat = "".join(buf)
                # Keep string literal on its line if single-line so regex extraction works.
                if "\n" not in flat:
                    current_code.append(flat)
                else:
                    current_code.append('""')
            continue
        if ch == "(":
            paren_depth += 1
        elif ch == ")":
            paren_depth -= 1
            if paren_depth < 0:
                errors.append(f"Unmatched ')' at line {line}")
                paren_depth = 0
        elif ch == "{":
            brace_depth += 1
        elif ch == "}":
            brace_depth -= 1
            if brace_depth < 0:
                errors.append(f"Unmatched '}}' at line {line}")
                brace_depth = 0
        elif ch == "[":
            bracket_depth += 1
        elif ch == "]":
            bracket_depth -= 1
            if bracket_depth < 0:
                errors.append(f"Unmatched ']' at line {line}")
                bracket_depth = 0
        current_code.append(ch)
        i += 1

    cleaned_lines.append("".join(current_code))
    if paren_depth > 0:
        errors.append(f"Unbalanced '(' ({paren_depth} unclosed at EOF)")
    if brace_depth > 0:
        errors.append(f"Unbalanced '{{' ({brace_depth} unclosed at EOF)")
    if bracket_depth > 0:
        errors.append(f"Unbalanced '[' ({bracket_depth} unclosed at EOF)")

    raw_lines = source.splitlines()
    if len(cleaned_lines) < len(raw_lines):
        cleaned_lines.extend([""] * (len(raw_lines) - len(cleaned_lines)))

    # Mask string contents for delimiter matching while retaining line mapping.
    entries: list[tuple[int, int, str, str]] = []
    for idx, raw_line in enumerate(raw_lines, start=1):
        code_line = cleaned_lines[idx - 1] if idx - 1 < len(cleaned_lines) else ""
        entries.append((idx, idx, raw_line, code_line))
    return entries, errors


def _mask_strings(text: str) -> str:
    """Replace string literal interiors with spaces to avoid false keyword/delim hits."""
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch in {'"', "'"}:
            quote = ch
            out.append(ch)
            i += 1
            while i < n:
                c = text[i]
                if c == "\\" and i + 1 < n:
                    out.append("  ")
                    i += 2
                    continue
                if c == quote:
                    out.append(c)
                    i += 1
                    break
                out.append("\n" if c == "\n" else " ")
                i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _extract_balanced_call_args(
    code_lines: list[str], start_line_idx: int, open_col: int
) -> tuple[str, int]:
    """Extract argument text inside ``(...)`` starting at ``open_col`` (0-based line idx)."""
    depth = 0
    buf: list[str] = []
    started = False
    for line_idx in range(start_line_idx, len(code_lines)):
        line_text = code_lines[line_idx]
        masked = _mask_strings(line_text)
        col_start = open_col if line_idx == start_line_idx else 0
        for col in range(col_start, len(line_text)):
            m_ch = masked[col]
            r_ch = line_text[col]
            if not started:
                if m_ch == "(":
                    started = True
                    depth = 1
                continue
            if m_ch == "(":
                depth += 1
                buf.append(r_ch)
            elif m_ch == ")":
                depth -= 1
                if depth == 0:
                    return "".join(buf).strip(), line_idx + 1
                buf.append(r_ch)
            else:
                buf.append(r_ch)
        if started:
            buf.append(" ")
    return "".join(buf).strip(), len(code_lines)


def _find_block_end(code_lines: list[str], start_line_idx: int) -> int:
    """Find matching closing '}' line number (1-based) for a function definition."""
    depth = 0
    saw_brace = False
    for line_idx in range(start_line_idx, len(code_lines)):
        masked = _mask_strings(code_lines[line_idx])
        for ch in masked:
            if ch == "{":
                depth += 1
                saw_brace = True
            elif ch == "}":
                depth -= 1
                if saw_brace and depth == 0:
                    return line_idx + 1
        if not saw_brace and line_idx > start_line_idx + 2:
            # Single-expression function without braces.
            return start_line_idx + 1
    return start_line_idx + 1


def _extract_quoted_strings(text: str) -> list[str]:
    results: list[str] = []
    for m in _QUOTED_TOKEN_RE.finditer(text):
        val = m.group(1) if m.group(1) is not None else m.group(2)
        if val is not None:
            results.append(val)
    return results


def _is_literal_r_value(val: str) -> bool:
    s = val.strip()
    if not s:
        return False
    return bool(_STR_LIT_RE.match(s) or _NUM_LIT_RE.match(s) or _BOOL_NULL_RE.match(s))


def _value_kind_for_r(raw_val: str) -> tuple[str | None, ValueKind]:
    s = raw_val.strip()
    if _STR_LIT_RE.match(s):
        return _strip_quotes(s), "literal"
    if _NUM_LIT_RE.match(s):
        return s.rstrip("L"), "literal"
    if _BOOL_NULL_RE.match(s):
        return s, "literal"
    if "Sys.getenv" in s:
        return None, "env_var"
    if not s:
        return None, "unresolved"
    return None, "computed_expression"


def _add_security_finding(
    findings: list[RMethodologyFinding],
    *,
    seen_keys: set[str],
    finding_id_prefix: str,
    severity: str,
    category: str,
    title: str,
    line_locator: str,
    snippet: str,
    explanation: str,
    confidence: str = "high",
) -> None:
    key = f"{category}:{line_locator}:{title}"
    if key in seen_keys:
        return
    seen_keys.add(key)
    findings.append(
        RMethodologyFinding(
            finding_id=f"{finding_id_prefix}_{len(findings) + 1}",
            severity=severity,  # type: ignore[arg-type]
            category=category,
            title=title,
            line_locator=line_locator,
            snippet=snippet[:240],
            explanation=explanation,
            extraction_method="r_lexical_static_v1",
            confidence=confidence,  # type: ignore[arg-type]
        )
    )


def analyze_r_source(
    source: str,
    *,
    source_path: str,
    source_sha256: str | None = None,
    size_bytes: int | None = None,
) -> RStaticAnalysisReport:
    """Statically analyze R source text without executing any code."""
    encoded = source.encode("utf-8", errors="replace")
    sha = source_sha256 or sha256_bytes(encoded)
    byte_size = size_bytes if size_bytes is not None else len(encoded)
    entries, scan_errors = _scan_r_source(source)
    code_lines = [entry[3] for entry in entries]
    raw_lines = [entry[2] for entry in entries]

    functions: list[RFunctionDef] = []
    assignments: list[RAssignment] = []
    calls: list[RFunctionCall] = []
    packages: list[RPackageRef] = []
    dataset_loaders: list[RFunctionCall] = []
    preprocessing_ops: list[RFunctionCall] = []
    model_calls: list[RFunctionCall] = []
    cv_calls: list[RFunctionCall] = []
    seed_calls: list[RFunctionCall] = []
    metric_refs: list[RFunctionCall] = []
    output_artifacts: list[RFunctionCall] = []
    hardcoded_paths: list[RAssignment] = []
    env_var_refs: list[RFunctionCall] = []
    install_calls: list[RFunctionCall] = []
    network_calls: list[RFunctionCall] = []
    security_risks: list[RMethodologyFinding] = []
    methodology_findings: list[RMethodologyFinding] = []
    extracted_settings: list[ExtractedSetting] = []
    symbols: list[CodeSymbolRecord] = []
    warnings: list[str] = []

    seen_sec: set[str] = set()
    seen_meth: set[str] = set()
    seen_pkg_entries: set[tuple[str, str, int]] = set()
    referenced_names: set[str] = set()

    # First pass: collect bare identifier references across code (comment-stripped).
    joined_masked = _mask_strings("\n".join(code_lines))
    for tok in re.findall(r"\b[A-Za-z.][A-Za-z0-9._]*\b", joined_masked):
        referenced_names.add(tok)

    # Track cv.glmnet calls to detect missing foldid & unshared repeated calls.
    cv_glmnet_no_foldid: list[RFunctionCall] = []
    seed_call_sites: list[RFunctionCall] = []
    pkg_list_vars: dict[str, list[str]] = {}
    in_youden_func = False
    youden_func_end = 0

    for line_idx, (line_no, _, raw_line, code_line) in enumerate(entries):
        stripped_code = code_line.strip()
        if not stripped_code:
            continue
        locator = f"{source_path}:L{line_no}"
        masked_line = _mask_strings(code_line)

        # Function definition check (supports multiline header starting on this line).
        func_match = _FUNC_DEF_RE.match(masked_line)
        if func_match:
            fn_name = _strip_quotes(func_match.group(1))
            params_raw = func_match.group(2).strip()
            params = [p.strip().split("=")[0].strip() for p in params_raw.split(",") if p.strip()]
            # Read original param slice from code_line if present.
            orig_func_m = _FUNC_DEF_RE.match(code_line)
            if orig_func_m:
                orig_params = orig_func_m.group(2).strip()
                params = [
                    p.strip().split("=")[0].strip() for p in orig_params.split(",") if p.strip()
                ]
            end_line = _find_block_end(code_lines, line_idx)
            fn_loc = f"{source_path}:L{line_no}-L{end_line}"
            functions.append(
                RFunctionDef(
                    name=fn_name,
                    parameters=params,
                    line_start=line_no,
                    line_end=end_line,
                    locator=fn_loc,
                    evidence_state="declared",
                )
            )
            sym_kind = (
                "metric_def"
                if any(
                    tok in fn_name.lower() for tok in ("eval", "brier", "auc", "youden", "metric")
                )
                else "function"
            )
            symbols.append(
                CodeSymbolRecord(
                    name=fn_name,
                    kind=sym_kind,  # type: ignore[arg-type]
                    file_path=source_path,
                    line_start=line_no,
                    line_end=end_line,
                    locator=fn_loc,
                    source_sha256=sha,
                    detail=f"R function({', '.join(params)})",
                    evidence_state="declared",
                )
            )
            if "youden" in fn_name.lower() or "threshold" in fn_name.lower():
                in_youden_func = True
                youden_func_end = end_line
            continue

        if in_youden_func and line_no > youden_func_end:
            in_youden_func = False

        # Assignment extraction (skip equality inside call parens by checking leading token).
        assign_match = _ASSIGN_RE.match(code_line)
        if assign_match:
            lhs = _strip_quotes(assign_match.group(1))
            op = assign_match.group(2)
            rhs = assign_match.group(3).strip().rstrip(";")
            # Ignore `=` when line starts with a keyword like `if`/`for`.
            if not (op == "=" and lhs in _KEYWORDS):
                is_lit = _is_literal_r_value(rhs)
                rec = RAssignment(
                    name=lhs,
                    operator=op,
                    raw_value=rhs[:400],
                    is_literal=is_lit,
                    line_number=line_no,
                    locator=locator,
                    evidence_state="declared",
                )
                assignments.append(rec)

                # Capture multi-line character vectors of package names (e.g. `needed <- c(...)`).
                if op in {"<-", "<<-", "="} and re.search(r"\bc\s*\(", rhs):
                    low_lhs = lhs.lower()
                    if any(tok in low_lhs for tok in ("pkg", "package", "needed", "req", "deps")):
                        open_col = code_line.find("(")
                        vec_args, vec_end = _extract_balanced_call_args(
                            code_lines, line_idx, open_col
                        )
                        pkg_names = _extract_quoted_strings(vec_args)
                        if pkg_names:
                            pkg_list_vars[lhs] = pkg_names
                            for pkg in pkg_names:
                                key = (pkg, "listed_in_needed", line_no)
                                if key not in seen_pkg_entries:
                                    seen_pkg_entries.add(key)
                                    packages.append(
                                        RPackageRef(
                                            package_name=pkg,
                                            usage_kind="listed_in_needed",
                                            line_number=line_no,
                                            locator=f"{source_path}:L{line_no}-L{vec_end}",
                                        )
                                    )

                # Hardcoded local path detection on assignments.
                if _HARDCODED_PATH_RE.search(rhs):
                    hardcoded_paths.append(rec)
                    _add_security_finding(
                        methodology_findings,
                        seen_keys=seen_meth,
                        finding_id_prefix="meth",
                        severity="warning",
                        category="hardcoded_local_path",
                        title=f"Hard-coded local path assigned to {lhs}",
                        line_locator=locator,
                        snippet=raw_line.strip(),
                        explanation=(
                            f"Assignment `{lhs}` embeds a machine-specific local path, breaking "
                            "cross-machine reproducibility."
                        ),
                    )

                # Normalized ExtractedSetting (declared/referenced only, NEVER confirmed_consumed).
                val_str, val_kind = _value_kind_for_r(rhs)
                if "Sys.getenv" in rhs:
                    val_kind = "env_var"
                # Determine if assigned name appears again elsewhere in source.
                ref_count = len(re.findall(rf"\b{re.escape(lhs)}\b", joined_masked))
                ev_state = "referenced" if ref_count > 1 else "declared"
                extracted_settings.append(
                    ExtractedSetting(
                        key=lhs,
                        value=val_str,
                        raw_expression=None if val_kind == "literal" else rhs[:300],
                        value_kind=val_kind,
                        evidence_state=ev_state,  # type: ignore[arg-type]
                        file_path=source_path,
                        line_locator=locator,
                        source_sha256=sha,
                        parser_type="r_static",
                        extraction_method="r_lexical_static_v1",
                        confidence="high" if val_kind == "literal" else "medium",
                        category_hint=_infer_r_category(lhs, rhs),
                        limitations=[
                            "Lexical static R analysis only; runtime consumption is NOT proven."
                        ],
                    )
                )

        # Namespace references (`pkg::fn`).
        for ns_match in _NS_REF_RE.finditer(masked_line):
            pkg_name = ns_match.group(1)
            key = (pkg_name, "namespace", line_no)
            if key not in seen_pkg_entries:
                seen_pkg_entries.add(key)
                packages.append(
                    RPackageRef(
                        package_name=pkg_name,
                        usage_kind="namespace",
                        line_number=line_no,
                        locator=locator,
                    )
                )

        # Function call extraction.
        for call_match in _CALL_RE.finditer(masked_line):
            callee = call_match.group(1)
            base_callee = callee.split("::")[-1]
            if base_callee in _KEYWORDS:
                continue
            open_col = call_match.end() - 1
            raw_args, end_line = _extract_balanced_call_args(code_lines, line_idx, open_col)
            call_loc = (
                f"{source_path}:L{line_no}"
                if end_line == line_no
                else f"{source_path}:L{line_no}-L{end_line}"
            )
            call_rec = RFunctionCall(
                callee=callee,
                raw_args=raw_args[:400],
                line_number=line_no,
                locator=call_loc,
            )
            calls.append(call_rec)

            # Package loading / installation.
            if base_callee in {"library", "require"}:
                first_arg = raw_args.split(",")[0].strip()
                pkg_tok = _strip_quotes(first_arg.replace("package=", "").strip())
                pkg_tok = re.sub(r"[^A-Za-z0-9.]", "", pkg_tok)
                if pkg_tok:
                    kind = "library" if base_callee == "library" else "require"
                    key = (pkg_tok, kind, line_no)
                    if key not in seen_pkg_entries:
                        seen_pkg_entries.add(key)
                        packages.append(
                            RPackageRef(
                                package_name=pkg_tok,
                                usage_kind=kind,  # type: ignore[arg-type]
                                line_number=line_no,
                                locator=call_loc,
                            )
                        )
            elif callee in _INSTALL_CALLEES or base_callee == "install.packages":
                install_calls.append(call_rec)
                quoted_pkgs = _extract_quoted_strings(raw_args)
                for pkg_tok in quoted_pkgs:
                    key = (pkg_tok, "install_packages", line_no)
                    if key not in seen_pkg_entries:
                        seen_pkg_entries.add(key)
                        packages.append(
                            RPackageRef(
                                package_name=pkg_tok,
                                usage_kind="install_packages",
                                line_number=line_no,
                                locator=call_loc,
                            )
                        )
                _add_security_finding(
                    methodology_findings,
                    seen_keys=seen_meth,
                    finding_id_prefix="meth",
                    severity="warning",
                    category="auto_package_install",
                    title=f"Automatic package installation call: {callee}()",
                    line_locator=call_loc,
                    snippet=raw_line.strip(),
                    explanation=(
                        f"Script calls `{callee}()` directly, which mutates the R library, "
                        "performs unpinned network downloads, and breaks reproducibility."
                    ),
                )

            # Categorize call sites.
            if base_callee in _DATASET_LOADER_CALLEES:
                dataset_loaders.append(call_rec)
                symbols.append(
                    CodeSymbolRecord(
                        name=callee,
                        kind="dataset_ref",
                        file_path=source_path,
                        line_start=line_no,
                        line_end=end_line,
                        locator=call_loc,
                        source_sha256=sha,
                        detail=raw_args[:160],
                        evidence_state="referenced",
                    )
                )
            if base_callee in _PREPROCESSING_CALLEES:
                preprocessing_ops.append(call_rec)
                symbols.append(
                    CodeSymbolRecord(
                        name=callee,
                        kind="preprocessing_ref",
                        file_path=source_path,
                        line_start=line_no,
                        line_end=end_line,
                        locator=call_loc,
                        source_sha256=sha,
                        detail=raw_args[:160],
                        evidence_state="referenced",
                    )
                )
            if base_callee in _MODEL_CALLEES:
                model_calls.append(call_rec)
                symbols.append(
                    CodeSymbolRecord(
                        name=callee,
                        kind="model_ref",
                        file_path=source_path,
                        line_start=line_no,
                        line_end=end_line,
                        locator=call_loc,
                        source_sha256=sha,
                        detail=raw_args[:160],
                        evidence_state="referenced",
                    )
                )
            if base_callee in _CV_CALLEES:
                cv_calls.append(call_rec)
                if base_callee == "cv.glmnet" and not re.search(r"\bfoldid\s*=", raw_args):
                    cv_glmnet_no_foldid.append(call_rec)
                    _add_security_finding(
                        methodology_findings,
                        seen_keys=seen_meth,
                        finding_id_prefix="meth",
                        severity="warning",
                        category="missing_shared_foldid",
                        title="cv.glmnet() called without explicit foldid",
                        line_locator=call_loc,
                        snippet=raw_line.strip(),
                        explanation=(
                            "`cv.glmnet()` omits an explicit `foldid` argument, causing "
                            "unstratified random folds that may not be shared across competing "
                            "alpha values."
                        ),
                    )
            if base_callee in _SEED_CALLEES:
                seed_calls.append(call_rec)
                seed_call_sites.append(call_rec)
                seed_val = raw_args.split(",")[0].strip() or None
                seed_str, seed_kind = _value_kind_for_r(seed_val or "")
                extracted_settings.append(
                    ExtractedSetting(
                        key=callee,
                        value=seed_str,
                        raw_expression=None if seed_kind == "literal" else raw_args[:160],
                        value_kind=seed_kind,
                        evidence_state="referenced",
                        file_path=source_path,
                        line_locator=call_loc,
                        source_sha256=sha,
                        parser_type="r_static",
                        extraction_method="r_lexical_static_v1",
                        confidence="high" if seed_kind == "literal" else "medium",
                        category_hint="seed",
                        limitations=[
                            "Lexical static call detection only; downstream RNG state unverified."
                        ],
                    )
                )
                symbols.append(
                    CodeSymbolRecord(
                        name=callee,
                        kind="seed_ref",
                        file_path=source_path,
                        line_start=line_no,
                        line_end=end_line,
                        locator=call_loc,
                        source_sha256=sha,
                        detail=raw_args[:120],
                        evidence_state="referenced",
                    )
                )
            if base_callee in _METRIC_CALLEES or "youden" in base_callee.lower():
                metric_refs.append(call_rec)
            if base_callee in _OUTPUT_CALLEES:
                output_artifacts.append(call_rec)
            if callee in _ENV_CALLEES or base_callee in _ENV_CALLEES:
                env_var_refs.append(call_rec)
            if callee in _NETWORK_CALLEES or base_callee in {"download.file", "url"}:
                network_calls.append(call_rec)

            # Security risk detection (strictly static — never executed).
            sec_entry = _SECURITY_CALLEES.get(callee) or _SECURITY_CALLEES.get(base_callee)
            if sec_entry:
                sev, desc = sec_entry
                _add_security_finding(
                    security_risks,
                    seen_keys=seen_sec,
                    finding_id_prefix="sec",
                    severity=sev,
                    category="security_risk_call",
                    title=f"Static risk detected: {callee}()",
                    line_locator=call_loc,
                    snippet=raw_line.strip(),
                    explanation=f"{desc}. Observed statically; NOT executed.",
                )

            # Specific methodology check: Youden threshold selection using y_test.
            if (
                ("youden" in base_callee.lower() or base_callee == "coords")
                and _YOUDEN_TEST_RE.search(raw_args)
                and not in_youden_func
            ):
                _add_security_finding(
                    methodology_findings,
                    seen_keys=seen_meth,
                    finding_id_prefix="meth",
                    severity="critical",
                    category="test_set_threshold_leakage",
                    title="Test-set Youden threshold leakage detected",
                    line_locator=call_loc,
                    snippet=raw_line.strip(),
                    explanation=(
                        f"Threshold-selection call `{callee}()` references test-set labels "
                        f"(`{raw_args[:120]}`), risking optimistic bias in threshold metrics."
                    ),
                )

        # URL detection in string literals (comments already stripped).
        if _URL_RE.search(code_line):
            network_calls.append(
                RFunctionCall(
                    callee="url_literal",
                    raw_args=_URL_RE.search(code_line).group(0)[:200],  # type: ignore[union-attr]
                    line_number=line_no,
                    locator=locator,
                )
            )

        # Stability threshold boundary detection (`>=` vs `>`).
        if _STABILITY_GE_RE.search(code_line):
            _add_security_finding(
                methodology_findings,
                seen_keys=seen_meth,
                finding_id_prefix="meth",
                severity="info",
                category="stability_threshold_boundary",
                title="Inclusive stability threshold comparison ('>=')",
                line_locator=locator,
                snippet=raw_line.strip(),
                explanation=(
                    "Code uses an inclusive `>=` comparison for the stability threshold. "
                    "Reconcile against the paper wording (e.g. 'exceeds' implies strict `>`)."
                ),
            )
        elif _STABILITY_GT_RE.search(code_line):
            _add_security_finding(
                methodology_findings,
                seen_keys=seen_meth,
                finding_id_prefix="meth",
                severity="info",
                category="stability_threshold_boundary",
                title="Strict stability threshold comparison ('>')",
                line_locator=locator,
                snippet=raw_line.strip(),
                explanation="Code uses a strict `>` comparison for the stability threshold.",
            )

    # Summarize seed choices for audit reconciliation.
    if seed_call_sites:
        unique_seeds = sorted({c.raw_args for c in seed_call_sites})
        first = seed_call_sites[0]
        _add_security_finding(
            methodology_findings,
            seen_keys=seen_meth,
            finding_id_prefix="meth",
            severity="info",
            category="random_seed_setting",
            title=f"Explicit random seed call(s) detected: {', '.join(unique_seeds)}",
            line_locator=first.locator,
            snippet=f"set.seed({first.raw_args}) across {len(seed_call_sites)} location(s)",
            explanation=(
                "Verify whether the paper documents these exact seed values and call counts."
            ),
        )

    # Flag unpinned package versions whenever packages are declared without version pins.
    if packages:
        _add_security_finding(
            methodology_findings,
            seen_keys=seen_meth,
            finding_id_prefix="meth",
            severity="warning",
            category="unpinned_package_versions",
            title="R package versions are unpinned in source script",
            line_locator=packages[0].locator,
            snippet=", ".join(sorted({p.package_name for p in packages}))[:200],
            explanation=(
                "No lockfile or package version constraints are encoded in the R script; "
                "versions remain unresolved until verified from a real lockfile or sessionInfo()."
            ),
        )

    if len(cv_glmnet_no_foldid) > 1:
        warnings.append(
            f"Detected {len(cv_glmnet_no_foldid)} cv.glmnet() calls without explicit foldid."
        )
    if scan_errors:
        warnings.append(
            f"Static lexical scan reported {len(scan_errors)} syntax/delimiter issue(s)."
        )

    limitations = [
        "Uses pure-Python lexical/structural scanner (r_lexical_static_v1), NOT full R grammar "
        "equivalence or native base::parse().",
        "Does not evaluate R expressions, macros, S3/S4 dispatch, or non-standard evaluation.",
        "evidence_state is limited to 'declared' or 'referenced'; runtime consumption "
        "('confirmed_consumed') is never inferred from static lexical inspection.",
        "No R code, package installers, or shell commands were executed.",
    ]

    return RStaticAnalysisReport(
        source_path=source_path,
        source_sha256=sha,
        size_bytes=byte_size,
        line_count=len(raw_lines),
        parser_mode="r_lexical_static_v1",
        is_complete=not scan_errors,
        errors=scan_errors,
        warnings=warnings,
        functions=functions,
        assignments=assignments,
        calls=calls,
        packages=packages,
        dataset_loaders=dataset_loaders,
        preprocessing_ops=preprocessing_ops,
        model_calls=model_calls,
        cv_calls=cv_calls,
        seed_calls=seed_calls,
        metric_refs=metric_refs,
        output_artifacts=output_artifacts,
        hardcoded_paths=hardcoded_paths,
        env_var_refs=env_var_refs,
        install_calls=install_calls,
        network_calls=network_calls,
        security_risks=security_risks,
        methodology_findings=methodology_findings,
        extracted_settings=extracted_settings,
        symbols=symbols,
        limitations=limitations,
    )


def analyze_r_file(
    path: Path,
    *,
    relative_path: str | None = None,
    max_bytes: int = DEFAULT_MAX_R_BYTES,
) -> RStaticAnalysisReport:
    """Safely read and statically analyze one R file on disk (single-read, strict UTF-8)."""
    if path.is_symlink():
        raise ValueError(f"Refusing to follow symlink for R static analysis: {path}")
    if not path.is_file():
        raise FileNotFoundError(f"R source file does not exist: {path}")
    stat_size = path.stat().st_size
    if stat_size > max_bytes:
        raise ValueError(
            f"R source file exceeds max_bytes limit ({stat_size} > {max_bytes}): {path}"
        )
    raw = path.read_bytes()
    if len(raw) > max_bytes:
        raise ValueError(
            f"R source file grew beyond max_bytes limit ({len(raw)} > {max_bytes}): {path}"
        )
    sha = sha256_bytes(raw)
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise ValueError(
            f"R source file {path.name} (sha256={sha[:12]}...) contains invalid UTF-8 bytes "
            f"at offset {exc.start}: {exc.reason}. Refusing to silently replace bytes."
        ) from exc
    return analyze_r_source(
        text,
        source_path=relative_path or path.name,
        source_sha256=sha,
        size_bytes=len(raw),
    )


def build_r_dependency_manifest(
    report: RStaticAnalysisReport,
    *,
    verified_versions: dict[str, str] | None = None,
    version_source: str = "lockfile",
    has_verified_lockfile: bool = False,
) -> RDependencyManifest:
    """Build an honest RDependencyManifest without guessing unverified package versions."""
    by_pkg: dict[str, list[str]] = {}
    install_required: dict[str, bool] = {}
    for ref in report.packages:
        if not ref.package_name:
            continue
        by_pkg.setdefault(ref.package_name, [])
        if ref.locator not in by_pkg[ref.package_name]:
            by_pkg[ref.package_name].append(ref.locator)
        if ref.usage_kind == "install_packages":
            install_required[ref.package_name] = True

    deps: list[RPackageDependency] = []
    unresolved: list[str] = []
    for pkg_name in sorted(by_pkg):
        resolved = verified_versions.get(pkg_name) if verified_versions else None
        if resolved is None:
            unresolved.append(pkg_name)
        src_kind = version_source if resolved is not None else "unresolved"
        deps.append(
            RPackageDependency(
                name=pkg_name,
                resolved_version=resolved,
                version_source=src_kind,  # type: ignore[arg-type]
                source_repository="CRAN",
                usage_locators=by_pkg[pkg_name],
                install_required=install_required.get(pkg_name),
                notes=(
                    ""
                    if resolved is not None
                    else "Version unresolved: no verified lockfile or sessionInfo() provided."
                ),
            )
        )

    warnings: list[str] = []
    if unresolved:
        warnings.append(
            f"{len(unresolved)} R package(s) lack verified version pins; no renv.lock fabricated."
        )
    if report.install_calls:
        warnings.append(
            "Source script contains install.packages() calls; remove or isolate before execution."
        )

    return RDependencyManifest(
        source_script=report.source_path,
        source_sha256=report.source_sha256,
        packages=deps,
        unresolved_packages=unresolved,
        has_verified_lockfile=has_verified_lockfile,
        warnings=warnings,
    )


def _detect_local_r_version() -> str | None:
    """Safely check local ``Rscript --version`` only (never executes repo code)."""
    rscript = shutil.which("Rscript")
    if not rscript:
        return None
    try:
        proc = subprocess.run(  # noqa: S603
            [rscript, "--version"],
            capture_output=True,
            text=True,
            timeout=5,
            shell=False,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    combined = f"{proc.stdout}\n{proc.stderr}".strip()
    match = re.search(r"\bversion\s+(\d+\.\d+\.\d+)", combined)
    return match.group(1) if match else (combined.splitlines()[0] if combined else None)


def build_r_runtime_spec(
    report: RStaticAnalysisReport,
    *,
    desired_r_version: str | None = None,
    desired_version_source: str = "",
    verified_versions: dict[str, str] | None = None,
    has_verified_lockfile: bool = False,
    detect_local_r: bool = True,
) -> RRuntimeSpec:
    """Build a reusable RRuntimeSpec comparing required vs locally detected R runtime."""
    manifest = build_r_dependency_manifest(
        report,
        verified_versions=verified_versions,
        has_verified_lockfile=has_verified_lockfile,
    )
    detected = _detect_local_r_version() if detect_local_r else None
    env_vars = sorted({c.raw_args for c in report.env_var_refs if c.raw_args})
    missing_deps: list[str] = []
    blockers: list[str] = []

    if detected is None:
        missing_deps.append("R / Rscript runtime")
        blockers.append("R / Rscript is not installed or unavailable on PATH.")
    elif desired_r_version and not detected.startswith(desired_r_version.rsplit(".", 1)[0]):
        blockers.append(
            f"Detected R version {detected} differs from desired R version {desired_r_version}."
        )

    if manifest.unresolved_packages:
        blockers.append(
            f"{len(manifest.unresolved_packages)} R package versions remain unresolved."
        )
    if report.hardcoded_paths:
        blockers.append("Hard-coded local path(s) detected in R script require isolation/override.")
    if report.install_calls:
        blockers.append("Automatic install.packages() calls must be disabled before execution.")

    prerequisites = [
        "Isolated execution environment (no host library mutation).",
        "Human approval before executing any third-party R script.",
    ]
    if desired_r_version:
        prerequisites.append(f"R version matching {desired_r_version} (paper-reported).")

    return RRuntimeSpec(
        desired_r_version=desired_r_version,
        desired_version_source=desired_version_source,
        detected_r_version=detected,
        operating_system=platform.system(),
        architecture=platform.machine(),
        dependency_manifest=manifest,
        environment_variables=env_vars,
        execution_prerequisites=prerequisites,
        missing_dependencies=missing_deps,
        blockers=blockers,
        ready_for_execution=False,
    )
