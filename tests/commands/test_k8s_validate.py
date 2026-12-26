"""`devops k8s validate` passes only when the pinned kubeconform ran and found nothing (#2214)."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from tests.support.fakes.scanners import ScannerFake
from tests.support.fakes.tool_executor import ToolAnswer

_VALID = "are valid schemas"


def test_a_validation_that_did_not_run_says_so_and_fails(
    cli: Callable[..., Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no kubeconform on PATH, the command says that the validation did not run and why, says
    no pass, and exits 1. The PATH holds no scanner."""
    no_scanners = tmp_path / "no-scanners"
    no_scanners.mkdir()
    monkeypatch.setenv("PATH", str(no_scanners))
    (tmp_path / "deploy.yaml").write_text("apiVersion: v1\nkind: ConfigMap\n", encoding="utf-8")

    result = cli("k8s", "validate", str(tmp_path))

    assert (result.exit_code, _VALID in result.output, " ".join(result.output.split())) == (
        1,
        False,
        "Validating Kubernetes manifests at "
        f"'{tmp_path}' (k8s: master)... ✗ Kubeconform validation unavailable: Binary "
        "'kubeconform' not found on PATH. kubeconform validated no manifest, so the check did "
        "not pass.",
    )


def test_a_clean_validation_passes(
    cli: Callable[..., Any], scanner_fake: ScannerFake, tmp_path: Path
) -> None:
    """kubeconform writes an empty `resources` list and exits 0, so the command passes."""
    scanner_fake.script("kubeconform", ToolAnswer(stdout='{\n  "resources": []\n}\n'))
    (tmp_path / "deploy.yaml").write_text("apiVersion: v1\nkind: ConfigMap\n", encoding="utf-8")

    result = cli("k8s", "validate", str(tmp_path))

    assert (result.exit_code, _VALID in result.output) == (0, True)


def test_a_target_with_no_manifest_says_so_and_fails(
    cli: Callable[..., Any], scanner_fake: ScannerFake, tmp_path: Path
) -> None:
    """kubeconform starts only for a target that holds a manifest. With no manifest, such as a
    directory with a Helm values file alone, the command says why kubeconform did not run, says no
    pass, and exits 1."""
    scanner_fake.script("kubeconform", ToolAnswer(stdout='{\n  "resources": []\n}\n'))
    (tmp_path / "values.yaml").write_text("replicaCount: 2\n", encoding="utf-8")

    result = cli("k8s", "validate", str(tmp_path))

    assert (
        result.exit_code,
        _VALID in result.output,
        "No Kubernetes manifest in the target" in " ".join(result.output.split()),
        scanner_fake.runs,
    ) == (1, False, True, [])


def test_a_finding_shows_the_text_of_the_manifest_as_text(
    cli: Callable[..., Any], scanner_fake: ScannerFake, tmp_path: Path
) -> None:
    """The kind, the name and the schema errors of a finding come from the manifest. The table
    shows them as text, also a name that looks like Rich markup."""
    manifest = tmp_path / "svc.yaml"
    manifest.write_text("apiVersion: v1\nkind: Service\nmetadata:\n  name: x\n", encoding="utf-8")
    resource = {
        "filename": str(manifest),
        "kind": "Service",
        "name": "web[/bold]",
        "version": "v1",
        "status": "statusInvalid",
        "msg": "problem validating schema",
        "validationErrors": [{"path": "/spec/ports/0/port", "msg": "got [red]string[/red]"}],
    }
    scanner_fake.script(
        "kubeconform", ToolAnswer(exit_code=1, stdout=json.dumps({"resources": [resource]}))
    )

    result = cli("k8s", "validate", str(tmp_path))

    output = "".join(result.output.split())
    assert (result.exit_code, "web[/bold]" in output, "got[red]string[/red]" in output) == (
        1,
        True,
        True,
    )


def _unparseable_resource(path: Path) -> dict[str, Any]:
    """The `statusError` resource that kubeconform writes for a file that does not parse."""
    return {
        "filename": str(path),
        "kind": "",
        "name": "",
        "version": "",
        "status": "statusError",
        "msg": "error unmarshalling resource: error converting YAML to JSON",
    }


