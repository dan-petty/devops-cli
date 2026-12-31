"""Tests for the modules that `devops gh` and `devops pr` load at their start, and for the time of
that load in the command duration."""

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

# The load of the implement job and of the model client took most of the time of a call that only
# sends one request to GitHub (#9222, #12247).
_HEAVY_MODULES = ("devops_cli.roadmap.implement.implement_pull", "pydantic_ai", "fastmcp")


@pytest.mark.live("python")
@pytest.mark.parametrize(
    "statement",
    [
        "import devops_cli.commands.gh",
        "import devops_cli.commands.pr",
        "from devops_cli.github.rate_limiter import count_request; "
        "count_request('core', 'GET', None, {})",
    ],
    ids=["gh", "pr", "request"],
)
def test_a_github_command_loads_no_model_client(statement: str) -> None:
    """A call such as `devops gh pr view` starts and counts its request without the code of the
    agents."""
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT / "src")}
    code = (
        f"import sys; {statement}; "
        f"print(*(name for name in {_HEAVY_MODULES!r} if name in sys.modules))"
    )
    loaded = subprocess.run(
        [sys.executable, "-P", "-c", code],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    assert loaded.stdout.split() == []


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
