"""Safe, static-only parsers for Python AST, JSON, TOML, YAML, INI/CFG, and notebooks.

Security guarantees:
- NEVER imports, executes, evaluates, or installs code from untrusted repositories.
- Uses ``ast.parse`` and ``ast.literal_eval`` only (never ``eval`` or ``exec``).
- Uses ``yaml.safe_load`` only (never unsafe YAML constructors).
- Uses ``configparser.ConfigParser(interpolation=None)`` to prevent expansion tricks.
- Treats Jupyter notebooks as inert JSON text cells only.
"""

from __future__ import annotations

import ast
import configparser
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from scientist_bot.schemas.common import ScientificCategory
from scientist_bot.schemas.repository import (
    CodeSymbolRecord,
    DependencyDeclaration,
    ExtractedSetting,
    ValueKind,
)

_DEP_SPLIT_RE = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)\s*(.*)$")

_CATEGORY_KEYWORDS: tuple[tuple[ScientificCategory, tuple[str, ...]], ...] = (
    ("seed", ("seed", "random_state", "rng")),
    ("dataset", ("dataset", "data_dir", "data_path", "split", "train_file", "eval_file")),
    ("preprocessing", ("normalize", "preprocess", "transform", "augment", "tokenizer")),
    ("model", ("model", "arch", "backbone", "hidden_size", "layers", "dropout")),
    ("checkpoint", ("checkpoint", "ckpt", "weights", "pretrained")),
    ("optimization", ("lr", "learning_rate", "optimizer", "weight_decay", "momentum", "beta")),
    ("training", ("batch_size", "epochs", "num_epochs", "max_steps", "warmup")),
    ("inference", ("temperature", "top_p", "beam", "max_new_tokens", "inference")),
    ("metric", ("metric", "rmse", "mae", "accuracy", "f1", "auroc", "r2", "loss")),
    ("sample_count", ("n_samples", "sample_count", "num_samples")),
    ("threshold", ("threshold", "tolerance", "alpha", "p_value")),
    ("aggregation", ("cv", "k_fold", "cross_val", "aggregation")),
)


class OptionalDependencyError(RuntimeError):
    """Raised when an optional parser package (e.g., PyYAML or tomli) is not installed."""


class ConfigParseError(ValueError):
    """Raised when a configuration or source file cannot be safely parsed."""


@dataclass
class FileParseOutput:
    """Structured static findings extracted from a single file."""

    settings: list[ExtractedSetting] = field(default_factory=list)
    symbols: list[CodeSymbolRecord] = field(default_factory=list)
    dependencies: list[DependencyDeclaration] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def infer_scientific_category(name: str) -> ScientificCategory:
    """Heuristically map a parameter or symbol name to an extensible category."""
    lowered = name.lower().lstrip("-").replace("-", "_")
    for category, tokens in _CATEGORY_KEYWORDS:
        if any(tok == lowered or tok in lowered for tok in tokens):
            return category
    return "other"


def _normalize_key(name: str) -> str:
    return name.strip().lstrip("-").replace("-", "_").lower()


def _safe_eval_ast(node: ast.AST) -> tuple[str | None, ValueKind, str | None]:
    """Classify an AST value expression safely without executing code."""
    try:
        literal = ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        source = ast.unparse(node) if hasattr(ast, "unparse") else "<expression>"
        if _is_env_lookup(node):
            return None, "env_var", source
        return None, "computed_expression", source
    return (str(literal) if literal is not None else "None"), "literal", None


def _is_env_lookup(node: ast.AST) -> bool:
    if isinstance(node, ast.Call):
        func = node.func
        if isinstance(func, ast.Attribute):
            if func.attr in {"get", "getenv"}:
                owner = ast.unparse(func.value) if hasattr(ast, "unparse") else ""
                if "environ" in owner or owner == "os":
                    return True
        elif isinstance(func, ast.Name) and func.id == "getenv":
            return True
    if isinstance(node, ast.Subscript):
        owner = ast.unparse(node.value) if hasattr(ast, "unparse") else ""
        if "environ" in owner:
            return True
    return False


