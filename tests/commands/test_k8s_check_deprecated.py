"""`devops k8s check-deprecated` passes only when Pluto read an object and found nothing."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.support.fakes.scanners import ScannerFake
from tests.support.fakes.tool_executor import ToolAnswer

_PASSED = "Pluto API check passed"
# Pluto writes no `items` when it finds nothing.
_NOTHING_FOUND = ToolAnswer(stdout='{"target-versions":{"k8s":"v1.25.0"}}\n')


def _config_map(tmp_path: Path) -> Path:
    """A folder with one manifest."""
    manifests = tmp_path / "manifests"
    manifests.mkdir()
    (manifests / "config.yaml").write_text(
        "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: web\n", encoding="utf-8"
    )
    return manifests


def test_a_check_that_did_not_run_says_so_and_fails(
    cli: Callable[..., Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no Pluto on PATH, the command says that the check did not run and why, says no pass,
    and exits 1."""
    no_scanners = tmp_path / "no-scanners"
    no_scanners.mkdir()
    monkeypatch.setenv("PATH", str(no_scanners))
    manifests = _config_map(tmp_path)

    result = cli("k8s", "check-deprecated", str(manifests))

    assert (result.exit_code, " ".join(result.output.split())) == (
        1,
        f"Checking for deprecated Kubernetes APIs in '{manifests}'... ✗ Pluto API check "
        "unavailable: Binary 'pluto' not found on PATH. Pluto checked no manifest, so the check "
        "did not pass.",
    )


def test_a_check_that_pluto_ends_with_an_error_fails(
    cli: Callable[..., Any], scanner_fake: ScannerFake, tmp_path: Path
) -> None:
    """Pluto exits 1 and writes no report for a target that does not exist. The command gives the
    error of Pluto, says no pass, and exits 1."""
    error = "Error running finder: specified path does not exist"
    scanner_fake.script("pluto", ToolAnswer(exit_code=1, stdout=f"{error}\n"))

    result = cli("k8s", "check-deprecated", str(tmp_path / "missing"))

    output = " ".join(result.output.split())
    assert (result.exit_code, _PASSED in output, error in output) == (1, False, True)


def test_a_removed_api_fails_the_check(
    cli: Callable[..., Any], scanner_fake: ScannerFake, tmp_path: Path
) -> None:
    """The command shows each finding of Pluto and exits 1."""
    manifests = tmp_path / "k8s"
    manifests.mkdir()
    scanner_fake.script_run_with_findings("pluto", tree=tmp_path)

    result = cli("k8s", "check-deprecated", str(manifests))

    output = "".join(result.output.split())
    assert (
        result.exit_code,
        "deploy.yaml:Deployment/shop/web" in output,
        "deploy.yaml:PodSecurityPolicy/restricted" in output,
    ) == (1, True, True)


def test_a_check_that_finds_nothing_passes(
    cli: Callable[..., Any], scanner_fake: ScannerFake, tmp_path: Path
) -> None:
    """Pluto read a manifest and reported no finding, so the command passes."""
    scanner_fake.script("pluto", _NOTHING_FOUND)

    result = cli("k8s", "check-deprecated", str(_config_map(tmp_path)))

    assert (result.exit_code, _PASSED in result.output) == (0, True)


def test_a_target_with_no_object_says_so_and_fails(
    cli: Callable[..., Any], scanner_fake: ScannerFake, tmp_path: Path
) -> None:
    """Pluto reports nothing and exits 0 for a folder that holds a Helm values file alone. The
    command says that the target holds no manifest, says no pass, and exits 1."""
    scanner_fake.script("pluto", _NOTHING_FOUND)
    chart = tmp_path / "chart"
    chart.mkdir()
    (chart / "values.yaml").write_text("replicaCount: 2\n", encoding="utf-8")

    result = cli("k8s", "check-deprecated", str(chart))

    output = " ".join(result.output.split())
    assert (
        result.exit_code,
        _PASSED in output,
        "No Kubernetes manifest in the target" in output,
    ) == (1, False, True)
