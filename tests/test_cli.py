"""Tests for the ``scientist`` CLI."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scientist_bot.cli import main


def test_cli_help(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc_info:
        main(["--help"])
    assert exc_info.value.code == 0
    out = capsys.readouterr().out
    assert "demo" in out
    assert "inspect-run" in out
    assert "validate" in out


def test_cli_demo_inspect_and_validate(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    rc_demo = main(["--runs-dir", str(tmp_path), "demo", "--run-id", "cli-demo-1", "--json"])
    assert rc_demo == 0
    demo_payload = json.loads(capsys.readouterr().out)
    assert demo_payload["is_synthetic"] is True
    assert demo_payload["verdict"] == "match"
    assert demo_payload["validation_valid"] is True

    rc_inspect = main(["--runs-dir", str(tmp_path), "inspect-run", "cli-demo-1", "--json"])
    assert rc_inspect == 0
    inspect_payload = json.loads(capsys.readouterr().out)
    assert inspect_payload["run_id"] == "cli-demo-1"
    assert inspect_payload["provenance_entry_count"] >= 10

    rc_validate = main(["--runs-dir", str(tmp_path), "validate", "cli-demo-1", "--json"])
    assert rc_validate == 0
    val_payload = json.loads(capsys.readouterr().out)
    assert val_payload["valid"] is True
    assert "provenance_complete" in val_payload["checks_passed"]


def test_cli_rejects_unsafe_run_id_and_missing_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    rc_bad = main(["--runs-dir", str(tmp_path), "validate", "../escape"])
    assert rc_bad == 2
    assert "run_id" in capsys.readouterr().err

    rc_missing = main(["--runs-dir", str(tmp_path), "inspect-run", "does-not-exist"])
    assert rc_missing == 1
    assert "not found" in capsys.readouterr().err