def _collect_referenced_names(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            names.add(_normalize_key(node.id))
        elif isinstance(node, ast.Attribute):
            names.add(_normalize_key(node.attr))
    return names


def _classify_function_kinds(name: str, rel_path: str) -> list[str]:
    lowered = name.lower()
    kinds: list[str] = []
    if any(tok in lowered for tok in ("load_data", "dataset", "dataloader", "read_csv")):
        kinds.append("dataset_ref")
    if any(tok in lowered for tok in ("preprocess", "normalize", "transform", "augment")):
        kinds.append("preprocessing_ref")
    if any(tok in lowered for tok in ("build_model", "create_model", "model")):
        kinds.append("model_ref")
    if any(tok in lowered for tok in ("train", "fit")):
        kinds.append("training_fn")
    if any(tok in lowered for tok in ("predict", "infer", "generate", "eval_step")):
        kinds.append("inference_fn")
    if any(tok in lowered for tok in ("metric", "rmse", "mae", "accuracy", "f1", "score", "eval")):
        kinds.append("metric_def")
    if any(tok in lowered for tok in ("checkpoint", "save_weights", "load_weights")):
        kinds.append("checkpoint_ref")
    if lowered == "main" or ("train" in rel_path.lower() and lowered == "run"):
        kinds.append("entrypoint")
    return kinds


def parse_python_ast(
    source_text: str,
    rel_path: str,
    file_sha: str,
    *,
    line_offset: int = 0,
    parser_type: str = "python_ast",
) -> FileParseOutput:
    """Statically inspect Python source text using ``ast.parse`` (zero code execution)."""
    output = FileParseOutput()
    try:
        tree = ast.parse(source_text, filename=rel_path)
    except SyntaxError as exc:
        raise ConfigParseError(
            f"Python syntax error in {rel_path}:{exc.lineno}: {exc.msg}"
        ) from exc

    referenced_names = _collect_referenced_names(tree)

    for node in tree.body:
        # Module-level constants / assignments.
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    val, kind, raw_expr = _safe_eval_ast(node.value)
                    cat = infer_scientific_category(target.id)
                    if target.id.isupper() or cat != "other":
                        lineno = node.lineno + line_offset
                        state = (
                            "referenced"
                            if _normalize_key(target.id) in referenced_names
                            and sum(
                                1
                                for n in ast.walk(tree)
                                if isinstance(n, ast.Name)
                                and n.id == target.id
                                and isinstance(n.ctx, ast.Load)
                            )
                            > 0
                            else "declared"
                        )
                        output.settings.append(
                            ExtractedSetting(
                                key=_normalize_key(target.id),
                                value=val,
                                raw_expression=raw_expr,
                                value_kind=kind,
                                evidence_state=state,
                                file_path=rel_path,
                                line_locator=f"{rel_path}:L{lineno}",
                                source_sha256=file_sha,
                                parser_type=parser_type,  # type: ignore[arg-type]
                                extraction_method="ast_module_assignment",
                                confidence="high" if kind == "literal" else "low",
                                category_hint=cat,
                                limitations=(
                                    []
                                    if kind == "literal"
                                    else ["Value is not a static literal; cannot evaluate safely."]
                                ),
                            )
                        )
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value:
            val, kind, raw_expr = _safe_eval_ast(node.value)
            cat = infer_scientific_category(node.target.id)
            if node.target.id.isupper() or cat != "other":
                lineno = node.lineno + line_offset
                output.settings.append(
                    ExtractedSetting(
                        key=_normalize_key(node.target.id),
                        value=val,
                        raw_expression=raw_expr,
                        value_kind=kind,
                        evidence_state="declared",
                        file_path=rel_path,
                        line_locator=f"{rel_path}:L{lineno}",
                        source_sha256=file_sha,
                        parser_type=parser_type,  # type: ignore[arg-type]
                        extraction_method="ast_annotated_assignment",
                        confidence="high" if kind == "literal" else "low",
                        category_hint=cat,
                        limitations=(
                            []
                            if kind == "literal"
                            else ["Value is not a static literal; cannot evaluate safely."]
                        ),
                    )
                )
        elif (
            isinstance(node, ast.If)
            and isinstance(node.test, ast.Compare)
            and isinstance(node.test.left, ast.Name)
            and node.test.left.id == "__name__"
            and len(node.test.comparators) == 1
            and isinstance(node.test.comparators[0], ast.Constant)
            and node.test.comparators[0].value == "__main__"
        ):
            # Detect `if __name__ == "__main__":`
            lineno = node.lineno + line_offset
            end_lineno = (node.end_lineno or node.lineno) + line_offset
            output.symbols.append(
                CodeSymbolRecord(
                    name="__main__",
                    kind="entrypoint",
                    file_path=rel_path,
                    line_start=lineno,
                    line_end=end_lineno,
                    locator=f"{rel_path}:L{lineno}",
                    source_sha256=file_sha,
                    detail="Script main guard detected statically.",
                )
            )

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            lineno = node.lineno + line_offset
            end_lineno = (node.end_lineno or node.lineno) + line_offset
            output.symbols.append(
                CodeSymbolRecord(
                    name=node.name,
                    kind="function",
                    file_path=rel_path,
                    line_start=lineno,
                    line_end=end_lineno,
                    locator=f"{rel_path}:L{lineno}",
                    source_sha256=file_sha,
                )
            )
            for specialized in _classify_function_kinds(node.name, rel_path):
                output.symbols.append(
                    CodeSymbolRecord(
                        name=node.name,
                        kind=specialized,  # type: ignore[arg-type]
                        file_path=rel_path,
                        line_start=lineno,
                        line_end=end_lineno,
                        locator=f"{rel_path}:L{lineno}",
                        source_sha256=file_sha,
                        detail=f"Classified from function name {node.name!r}.",
                    )
                )
        elif isinstance(node, ast.ClassDef):
            lineno = node.lineno + line_offset
            end_lineno = (node.end_lineno or node.lineno) + line_offset
            output.symbols.append(
                CodeSymbolRecord(
                    name=node.name,
                    kind="class",
                    file_path=rel_path,
                    line_start=lineno,
                    line_end=end_lineno,
                    locator=f"{rel_path}:L{lineno}",
                    source_sha256=file_sha,
                )
            )
            if any(tok in node.name.lower() for tok in ("model", "net", "classifier", "regressor")):
                output.symbols.append(
                    CodeSymbolRecord(
                        name=node.name,
                        kind="model_ref",
                        file_path=rel_path,
                        line_start=lineno,
                        line_end=end_lineno,
                        locator=f"{rel_path}:L{lineno}",
                        source_sha256=file_sha,
                        detail=f"Model class candidate {node.name!r}.",
                    )
                )
        elif isinstance(node, ast.Call):
            func = node.func
            lineno = node.lineno + line_offset
            # argparse add_argument(...)
            if isinstance(func, ast.Attribute) and func.attr == "add_argument":
                flags = [
                    arg.value
                    for arg in node.args
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                ]
                if not flags:
                    continue
                canonical = max(flags, key=len)
                key = _normalize_key(canonical)
                default_val: str | None = None
                default_kind: ValueKind = "unresolved"
                raw_expr: str | None = None
                choices_note: list[str] = []
                for kw in node.keywords:
                    if kw.arg == "default":
                        default_val, default_kind, raw_expr = _safe_eval_ast(kw.value)
                    elif kw.arg == "choices":
                        c_val, c_kind, _ = _safe_eval_ast(kw.value)
                        if c_kind == "literal" and c_val:
                            choices_note.append(f"choices={c_val}")
                state = "referenced" if key in referenced_names else "declared"
                limitations = list(choices_note)
                if default_kind != "literal":
                    limitations.append(
                        f"argparse default is {default_kind}; static analysis cannot prove "
                        "runtime value."
                    )
                output.settings.append(
                    ExtractedSetting(
                        key=key,
                        value=default_val,
                        raw_expression=raw_expr,
                        value_kind=default_kind,
                        evidence_state=state,
                        file_path=rel_path,
                        line_locator=f"{rel_path}:L{lineno}",
                        source_sha256=file_sha,
                        parser_type=parser_type,  # type: ignore[arg-type]
                        extraction_method="ast_argparse_add_argument",
                        confidence="high" if default_kind == "literal" else "low",
                        category_hint=infer_scientific_category(key),
                        limitations=limitations,
                    )
                )
                output.symbols.append(
                    CodeSymbolRecord(
                        name=canonical,
                        kind="argparse_arg",
                        file_path=rel_path,
                        line_start=lineno,
                        line_end=lineno,
                        locator=f"{rel_path}:L{lineno}",
                        source_sha256=file_sha,
                        detail=f"flags={flags} default={default_val!r} ({default_kind})",
                        evidence_state=state,
                    )
                )
            # Config-loading calls
            elif isinstance(func, ast.Attribute) and func.attr in {
                "safe_load",
                "load",
                "loads",
                "read",
            }:
                owner = ast.unparse(func.value) if hasattr(ast, "unparse") else ""
                if any(tok in owner.lower() for tok in ("yaml", "json", "toml", "config")):
                    output.symbols.append(
                        CodeSymbolRecord(
                            name=f"{owner}.{func.attr}",
                            kind="config_call",
                            file_path=rel_path,
                            line_start=lineno,
                            line_end=lineno,
                            locator=f"{rel_path}:L{lineno}",
                            source_sha256=file_sha,
                            detail="Static configuration loading call site.",
                        )
                    )
    return output


def _flatten_mapping(
    obj: Any,
    *,
    prefix: str,
    rel_path: str,
    file_sha: str,
    parser_type: str,
    extraction_method: str,
    output: FileParseOutput,
) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            key_str = f"{prefix}.{k}" if prefix else str(k)
            _flatten_mapping(
                v,
                prefix=key_str,
                rel_path=rel_path,
                file_sha=file_sha,
                parser_type=parser_type,
                extraction_method=extraction_method,
                output=output,
            )
    elif isinstance(obj, list):
        val = json.dumps(obj, ensure_ascii=True)
        leaf = prefix.split(".")[-1]
        output.settings.append(
            ExtractedSetting(
                key=_normalize_key(leaf),
                value=val,
                value_kind="literal",
                evidence_state="declared",
                file_path=rel_path,
                line_locator=f"{rel_path}:$.{prefix}",
                source_sha256=file_sha,
                parser_type=parser_type,  # type: ignore[arg-type]
                extraction_method=extraction_method,
                confidence="high",
                category_hint=infer_scientific_category(prefix),
            )
        )
    else:
        val_str = str(obj) if obj is not None else "None"
        kind: ValueKind = "literal"
        if isinstance(obj, str) and (obj.startswith("${") or obj.startswith("$")):
            kind = "env_var"
        leaf = prefix.split(".")[-1]
        output.settings.append(
            ExtractedSetting(
                key=_normalize_key(leaf),
                value=None if kind == "env_var" else val_str,
                raw_expression=val_str if kind == "env_var" else None,
                value_kind=kind,
                evidence_state="declared",
                file_path=rel_path,
                line_locator=f"{rel_path}:$.{prefix}",
                source_sha256=file_sha,
                parser_type=parser_type,  # type: ignore[arg-type]
                extraction_method=extraction_method,
                confidence="high" if kind == "literal" else "low",
                category_hint=infer_scientific_category(prefix),
                limitations=(
                    ["Environment-variable reference cannot be resolved statically."]
                    if kind == "env_var"
                    else []
                ),
            )
        )


def _parse_dep_string(
    raw: str, source_file: str, locator: str, file_sha: str
) -> DependencyDeclaration | None:
    cleaned = raw.strip()
    if not cleaned:
        return None
    match = _DEP_SPLIT_RE.match(cleaned)
    if not match:
        return None
    return DependencyDeclaration(
        name=match.group(1),
        specifier=match.group(2).strip(),
        source_file=source_file,
        line_locator=locator,
        source_sha256=file_sha,
    )


def parse_json_config(text: str, rel_path: str, file_sha: str) -> FileParseOutput:
    """Safely parse a JSON config file into flat key/locator records."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ConfigParseError(f"Invalid JSON in {rel_path}: {exc}") from exc
    output = FileParseOutput()
    if isinstance(data, dict):
        _flatten_mapping(
            data,
            prefix="",
            rel_path=rel_path,
            file_sha=file_sha,
            parser_type="json",
            extraction_method="json_safe_parse",
            output=output,
        )
    else:
        output.warnings.append(f"Top-level JSON value in {rel_path} is not an object.")
    return output


def parse_toml_config(text: str, rel_path: str, file_sha: str) -> FileParseOutput:
    """Safely parse TOML using stdlib ``tomllib`` (or optional ``tomli`` on Python <3.11)."""
    try:
        import tomllib  # type: ignore[import-not-found]
    except ImportError:
        try:
            import tomli as tomllib  # type: ignore[import-not-found,no-redef]
        except ImportError as exc:
            raise OptionalDependencyError(
                "TOML parsing requires Python 3.11+ (stdlib tomllib) or optional 'tomli'."
            ) from exc

    try:
        data = tomllib.loads(text)
    except Exception as exc:
        raise ConfigParseError(f"Invalid TOML in {rel_path}: {exc}") from exc

    output = FileParseOutput()
    _flatten_mapping(
        data,
        prefix="",
        rel_path=rel_path,
        file_sha=file_sha,
        parser_type="toml",
        extraction_method="toml_safe_parse",
        output=output,
    )

    project = data.get("project")
    if isinstance(project, dict):
        scripts = project.get("scripts")
        if isinstance(scripts, dict):
            for name, target in scripts.items():
                output.symbols.append(
                    CodeSymbolRecord(
                        name=str(name),
                        kind="entrypoint",
                        file_path=rel_path,
                        line_start=1,
                        line_end=1,
                        locator=f"{rel_path}:$.project.scripts.{name}",
                        source_sha256=file_sha,
                        detail=str(target),
                    )
                )
        deps = project.get("dependencies")
        if isinstance(deps, list):
            for idx, dep in enumerate(deps):
                if isinstance(dep, str):
                    parsed = _parse_dep_string(
                        dep, rel_path, f"{rel_path}:$.project.dependencies[{idx}]", file_sha
                    )
                    if parsed:
                        output.dependencies.append(parsed)
    return output


def parse_yaml_config(text: str, rel_path: str, file_sha: str) -> FileParseOutput:
    """Safely parse YAML using ``yaml.safe_load`` ONLY (never unsafe constructors)."""
    try:
        import yaml  # type: ignore[import-not-found]
    except ImportError as exc:
        raise OptionalDependencyError(
            "Optional dependency 'PyYAML' is not installed. "
            "Install it with: python -m pip install -e '.[yaml]'"
        ) from exc

    try:
        data = yaml.safe_load(text)
    except Exception as exc:
        raise ConfigParseError(f"Invalid or unsafe YAML in {rel_path}: {exc}") from exc

    output = FileParseOutput()
    if data is None:
        return output
    if isinstance(data, dict):
        _flatten_mapping(
            data,
            prefix="",
            rel_path=rel_path,
            file_sha=file_sha,
            parser_type="yaml",
            extraction_method="yaml_safe_load",
            output=output,
        )
    else:
        output.warnings.append(f"Top-level YAML value in {rel_path} is not a mapping.")
    return output


def parse_ini_config(text: str, rel_path: str, file_sha: str) -> FileParseOutput:
    """Safely parse INI/CFG files with interpolation disabled."""
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(text)
    except configparser.Error as exc:
        raise ConfigParseError(f"Invalid INI/CFG in {rel_path}: {exc}") from exc

    output = FileParseOutput()
    for section in parser.sections():
        for option, value in parser.items(section):
            key = _normalize_key(option)
            kind: ValueKind = (
                "env_var" if value.startswith("${") or value.startswith("$") else "literal"
            )
            output.settings.append(
                ExtractedSetting(
                    key=key,
                    value=None if kind == "env_var" else value,
                    raw_expression=value if kind == "env_var" else None,
                    value_kind=kind,
                    evidence_state="declared",
                    file_path=rel_path,
                    line_locator=f"{rel_path}:[{section}].{option}",
                    source_sha256=file_sha,
                    parser_type="ini",
                    extraction_method="configparser_no_interpolation",
                    confidence="high" if kind == "literal" else "low",
                    category_hint=infer_scientific_category(option),
                )
            )
            if section == "options.entry_points" and option == "console_scripts":
                for line in value.splitlines():
                    entry = line.strip()
                    if "=" in entry:
                        name, target = entry.split("=", 1)
                        output.symbols.append(
                            CodeSymbolRecord(
                                name=name.strip(),
                                kind="entrypoint",
                                file_path=rel_path,
                                line_start=1,
                                line_end=1,
                                locator=f"{rel_path}:[{section}].{option}",
                                source_sha256=file_sha,
                                detail=target.strip(),
                            )
                        )
            if section == "options" and option == "install_requires":
                for line in value.splitlines():
                    parsed = _parse_dep_string(
                        line, rel_path, f"{rel_path}:[{section}].{option}", file_sha
                    )
                    if parsed:
                        output.dependencies.append(parsed)
    return output


def parse_notebook_inert(text: str, rel_path: str, file_sha: str) -> FileParseOutput:
    """Inspect Jupyter notebook code cells strictly as inert JSON text (never executed)."""
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ConfigParseError(f"Invalid notebook JSON in {rel_path}: {exc}") from exc

    output = FileParseOutput()
    cells = data.get("cells")
    if not isinstance(cells, list):
        output.warnings.append(f"Notebook {rel_path} has no 'cells' list.")
        return output

    for idx, cell in enumerate(cells):
        if not isinstance(cell, dict) or cell.get("cell_type") != "code":
            continue
        source = cell.get("source", [])
        src_text = "".join(source) if isinstance(source, list) else str(source)
        if not src_text.strip():
            continue
        try:
            cell_out = parse_python_ast(src_text, rel_path, file_sha, parser_type="notebook_json")
            output.settings.extend(cell_out.settings)
            output.symbols.extend(cell_out.symbols)
        except ConfigParseError:
            output.warnings.append(
                f"Skipped non-Python or magic-command code cell {idx} in {rel_path}."
            )
    return output


def parse_repository_file(path: Path, rel_path: str, file_sha: str) -> FileParseOutput:
    """Dispatch a single repository file to its safe static parser by suffix."""
    suffix = path.suffix.lower()
    text = path.read_text(encoding="utf-8", errors="replace")
    if suffix == ".py":
        return parse_python_ast(text, rel_path, file_sha)
    if suffix == ".json":
        return parse_json_config(text, rel_path, file_sha)
    if suffix == ".toml":
        return parse_toml_config(text, rel_path, file_sha)
    if suffix in {".yaml", ".yml"}:
        return parse_yaml_config(text, rel_path, file_sha)
    if suffix in {".ini", ".cfg"}:
        return parse_ini_config(text, rel_path, file_sha)
    if suffix == ".ipynb":
        return parse_notebook_inert(text, rel_path, file_sha)
    raise ConfigParseError(f"Unsupported configuration/source format: {suffix!r}")
