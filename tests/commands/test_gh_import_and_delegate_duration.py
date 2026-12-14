"""Tests for lazy `implement_pull` import in `commands.pr` and `_delegate` import timing (#9222)."""

from __future__ import annotations

import os
import subprocess
import sys
import types

import pytest
import typer

from devops_cli import main as main_mod
from devops_cli.telemetry.instruments import COMMAND_DURATION
from tests.support.paths import REPO_ROOT

_HEAVY_MODULE = "devops_cli.roadmap.implement.implement_pull"


def _import_in_subprocess(module_name: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")}
    code = (
        f"import sys, {module_name}; "
        f"assert {_HEAVY_MODULE!r} not in sys.modules, f'loaded {_HEAVY_MODULE}'"
    )
    return subprocess.run(
        [sys.executable, "-P", "-c", code],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


@pytest.mark.live("python")
def test_gh_import_skips_implement_pull() -> None:
    """Importing `devops_cli.commands.gh` does not load `roadmap.implement.implement_pull` (#9222)."""
    proc = _import_in_subprocess("devops_cli.commands.gh")
    assert proc.returncode == 0, proc.stderr


@pytest.mark.live("python")
def test_pr_import_skips_implement_pull() -> None:
    """Importing `devops_cli.commands.pr` does not load `roadmap.implement.implement_pull` (#9222)."""
    proc = _import_in_subprocess("devops_cli.commands.pr")
    assert proc.returncode == 0, proc.stderr


def test_delegate_duration_includes_import(monkeypatch: pytest.MonkeyPatch) -> None:
    """`_delegate` starts the command duration timer before importing the command module (#9222)."""
    dummy_app = typer.Typer()

    @dummy_app.command("ping")
    def _ping() -> None:
        return None

    dummy_module = types.SimpleNamespace(app=dummy_app)
    real_import = main_mod.import_module
    recorded: list[tuple[object, float, dict[str, str]]] = []
    now = [100.0]
    import_cost = 0.25

    def _fake_perf_counter() -> float:
        return now[0]

    def _slow_import(name: str, package: str | None = None) -> object:
        if name == "devops_cli.commands._fake_slow":
            now[0] += import_cost
            return dummy_module
        return real_import(name, package)

    def _capture_emit(
        instrument: object,
        value: float,
        attributes: dict[str, str] | None = None,
    ) -> None:
        recorded.append((instrument, value, dict(attributes or {})))

    monkeypatch.setattr(main_mod.time, "perf_counter", _fake_perf_counter)
    monkeypatch.setattr(main_mod, "import_module", _slow_import)
    monkeypatch.setattr("devops_cli.telemetry.instruments.emit", _capture_emit)
    monkeypatch.setattr("devops_cli.telemetry.sigterm_export.claim_command_exit", lambda: True)
    monkeypatch.setattr("devops_cli.telemetry.sigterm_export.run_deferred_sigterm", lambda: None)

    main_mod._delegate("devops_cli.commands._fake_slow", "fake_slow", [])

    duration_samples = [val for inst, val, _attrs in recorded if inst is COMMAND_DURATION]
    assert len(duration_samples) == 1
    assert duration_samples[0] >= import_cost


def test_delegate_help_query_records_no_duration(monkeypatch: pytest.MonkeyPatch) -> None:
    """A help query returns before recording `devops_cli_command_duration_seconds` (#9222)."""
    dummy_app = typer.Typer()

    @dummy_app.command("ping")
    def _ping() -> None:
        return None

    dummy_module = types.SimpleNamespace(app=dummy_app)
    real_import = main_mod.import_module
    recorded: list[object] = []

    def _fake_import(name: str, package: str | None = None) -> object:
        if name == "devops_cli.commands._fake_help":
            return dummy_module
        return real_import(name, package)

    monkeypatch.setattr(main_mod, "import_module", _fake_import)
    monkeypatch.setattr(
        "devops_cli.telemetry.instruments.emit",
        lambda inst, *_a, **_kw: recorded.append(inst),
    )

    main_mod._delegate("devops_cli.commands._fake_help", "fake_help", ["--help"])

    assert COMMAND_DURATION not in recorded
