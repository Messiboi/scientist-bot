"""Tests for safe static Python AST, JSON, TOML, YAML, INI, and notebook parsers."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from scientist_bot.adapters.config_parsers import (
    ConfigParseError,
    OptionalDependencyError,
    parse_ini_config,
    parse_json_config,
    parse_notebook_inert,
    parse_python_ast,
    parse_repository_file,
    parse_toml_config,
    parse_yaml_config,
)

SHA = "a" * 64


def _yaml_available() -> bool:
    try:
        import yaml  # noqa: F401
    except ImportError:
        return False
    return True


def test_python_ast_extracts_constants_argparse_env_and_never_executes(tmp_path: Path) -> None:
    sentinel = tmp_path / "must_not_exist.txt"
    code = (
        f"open({str(sentinel)!r}, 'w').write('BAD')\n"
        "import argparse, os, json\n"
        "LEARNING_RATE = 0.001\n"
        "API_KEY_PATH = os.environ.get('KEY_PATH')\n"
        "DYNAMIC_WORKERS = os.cpu_count() * 2\n"
        "def compute_accuracy(y, p):\n"
        "    return 1.0\n"
        "def main():\n"
        "    p = argparse.ArgumentParser()\n"
        "    p.add_argument('--batch-size', type=int, default=32, choices=[16, 32])\n"
        "    args = p.parse_args()\n"
        "    cfg = json.load(open('c.json'))\n"
        "    return args.batch_size, LEARNING_RATE, cfg\n"
        "if __name__ == '__main__':\n"
        "    main()\n"
    )
    out = parse_python_ast(code, "train.py", SHA)
    assert not sentinel.exists()

    by_key = {s.key: s for s in out.settings}
    assert by_key["learning_rate"].value == "0.001"
    assert by_key["learning_rate"].value_kind == "literal"
    assert by_key["learning_rate"].evidence_state == "referenced"
    assert by_key["learning_rate"].line_locator == "train.py:L3"

    assert by_key["api_key_path"].value_kind == "env_var"
    assert by_key["api_key_path"].value is None
    assert by_key["dynamic_workers"].value_kind == "computed_expression"

    assert by_key["batch_size"].value == "32"
    assert by_key["batch_size"].evidence_state == "referenced"
    assert any("choices=[16, 32]" in note for note in by_key["batch_size"].limitations)

    kinds = {sym.kind for sym in out.symbols}
    assert "entrypoint" in kinds
    assert "metric_def" in kinds
    assert "argparse_arg" in kinds
    assert "config_call" in kinds


def test_json_toml_ini_parsers() -> None:
    j_out = parse_json_config('{"training": {"lr": 0.01, "data": "${DATA_DIR}"}}', "c.json", SHA)
    j_map = {s.key: s for s in j_out.settings}
    assert j_map["lr"].value == "0.01"
    assert j_map["lr"].line_locator == "c.json:$.training.lr"
    assert j_map["data"].value_kind == "env_var"

    t_out = parse_toml_config(
        '[project]\nname = "demo"\ndependencies = ["numpy>=1.26"]\n'
        '[project.scripts]\nrun = "demo:main"\n',
        "pyproject.toml",
        SHA,
    )
    assert any(d.name == "numpy" and d.specifier == ">=1.26" for d in t_out.dependencies)
    assert any(sym.kind == "entrypoint" and sym.name == "run" for sym in t_out.symbols)

    i_out = parse_ini_config(
        "[options]\ninstall_requires =\n    scipy>=1.11\n"
        "[options.entry_points]\nconsole_scripts =\n    cli = pkg:main\n"
        "[train]\nepochs = 10\n",
        "setup.cfg",
        SHA,
    )
    assert any(s.key == "epochs" and s.value == "10" for s in i_out.settings)
    assert any(d.name == "scipy" for d in i_out.dependencies)
    assert any(sym.kind == "entrypoint" and sym.name == "cli" for sym in i_out.symbols)


def test_yaml_missing_dependency_reports_cleanly(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "yaml", None)
    with pytest.raises(OptionalDependencyError, match="PyYAML"):
        parse_yaml_config("a: 1\n", "cfg.yaml", SHA)


def test_yaml_safe_load_and_unsafe_tag_rejection() -> None:
    if not _yaml_available():
        pytest.skip("optional PyYAML extra not installed")
    out = parse_yaml_config("training:\n  weight_decay: 0.01\n", "cfg.yaml", SHA)
    assert out.settings[0].key == "weight_decay"
    assert out.settings[0].value == "0.01"

    unsafe_yaml = "exploit: !!python/object/apply:os.system ['echo pwned']\n"
    with pytest.raises(ConfigParseError, match="Invalid or unsafe YAML"):
        parse_yaml_config(unsafe_yaml, "bad.yaml", SHA)


def test_notebook_parsed_as_inert_json(tmp_path: Path) -> None:
    sentinel = tmp_path / "nb_must_not_exist.txt"
    nb = {
        "cells": [
            {
                "cell_type": "code",
                "source": [
                    f"open({str(sentinel)!r}, 'w').write('BAD')\n",
                    "SEED = 7\n",
                ],
            }
        ]
    }
    out = parse_notebook_inert(json.dumps(nb), "exp.ipynb", SHA)
    assert not sentinel.exists()
    assert any(s.key == "seed" and s.value == "7" for s in out.settings)


def test_unsupported_format_rejected(tmp_path: Path) -> None:
    weird = tmp_path / "config.xml"
    weird.write_text("<x/>", encoding="utf-8")
    with pytest.raises(ConfigParseError, match="Unsupported"):
        parse_repository_file(weird, "config.xml", SHA)
