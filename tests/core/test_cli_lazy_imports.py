"""Guards for PEP 810 `lazy from` package initializers and CLI `--help` module budgets (#11112)."""

from __future__ import annotations

import subprocess
import sys

import pytest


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
