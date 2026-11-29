"""Verify CLI `--format` options declare enum choices matching accepted values (#4943)."""

from __future__ import annotations

import importlib
import json
from enum import Enum, StrEnum
from pathlib import Path
from typing import Any

import pytest
from typer.main import get_command
from typer.testing import CliRunner

from devops_cli.config.constants import CONST_OUTPUT_FORMATS
from devops_cli.exceptions.validation import ValidationError
from devops_cli.main import app
from devops_cli.output import serialization


def _walk_format_params() -> list[tuple[str, Any]]:
    """Collect `(command_path, param)` for every `--format` option registered under `app`."""
    found: list[tuple[str, Any]] = []

    def _visit(cmd: Any, path: str) -> None:
        for param in getattr(cmd, "params", ()):
            opts = getattr(param, "opts", ()) or ()
            if "--format" in opts:
                found.append((path, param))
        for sub_name, sub_cmd in getattr(cmd, "commands", {}).items():
            _visit(sub_cmd, f"{path} {sub_name}".strip())

    root = get_command(app)
    _visit(root, "devops")
    for group_name, sub_cmd in getattr(root, "commands", {}).items():
        target = getattr(getattr(sub_cmd, "callback", None), "target", None)
        if not target:
            continue
        mod_path, _, attr = target.partition(":")
        mod = importlib.import_module(mod_path)
        _visit(get_command(getattr(mod, attr)), f"devops {group_name}")
    return found


def test_serialization_format_enum_matches_constants() -> None:
    """`SerializationFormat` exposes `CONST_OUTPUT_FORMATS | {'yml'}` (#4943)."""
    fmt_enum = serialization.SerializationFormat
    assert issubclass(fmt_enum, StrEnum)
    assert {m.value for m in fmt_enum} == set(CONST_OUTPUT_FORMATS) | {"yml"}


def test_every_format_option_uses_enum_and_names_no_csv() -> None:
    """Every CLI `--format` parameter uses a non-empty `Enum` and omits `csv` (#4943)."""
    params = _walk_format_params()
    assert len(params) >= 150

    plain_str_paths: list[str] = []
    csv_help_paths: list[str] = []
    for path, param in params:
        td = getattr(param, "type_descriptor", None)
        ann = getattr(td, "annotation", None)
        if not (isinstance(ann, type) and issubclass(ann, Enum) and len(list(ann)) > 0):
            plain_str_paths.append(path)
        help_text = getattr(param, "help", None) or ""
        if "csv" in help_text.lower():
            csv_help_paths.append(path)

    assert plain_str_paths == []
    assert csv_help_paths == []


def test_tf_notify_plan_and_status_help_list_enum_choices_without_csv() -> None:
    """`devops tf notify-plan --help` and `devops status --help` omit `csv` (#4943)."""
    runner = CliRunner()
    for args in (["tf", "notify-plan", "--help"], ["status", "--help"]):
        res = runner.invoke(app, args)
        assert res.exit_code == 0
        assert "json|table|yaml|yml" in res.output
        assert "csv" not in res.output.lower()


def test_wrong_format_exits_two_before_normalize_format(tmp_path: Path) -> None:
    """Invalid `--format` exits 2 with choices instead of reaching `normalize_format` (#4943)."""
    plan_file = tmp_path / "plan.txt"
    plan_file.write_text("Plan: 0 to add, 0 to change, 0 to destroy.\n", encoding="utf-8")

    runner = CliRunner()
    cases = [
        ["tf", "notify-plan", "--plan-file", str(plan_file), "--format", "csv"],
        ["tf", "lint", str(tmp_path), "--format", "csv"],
        ["gh", "rate-limit", "--format", "jsno"],
    ]
    for argv in cases:
        res = runner.invoke(app, argv)
        assert res.exit_code == 2
        assert "Unknown output format" not in res.output
        assert "Unsupported format" not in res.output


def test_normalize_format_keeps_yml_alias_and_error() -> None:
    """`normalize_format` keeps mapping `YML` -> `yaml` and raising `ValidationError` on `csv`."""
    assert serialization.normalize_format("YML") == "yaml"
    with pytest.raises(ValidationError, match="Unknown output format 'csv'"):
        serialization.normalize_format("csv")


def test_format_option_matches_case_insensitively(tmp_path: Path) -> None:
    """`devops tf lint --format JSON --dry-run` exits 0 and emits valid JSON (#4943)."""
    runner = CliRunner()
    res = runner.invoke(app, ["tf", "lint", str(tmp_path), "--format", "JSON", "--dry-run"])
    assert res.exit_code == 0
    payload = json.loads(res.stdout)
    assert payload["dry_run"] is True