def test_an_unparseable_yaml_file_is_a_finding_and_a_helm_template_stays_out(
    cli: Callable[..., Any], scanner_fake: ScannerFake, tmp_path: Path
) -> None:
    """kubeconform gets each YAML file that does not parse, so a valid manifest beside it no
    longer hides the fault. A Helm template of a chart holds `{{` and `}}` and stays out
    (#11303)."""
    ok = tmp_path / "ok.yaml"
    ok.write_text(
        "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: settings\n", encoding="utf-8"
    )
    broken = tmp_path / "broken.yaml"
    broken.write_text("bad: [unclosed\n", encoding="utf-8")
    helm = tmp_path / "chart" / "templates" / "deploy.yaml"
    helm.parent.mkdir(parents=True)
    (tmp_path / "chart" / "Chart.yaml").write_text("name: web\n", encoding="utf-8")
    helm.write_text(
        "apiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: {{ .Release.Name }}\n",
        encoding="utf-8",
    )
    scanner_fake.script(
        "kubeconform",
        ToolAnswer(
            exit_code=1,
            stdout=json.dumps({"resources": [_unparseable_resource(broken)]}),
        ),
    )

    result = cli("k8s", "validate", str(tmp_path))

    assert (
        result.exit_code,
        "broken.yaml" in result.output,
        "deploy.yaml" in result.output,
        sorted(scanner_fake.runs[0].argv[6:]),
    ) == (1, True, False, sorted([str(ok), str(broken)]))


def test_a_broken_manifest_with_template_brackets_outside_templates_fails(
    cli: Callable[..., Any], scanner_fake: ScannerFake, tmp_path: Path
) -> None:
    """A manifest outside a `templates` directory that holds `{{` and does not parse goes to
    kubeconform, so `devops k8s validate` reports it and exits 1 (#11462)."""
    ok = tmp_path / "ok.yaml"
    ok.write_text(
        "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: settings\n", encoding="utf-8"
    )
    alert = tmp_path / "alerts" / "alert.yaml"
    alert.parent.mkdir(parents=True)
    alert.write_text("name: {{ x }}\nbroken: [unclosed\n", encoding="utf-8")
    scanner_fake.script(
        "kubeconform",
        ToolAnswer(
            exit_code=1,
            stdout=json.dumps({"resources": [_unparseable_resource(alert)]}),
        ),
    )

    result = cli("k8s", "validate", str(tmp_path))

    assert (
        result.exit_code,
        str(alert) in scanner_fake.runs[0].argv,
        "alert.yaml" in result.output,
        _VALID in result.output,
    ) == (1, True, True, False)


def test_a_target_with_only_an_unparseable_yaml_file_starts_kubeconform_and_fails(
    cli: Callable[..., Any], scanner_fake: ScannerFake, tmp_path: Path
) -> None:
    """A target with no manifest but with a YAML file that does not parse is applicable.
    kubeconform gets the file, its finding is printed, and the command exits 1 (#11303)."""
    broken = tmp_path / "broken.yaml"
    broken.write_text("bad: [unclosed\n", encoding="utf-8")
    scanner_fake.script(
        "kubeconform",
        ToolAnswer(
            exit_code=1,
            stdout=json.dumps({"resources": [_unparseable_resource(broken)]}),
        ),
    )

    result = cli("k8s", "validate", str(tmp_path))

    assert (
        result.exit_code,
        str(broken) in scanner_fake.runs[0].argv,
        "broken.yaml" in result.output,
        _VALID in result.output,
    ) == (1, True, True, False)


@pytest.mark.parametrize(
    "options",
    [
        ("--format", "table"),
        ("--json",),
        ("--format", "json"),
        ("--format", "yaml"),
        ("--format", "yml"),
    ],
    ids=["table", "json-flag", "json", "yaml", "yml"],
)
def test_a_finding_exits_1_in_each_output_format(
    cli: Callable[..., Any],
    scanner_fake: ScannerFake,
    tmp_path: Path,
    options: tuple[str, ...],
) -> None:
    """A finding makes the command exit 1 in table output and in each serialized format. A script
    can then use the command as a check (#11303)."""
    manifest = tmp_path / "svc.yaml"
    manifest.write_text("apiVersion: v1\nkind: Service\nmetadata:\n  name: web\n", encoding="utf-8")
    resource = {
        "filename": str(manifest),
        "kind": "Service",
        "name": "web",
        "version": "v1",
        "status": "statusInvalid",
        "msg": "problem validating schema",
        "validationErrors": [{"path": "/spec/ports", "msg": "got integer, want array"}],
    }
    scanner_fake.script(
        "kubeconform", ToolAnswer(exit_code=1, stdout=json.dumps({"resources": [resource]}))
    )

    result = cli("k8s", "validate", str(tmp_path), *options)

    assert (result.exit_code, "web" in result.output) == (1, True)


