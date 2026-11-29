"""Tests for empty gate module detection and `tests/gate/runner.py` (#7315)."""

from __future__ import annotations

import importlib
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from devops_cli.ci.gate_runner import empty_gate_modules
from tests.gate import runner as gate_runner

_PKG = "_test_gate_pkg_7315"


@pytest.fixture
def gate_pkg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """An isolated temporary gate check package cleaned from `sys.modules` on teardown."""
    monkeypatch.syspath_prepend(str(tmp_path))
    yield tmp_path / _PKG
    for name in [mod for mod in sys.modules if mod.split(".")[0] == _PKG]:
        del sys.modules[name]


def test_empty_gate_modules_returns_only_empty_module_names() -> None:
    """`empty_gate_modules` returns only the names of modules with zero cases (#7315)."""
    result = empty_gate_modules(
        {
            "alpha": [],
            "beta": ["check_one"],
            "gamma": (),
        }
    )

    assert result == ("alpha", "gamma")


def test_gate_runner_exits_nonzero_and_names_empty_module_on_stderr(
    gate_pkg: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`runner.main` exits non-zero and writes the empty module's name to stderr (#7315)."""
    gate_pkg.mkdir()
    (gate_pkg / "__init__.py").write_text("", encoding="utf-8")
    (gate_pkg / "empty_mod.py").write_text("# no check_ functions\n", encoding="utf-8")
    (gate_pkg / "ok_mod.py").write_text("def check_ok() -> None:\n    pass\n", encoding="utf-8")

    status = gate_runner.main("sample", importlib.import_module(_PKG))
    captured = capsys.readouterr()

    assert status == 1
    assert "empty_mod" in captured.err


def test_gate_runner_exits_zero_when_all_modules_supply_cases(
    gate_pkg: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """`runner.main` exits zero with empty stderr when every module supplies >= 1 case (#7315)."""
    gate_pkg.mkdir()
    (gate_pkg / "__init__.py").write_text("", encoding="utf-8")
    (gate_pkg / "ok_mod.py").write_text("def check_ok() -> None:\n    pass\n", encoding="utf-8")

    status = gate_runner.main("sample", importlib.import_module(_PKG))
    captured = capsys.readouterr()

    assert status == 0
    assert captured.err == ""
