"""Guards for PEP 810 `lazy from` package initializers and CLI `--help` module budgets (#11112)."""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

_SRC = Path(__file__).resolve().parents[2] / "src" / "devops_cli"
_LAZY_INIT_FILES = (
    _SRC / "lang" / "__init__.py",
    _SRC / "lang" / "en" / "__init__.py",
    _SRC / "telemetry" / "__init__.py",
    _SRC / "security" / "__init__.py",
    _SRC / "dry_run" / "__init__.py",
    _SRC / "ai" / "review" / "__init__.py",
    _SRC / "ai" / "benchmark" / "__init__.py",
)


def _help_module_count(args: list[str]) -> int:
    code = (
        "import sys\n"
        "from devops_cli.main import app\n"
        "try:\n"
        f"    app(args={args!r}, standalone_mode=False)\n"
        "except SystemExit:\n"
        "    pass\n"
        "print(len(sys.modules))\n"
    )
    import os

    out = subprocess.check_output(
        [sys.executable, "-c", code],
        text=True,
        stderr=subprocess.DEVNULL,
        env={
            "PATH": os.environ.get("PATH", ""),
            "PYTHONDONTWRITEBYTECODE": "1",
            "TYPER_USE_RICH": "0",
        },
    )
    return int(out.strip().splitlines()[-1])


def test_the_seven_package_inits_use_pep810_lazy_imports() -> None:
    """None of the seven converted package initializers keeps `_ATTR_MAP` or `__getattr__`."""
    for path in _LAZY_INIT_FILES:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        names = {
            node.name
            for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        assigned = {
            target.id
            for node in tree.body
            if isinstance(node, ast.Assign)
            for target in node.targets
            if isinstance(target, ast.Name)
        } | {
            node.target.id
            for node in tree.body
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name)
        }
        assert "__getattr__" not in names, f"{path} still defines __getattr__"
        assert "_ATTR_MAP" not in assigned, f"{path} still defines _ATTR_MAP"


@pytest.mark.live("python")
def test_cli_help_stays_within_module_budget() -> None:
    """Group help stays below 500 modules, and leaf `config show --help` stays below 850.

    Leaf help emits `HELP_REQUESTS_TOTAL` per `openspec/specs/command-telemetry/spec.md` (#5450),
    which pulls in OpenTelemetry and settings; group help starts no telemetry (#11112).
    """
    group_count = _help_module_count(["config", "--help"])
    leaf_count = _help_module_count(["config", "show", "--help"])
    assert group_count < 500, f"config --help loaded {group_count} modules"
    assert leaf_count < 850, f"config show --help loaded {leaf_count} modules"
