"""Tests for the `k8s` gate row's kubeconform schema validation and runner tool table (#5084)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from devops_cli.roadmap.runner_tools import NOT_IN_RUNNER, RUNNER_TOOLS
from tests.support.fakes.scanners import ScannerFake
from tests.support.fakes.tool_executor import ToolAnswer


def test_kubeconform_command_pins_crd_catalog_to_commit_sha(tmp_path: Path) -> None:
    """The k8s row command builder passes `-strict`, `-schema-location default`, and a 40-char
    commit-pinned CRDs-catalog URL without `main`."""
    from tests.gate.k8s_checks.kubeconform import (
        CRD_CATALOG_COMMIT,
        kubeconform_command,
    )

    manifest = tmp_path / "rendered.yaml"
    manifest.write_text("apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: x\n", encoding="utf-8")

    cmd = kubeconform_command(manifest)

    assert "-strict" in cmd
    pairs = [(cmd[i], cmd[i + 1]) for i in range(len(cmd) - 1) if cmd[i] == "-schema-location"]
    assert pairs[0] == ("-schema-location", "default")
    catalog_url = pairs[1][1]
    assert re.fullmatch(r"[0-9a-f]{40}", CRD_CATALOG_COMMIT)
    assert f"/{CRD_CATALOG_COMMIT}/" in catalog_url
    assert "/main/" not in catalog_url


def test_k8s_row_validates_render_without_passing_kustomization(
    scanner_fake: ScannerFake, tmp_path: Path
) -> None:
    """The k8s row passes only the rendered YAML path to kubeconform and never `kustomization.yaml`."""
    from tests.gate.k8s_checks.kubeconform import kubeconform_problems

    (tmp_path / "kustomization.yaml").write_text("resources: []\n", encoding="utf-8")
    scanner_fake.script("kubeconform", ToolAnswer(stdout='{"resources": []}\n'))

    problems = kubeconform_problems(
        "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: settings\n  namespace: devops\n",
        skip_file=tmp_path / "missing-skip.yaml",
    )

    assert problems == []
    argv = scanner_fake.runs[0].argv
    assert not any(Path(arg).name == "kustomization.yaml" for arg in argv)
    assert Path(argv[-1]).name == "rendered.yaml"


def test_k8s_row_fails_on_schema_error(scanner_fake: ScannerFake, tmp_path: Path) -> None:
    """A schema error from kubeconform fails the k8s row and names the manifest finding."""
    from tests.gate.k8s_checks.kubeconform import kubeconform_problems

    report = {
        "resources": [
            {
                "filename": "rendered.yaml",
                "kind": "Service",
                "name": "web",
                "version": "v1",
                "status": "statusInvalid",
                "msg": "jsonschema validation failed",
                "validationErrors": [{"path": "/spec/ports/0/port", "msg": "want integer"}],
            }
        ]
    }
    scanner_fake.script("kubeconform", ToolAnswer(stdout=json.dumps(report), exit_code=1))

    problems = kubeconform_problems(
        "apiVersion: v1\nkind: Service\nmetadata:\n  name: web\n",
        skip_file=tmp_path / "missing-skip.yaml",
    )

    assert len(problems) == 1
    assert "Service/web" in problems[0]
    assert "want integer" in problems[0]


def test_k8s_row_fails_on_unlisted_missing_crd_schema(
    scanner_fake: ScannerFake, tmp_path: Path
) -> None:
    """An unknown custom resource fails when `k8s/kubeconform-skip.yaml` does not list it."""
    from tests.gate.k8s_checks.kubeconform import kubeconform_problems

    report = {
        "resources": [
            {
                "filename": "rendered.yaml",
                "kind": "Widget",
                "name": "blue",
                "version": "example.com/v1",
                "status": "statusError",
                "msg": "could not find schema for Widget",
            }
        ]
    }
    scanner_fake.script("kubeconform", ToolAnswer(stdout=json.dumps(report), exit_code=1))

    problems = kubeconform_problems(
        "apiVersion: example.com/v1\nkind: Widget\nmetadata:\n  name: blue\n",
        skip_file=tmp_path / "missing-skip.yaml",
    )

    assert len(problems) == 1
    assert "could not find schema for Widget" in problems[0]


def test_k8s_row_fails_when_skip_entry_has_empty_reason(
    scanner_fake: ScannerFake, tmp_path: Path
) -> None:
    """A skip entry with an empty reason is rejected."""
    from tests.gate.k8s_checks.kubeconform import kubeconform_problems

    skip_file = tmp_path / "kubeconform-skip.yaml"
    skip_file.write_text('Widget: "   "\n', encoding="utf-8")
    scanner_fake.script(
        "kubeconform",
        ToolAnswer(
            stdout=json.dumps(
                {
                    "resources": [
                        {
                            "filename": "rendered.yaml",
                            "kind": "Widget",
                            "name": "blue",
                            "version": "example.com/v1",
                            "status": "statusError",
                            "msg": "could not find schema for Widget",
                        }
                    ]
                }
            ),
            exit_code=1,
        ),
    )

    with pytest.raises(AssertionError, match="reason"):
        kubeconform_problems(
            "apiVersion: example.com/v1\nkind: Widget\nmetadata:\n  name: blue\n",
            skip_file=skip_file,
        )


def test_k8s_row_skips_listed_missing_crd_schema_and_prints_reason(
    scanner_fake: ScannerFake, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A custom resource kind listed with a non-empty reason in `kubeconform-skip.yaml` passes
    and prints the recorded reason."""
    from tests.gate.k8s_checks.kubeconform import kubeconform_problems

    skip_file = tmp_path / "kubeconform-skip.yaml"
    skip_file.write_text(
        'Widget: "Internal CRD without upstream catalog schema"\n', encoding="utf-8"
    )
    scanner_fake.script(
        "kubeconform",
        ToolAnswer(
            stdout=json.dumps(
                {
                    "resources": [
                        {
                            "filename": "rendered.yaml",
                            "kind": "Widget",
                            "name": "blue",
                            "version": "example.com/v1",
                            "status": "statusError",
                            "msg": "could not find schema for Widget",
                        }
                    ]
                }
            ),
            exit_code=1,
        ),
    )

    problems = kubeconform_problems(
        "apiVersion: example.com/v1\nkind: Widget\nmetadata:\n  name: blue\n",
        skip_file=skip_file,
    )

    captured = capsys.readouterr().out
    assert problems == []
    assert "Widget" in captured
    assert "Internal CRD without upstream catalog schema" in captured


def test_k8s_row_fails_when_kubeconform_missing_on_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The k8s row fails and reports that kubeconform is required when missing from PATH."""
    from tests.gate.k8s_checks.kubeconform import kubeconform_problems

    empty_bin = tmp_path / "empty-bin"
    empty_bin.mkdir()
    monkeypatch.setenv("PATH", str(empty_bin))

    problems = kubeconform_problems(
        "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: x\n",
        skip_file=tmp_path / "missing-skip.yaml",
    )

    assert len(problems) == 1
    assert "kubeconform" in problems[0].lower()
    assert "required" in problems[0].lower()


def test_kubeconform_is_registered_for_static_gate_and_not_excluded() -> None:
    """`kubeconform` belongs to `RUNNER_TOOLS` for `gate:static` rather than `NOT_IN_RUNNER`."""
    assert any(
        tool.name == "kubeconform" and "gate:static" in tool.needed_by for tool in RUNNER_TOOLS
    )
    assert "kubeconform" not in NOT_IN_RUNNER