_CLEAN = '{"resources": []}'
_POD = """apiVersion: v1
kind: Pod
metadata:
  name: web
spec:
  containers:
    - name: web
      image: nginx:1.27.0
"""
_KUSTOMIZATION = "apiVersion: kustomize.config.k8s.io/v1beta1\nkind: Kustomization\n"


def test_repeated_schema_locations_follow_the_default(
    cli: Callable[..., Any], scanner_fake: ScannerFake, tmp_path: Path
) -> None:
    """A person gives the option more than once, and kubeconform gets each value in order."""
    scanner_fake.script("kubeconform", ToolAnswer(stdout=_CLEAN))
    (tmp_path / "pod.yaml").write_text(_POD, encoding="utf-8")
    first, second = "https://schema-a.example", "https://schema-b.example"

    result = cli(
        "k8s", "validate", str(tmp_path), "--schema-location", first, "--schema-location", second
    )

    assert (result.exit_code, scanner_fake.runs[0].argv[6:-1]) == (
        0,
        ["-schema-location", "default", "-schema-location", first, "-schema-location", second],
    )


def test_a_local_schema_location_is_a_path_of_the_caller(
    cli: Callable[..., Any],
    scanner_fake: ScannerFake,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """kubeconform starts in the folder of the manifests, so the command makes a local path
    absolute and keeps the text of its template. `default` is no path. The dry run prints the same
    values."""
    scanner_fake.script("kubeconform", ToolAnswer(stdout=_CLEAN))
    (tmp_path / "manifests").mkdir()
    (tmp_path / "manifests" / "pod.yaml").write_text(_POD, encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    options = (
        "--schema-location",
        "./schemas/{{.ResourceKind}}.json",
        "--schema-location",
        "default",
    )

    cli("k8s", "validate", "manifests", *options)
    plan = cli("k8s", "validate", "manifests", *options, "--dry-run")

    local = f"{tmp_path}/schemas/{{{{.ResourceKind}}}}.json"
    assert (scanner_fake.runs[0].argv[6:-1], local in "".join(plan.output.split())) == (
        ["-schema-location", local, "-schema-location", "default"],
        True,
    )


@pytest.mark.parametrize("name", ["kustomization.yaml", "base.yaml"])
def test_a_kustomization_file_beside_a_pod_is_no_finding(
    cli: Callable[..., Any], scanner_fake: ScannerFake, tmp_path: Path, name: str
) -> None:
    """kubeconform gets no file that holds only kustomization documents, whatever its name."""
    scanner_fake.script("kubeconform", ToolAnswer(stdout=_CLEAN))
    (tmp_path / "pod.yaml").write_text(_POD, encoding="utf-8")
    (tmp_path / name).write_text(_KUSTOMIZATION, encoding="utf-8")

    result = cli("k8s", "validate", str(tmp_path))

    assert (result.exit_code, "Kustomization" in result.output, scanner_fake.runs[0].argv[6:]) == (
        0,
        False,
        [str(tmp_path / "pod.yaml")],
    )


def test_a_kustomization_document_beside_a_pod_in_one_file_is_no_finding(
    cli: Callable[..., Any], scanner_fake: ScannerFake, tmp_path: Path
) -> None:
    """kubeconform validates the Pod of the file and skips the kustomization document."""
    scanner_fake.script("kubeconform", ToolAnswer(stdout=_CLEAN))
    mixed = tmp_path / "mixed.yaml"
    mixed.write_text(f"{_POD}---\n{_KUSTOMIZATION}", encoding="utf-8")

    result = cli("k8s", "validate", str(tmp_path))

    assert (result.exit_code, "Kustomization" in result.output, scanner_fake.runs[0].argv[6:]) == (
        0,
        False,
        ["-skip", "kustomize.config.k8s.io/v1beta1/Kustomization", str(mixed)],
    )


def test_a_target_with_only_kustomization_files_is_not_applicable_and_fails(
    cli: Callable[..., Any], scanner_fake: ScannerFake, tmp_path: Path
) -> None:
    """No manifest is left for kubeconform, so the command says that the validation did not run."""
    scanner_fake.script("kubeconform", ToolAnswer(stdout=_CLEAN))
    (tmp_path / "kustomization.yaml").write_text(_KUSTOMIZATION, encoding="utf-8")

    result = cli("k8s", "validate", str(tmp_path))

    assert (
        result.exit_code,
        _VALID in result.output,
        "No Kubernetes manifest in the target" in " ".join(result.output.split()),
        scanner_fake.runs,
    ) == (1, False, True, [])


_CHART = "apiVersion: v2\nname: web\nversion: 1.0.0\n"


def test_a_helm_chart_yaml_beside_a_valid_manifest_is_no_finding(
    cli: Callable[..., Any], scanner_fake: ScannerFake, tmp_path: Path
) -> None:
    """Helm needs `apiVersion` and no `kind` in `Chart.yaml`, so kubeconform gets no such file and
    the command exits 0 (#11582)."""
    scanner_fake.script("kubeconform", ToolAnswer(stdout=_CLEAN))
    ok = tmp_path / "ok.yaml"
    ok.write_text(
        "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: settings\n", encoding="utf-8"
    )
    chart = tmp_path / "chart" / "Chart.yaml"
    chart.parent.mkdir(parents=True)
    chart.write_text(_CHART, encoding="utf-8")

    result = cli("k8s", "validate", str(tmp_path))

    assert (
        result.exit_code,
        "Chart.yaml" in result.output,
        str(ok) in scanner_fake.runs[0].argv,
        [item for item in scanner_fake.runs[0].argv if item.endswith("Chart.yaml")],
    ) == (0, False, True, [])


def test_a_target_with_only_a_helm_chart_yaml_is_not_applicable_and_fails(
    cli: Callable[..., Any], scanner_fake: ScannerFake, tmp_path: Path
) -> None:
    """No manifest is left for kubeconform, so the command says why it did not run and exits 1."""
    scanner_fake.script("kubeconform", ToolAnswer(stdout=_CLEAN))
    chart = tmp_path / "chart" / "Chart.yaml"
    chart.parent.mkdir(parents=True)
    chart.write_text(_CHART, encoding="utf-8")

    result = cli("k8s", "validate", str(tmp_path))

    assert (
        result.exit_code,
        _VALID in result.output,
        "No Kubernetes manifest in the target" in " ".join(result.output.split()),
        scanner_fake.runs,
    ) == (1, False, True, [])


def test_a_document_with_api_version_and_no_kind_in_another_file_is_a_finding(
    cli: Callable[..., Any], scanner_fake: ScannerFake, tmp_path: Path
) -> None:
    """The report is that of kubeconform 0.8.0 for `other.yaml` with `apiVersion: v1` and no
    `kind`. The file stays in the command and its finding exits 1 (#11582)."""
    ok = tmp_path / "ok.yaml"
    ok.write_text(
        "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: settings\n", encoding="utf-8"
    )
    other = tmp_path / "other.yaml"
    other.write_text("apiVersion: v1\nname: web\n", encoding="utf-8")
    resource = {
        "filename": str(other),
        "kind": "",
        "name": "",
        "version": "v1",
        "status": "statusError",
        "msg": "error while parsing: missing 'kind' key",
    }
    scanner_fake.script(
        "kubeconform", ToolAnswer(exit_code=1, stdout=json.dumps({"resources": [resource]}))
    )

    result = cli("k8s", "validate", str(tmp_path))

    assert (
        result.exit_code,
        sorted(scanner_fake.runs[0].argv[6:]),
        "other.yaml" in result.output,
    ) == (1, sorted([str(other), str(ok)]), True)


def test_a_kind_that_no_schema_location_knows_stays_a_finding(
    cli: Callable[..., Any], scanner_fake: ScannerFake, tmp_path: Path
) -> None:
    """The report is that of kubeconform 0.8.0. The table prints no description, so the test reads
    the JSON output."""
    widget = tmp_path / "widget.yaml"
    widget.write_text(
        "apiVersion: example.com/v1\nkind: Widget\nmetadata:\n  name: blue\n", encoding="utf-8"
    )
    resource = {
        "filename": str(widget),
        "kind": "Widget",
        "name": "blue",
        "version": "example.com/v1",
        "status": "statusError",
        "msg": "could not find schema for Widget",
    }
    scanner_fake.script(
        "kubeconform", ToolAnswer(exit_code=1, stdout=json.dumps({"resources": [resource]}))
    )
    location = "https://schema-a.example"

    result = cli("k8s", "validate", str(tmp_path), "--schema-location", location, "--json")

    assert (
        result.exit_code,
        "widget.yaml:Widget/blue" in result.output,
        '"description": "could not find schema for Widget"' in result.output,
        scanner_fake.runs[0].argv[6:-1],
    ) == (1, True, True, ["-schema-location", "default", "-schema-location", location])
