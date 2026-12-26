"""The kubeconform adapter reads the one report object that the pinned kubeconform writes (#2214).

The runs are kubeconform 0.8.0's, recorded on 2026-10-28 over `_MANIFESTS`: the run with the command
of the adapter in `tests/fixtures/scanner_runs/runs_with_findings.json`, and a run with `-verbose
-skip ConfigMap` in `tests/fixtures/scanner_runs/kubeconform_verbose_run.json`. Without `-verbose`,
kubeconform lists only the resources that are invalid or that it could not validate. kubeconform
validates with parallel workers, so the order of a report can change from one run to the next.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from devops_cli.ai.review_schema import Finding
from devops_cli.security.base import ScanOutcome
from devops_cli.security.kubeconform import (
    KubeconformScanner,
    kubernetes_manifests,
    run_kubeconform_validation,
)
from tests.support.fakes.scanners import ScannerFake
from tests.support.fakes.tool_executor import ToolAnswer
from tests.support.paths import FIXTURES

pytestmark = pytest.mark.live("git")

# The manifest of both recorded runs: a valid Deployment, a Service whose port is a string, a
# ConfigMap with a key that its schema does not allow, and a custom resource with no schema.
_MANIFESTS = """apiVersion: apps/v1
kind: Deployment
metadata:
  name: web
  namespace: shop
spec:
  replicas: 2
  selector:
    matchLabels:
      app: web
  template:
    metadata:
      labels:
        app: web
    spec:
      containers:
        - name: web
          image: nginx:1.27.0
---
apiVersion: v1
kind: Service
metadata:
  name: web
  namespace: shop
spec:
  selector:
    app: web
  ports:
    - port: "http"
      targetPort: 8080
---
apiVersion: example.com/v1
kind: Widget
metadata:
  name: blue
spec:
  size: 3
---
apiVersion: v1
kind: ConfigMap
metadata:
  name: settings
  namespace: shop
data:
  mode: fast
replicas: 3
"""

_SCHEMA = (
    "https://raw.githubusercontent.com/yannh/kubernetes-json-schema/master/master-standalone-strict"
)

_WIDGET = Finding(
    severity="HIGH",
    location="k8s/app.yaml:Widget/blue",
    title="[Kubeconform statusError] Widget 'blue' could not be validated",
    description="could not find schema for Widget",
    fix="Correct the resource so that kubeconform can read it, or give kubeconform a schema for its kind.",
    confidence_score=None,
)
_CONFIGMAP = Finding(
    severity="HIGH",
    location="k8s/app.yaml:ConfigMap/settings",
    title="[Kubeconform statusInvalid] ConfigMap 'settings' does not match its schema",
    description=(
        "problem validating schema. Check JSON formatting: jsonschema validation failed with "
        f"'{_SCHEMA}/configmap-v1.json#' - at '': additional properties 'replicas' not allowed"
    ),
    fix="Correct the resource to match its schema: additional properties 'replicas' not allowed.",
    confidence_score=None,
)
_SERVICE = Finding(
    severity="HIGH",
    location="k8s/app.yaml:Service/web",
    title="[Kubeconform statusInvalid] Service 'web' does not match its schema",
    description=(
        "problem validating schema. Check JSON formatting: jsonschema validation failed with "
        f"'{_SCHEMA}/service-v1.json#' - at '/spec/ports/0/port': got string, want integer"
    ),
    fix="Correct the resource to match its schema: /spec/ports/0/port: got string, want integer.",
    confidence_score=None,
)


def _manifests(tmp_path: Path, git: Callable[..., None]) -> Path:
    """The directory `k8s` of a checkout, holding the manifest of the recorded runs."""
    tree = tmp_path / "tree"
    manifests = tree / "k8s"
    manifests.mkdir(parents=True)
    git(tree, "init", "-q")
    (manifests / "app.yaml").write_text(_MANIFESTS, encoding="utf-8")
    return manifests


def test_kubeconform_reports_each_resource_it_finds_invalid_or_cannot_validate(
    scanner_fake: ScannerFake, tmp_path: Path, git: Callable[..., None]
) -> None:
    """kubeconform writes one report object with a `resources` list. Each resource with
    `statusInvalid` or `statusError` is one HIGH finding at its manifest and object, in the order
    of the report."""
    manifests = _manifests(tmp_path, git)
    recorded = scanner_fake.script_run_with_findings("kubeconform", tree=manifests.parent)

    outcome = run_kubeconform_validation(manifests)

    assert (scanner_fake.runs, outcome.status, outcome.findings) == (
        [recorded],
        "ran",
        [_WIDGET, _CONFIGMAP, _SERVICE],
    )


def test_kubeconform_gives_no_finding_for_a_valid_or_skipped_resource(
    tmp_path: Path, git: Callable[..., None]
) -> None:
    """A `-verbose` report also lists the resources that are valid and those that kubeconform
    skipped. Neither is a finding."""
    manifests = _manifests(tmp_path, git)
    run = json.loads((FIXTURES / "scanner_runs" / "kubeconform_verbose_run.json").read_text())
    report = json.loads(run["stdout"].replace("{tree}", str(manifests.parent)))

    findings = KubeconformScanner().parse_output(report, manifests)

    assert [status["status"] for status in report["resources"]] == [
        "statusSkipped",
        "statusError",
        "statusInvalid",
        "statusValid",
    ]
    assert findings == [_WIDGET, _SERVICE]


def test_a_resource_that_kubeconform_cannot_read_is_named_by_its_manifest(
    tmp_path: Path, git: Callable[..., None]
) -> None:
    """kubeconform writes an empty kind and name for a file that is not YAML, so the finding names
    the manifest alone."""
    manifests = _manifests(tmp_path, git)
    report = {
        "resources": [
            {
                "filename": str(manifests / "app.yaml"),
                "kind": "",
                "name": "",
                "version": "",
                "status": "statusError",
                "msg": "error unmarshalling resource: error converting YAML to JSON",
            }
        ]
    }

    findings = KubeconformScanner().parse_output(report, manifests)

    assert [(finding.location, finding.title) for finding in findings] == [
        ("k8s/app.yaml", "[Kubeconform statusError] k8s/app.yaml could not be validated")
    ]


def test_kubeconform_that_finds_nothing_is_a_clean_scan(
    scanner_fake: ScannerFake, tmp_path: Path, git: Callable[..., None]
) -> None:
    """With no invalid resource, kubeconform writes an empty `resources` list and exits 0."""
    manifests = _manifests(tmp_path, git)
    scanner_fake.script("kubeconform", ToolAnswer(stdout='{\n  "resources": []\n}\n'))

    outcome = run_kubeconform_validation(manifests)

    assert outcome == ScanOutcome("ran", [])


# Files that kubeconform reads in a directory and that are not manifests. kubeconform 0.8.0
# reported each of them as `statusError`, with `missing 'kind' key`, `missing 'apiVersion' key`
# or a YAML error, when it was given their directory.
_NOT_MANIFESTS = {
    "k8s/chart/Chart.yaml": "name: web\nversion: 1.0.0\n",
    "k8s/chart/values.yaml": "replicaCount: 2\nkind: web\nimage:\n  tag: 1.27.0\n",
    "k8s/chart/templates/deploy.yaml": (
        "apiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: {{ .Release.Name }}\n"
    ),
    "k8s/dashboards/board.json": '{"title": "board", "panels": []}\n',
    ".github/workflows/ci.yml": "name: ci\non: push\njobs: {}\n",
    "package.json": '{"name": "web"}\n',
}


def test_kubeconform_reads_only_the_manifests_that_git_lists(
    scanner_fake: ScannerFake, tmp_path: Path, git: Callable[..., None]
) -> None:
    """kubeconform reads each YAML and JSON file of a directory that it is given, and reports
    each file that is not a manifest as a resource that it could not validate. So the adapter
    gives kubeconform the manifests below the target, and no Helm values file, Helm template,
    dashboard, workflow, package file or file that git ignores."""
    manifests = _manifests(tmp_path, git)
    tree = manifests.parent
    ignored = {".gitignore": ".venv/\n", ".venv/lib/pod.yaml": "apiVersion: v1\nkind: Pod\n"}
    for name, text in {**_NOT_MANIFESTS, **ignored}.items():
        (tree / name).parent.mkdir(parents=True, exist_ok=True)
        (tree / name).write_text(text, encoding="utf-8")
    scanner_fake.script("kubeconform", ToolAnswer(stdout='{\n  "resources": []\n}\n'))

    outcome = run_kubeconform_validation(tree)

    assert (outcome, [run.argv for run in scanner_fake.runs]) == (
        ScanOutcome("ran", []),
        [
            [
                "kubeconform",
                "-output",
                "json",
                "-kubernetes-version",
                "master",
                "-strict",
                str(manifests / "app.yaml"),
            ]
        ],
    )


def test_a_target_with_no_manifest_is_not_applicable_and_starts_no_kubeconform(
    scanner_fake: ScannerFake, tmp_path: Path, git: Callable[..., None]
) -> None:
    """A target with no manifest gives kubeconform nothing to validate. The scan is not
    applicable, and kubeconform does not start, so no file of the target becomes a finding."""
    git(tmp_path, "init", "-q")
    for name, text in _NOT_MANIFESTS.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    scanner_fake.script("kubeconform", ToolAnswer(stdout='{\n  "resources": []\n}\n'))

    outcome = run_kubeconform_validation(tmp_path)

    assert (outcome, scanner_fake.runs) == (
        ScanOutcome("not_applicable", [], "No Kubernetes manifest in the target"),
        [],
    )


def test_an_unparseable_yaml_file_is_a_manifest_of_the_target(
    tmp_path: Path, git: Callable[..., None]
) -> None:
    """A YAML file that does not parse and is not a Helm template goes to kubeconform with each
    manifest, and a Helm template stays out (#11303)."""
    tree = tmp_path / "tree"
    manifests = tree / "k8s"
    (manifests / "chart" / "templates").mkdir(parents=True)
    git(tree, "init", "-q")
    (manifests / "app.yaml").write_text(_MANIFESTS, encoding="utf-8")
    broken = manifests / "broken.yaml"
    broken.write_text("bad: [unclosed\n", encoding="utf-8")
    chart = manifests / "chart" / "Chart.yaml"
    chart.write_text(_NOT_MANIFESTS["k8s/chart/Chart.yaml"], encoding="utf-8")
    helm = manifests / "chart" / "templates" / "deploy.yaml"
    helm.write_text(_NOT_MANIFESTS["k8s/chart/templates/deploy.yaml"], encoding="utf-8")

    assert kubernetes_manifests(tree) == [manifests / "app.yaml", broken]


@pytest.mark.parametrize("target", [".", "chart", "chart/templates", "chart/templates/web"])
def test_a_helm_template_of_a_chart_stays_out_for_each_target(
    tmp_path: Path, git: Callable[..., None], target: str
) -> None:
    """A file with `{{` and `}}` below the `templates` directory of a chart is a Helm template,
    also when the target is that directory or a directory below it (#11462)."""
    template = tmp_path / "chart" / "templates" / "web" / "deploy.yaml"
    template.parent.mkdir(parents=True)
    template.write_text(_NOT_MANIFESTS["k8s/chart/templates/deploy.yaml"], encoding="utf-8")
    chart = tmp_path / "chart" / "Chart.yaml"
    chart.write_text(_NOT_MANIFESTS["k8s/chart/Chart.yaml"], encoding="utf-8")
    git(tmp_path, "init", "-q")

    assert kubernetes_manifests(tmp_path / target) == []


@pytest.mark.parametrize(
    ("name", "text"),
    [
        ("templates/broken.yaml", "name: {{ x }}\nbad: [unclosed\n"),
        ("templates/tree/broken.yaml", "name: {{ x }}\nbad: [unclosed\n"),
        ("chart/templates/broken.yaml", "bad: [unclosed\n"),
        ("chart/files/broken.yaml", "name: {{ x }}\nbad: [unclosed\n"),
    ],
    ids=["no-chart", "ancestor", "no-brackets", "other-folder"],
)
def test_a_broken_file_that_is_no_helm_template_is_in_the_set(
    tmp_path: Path, git: Callable[..., None], name: str, text: str
) -> None:
    """A directory named `templates` with no `Chart.yaml` beside it holds no Helm templates, and
    a file of a chart with no `{{` or in another directory is none. So a broken file there goes
    to kubeconform (#11462)."""
    broken = tmp_path / name
    broken.parent.mkdir(parents=True)
    broken.write_text(text, encoding="utf-8")
    (tmp_path / "chart").mkdir(exist_ok=True)
    chart = tmp_path / "chart" / "Chart.yaml"
    chart.write_text(_NOT_MANIFESTS["k8s/chart/Chart.yaml"], encoding="utf-8")
    git(tmp_path, "init", "-q")

    assert kubernetes_manifests(tmp_path) == [broken]


def test_kubeconform_gets_an_unparseable_yaml_file_and_starts_for_it_alone(
    scanner_fake: ScannerFake, tmp_path: Path, git: Callable[..., None]
) -> None:
    """kubeconform reports a YAML file that does not parse as `statusError`. So it gets the file
    beside each manifest, and a target with only such a file is applicable (#11303)."""
    tree = tmp_path / "tree"
    manifests = tree / "k8s"
    manifests.mkdir(parents=True)
    git(tree, "init", "-q")
    (manifests / "app.yaml").write_text(_MANIFESTS, encoding="utf-8")
    broken = manifests / "broken.yaml"
    broken.write_text("bad: [unclosed\n", encoding="utf-8")
    scanner_fake.script("kubeconform", ToolAnswer(stdout='{\n  "resources": []\n}\n'))

    run_kubeconform_validation(manifests)

    assert scanner_fake.runs[0].argv[6:] == [str(manifests / "app.yaml"), str(broken)]

    alone = tmp_path / "alone"
    alone.mkdir()
    git(alone, "init", "-q")
    (alone / "broken.yaml").write_text("bad: [unclosed\n", encoding="utf-8")

    outcome = run_kubeconform_validation(alone)

    assert (outcome, scanner_fake.runs[1].argv[6:]) == (
        ScanOutcome("ran", []),
        [str(alone / "broken.yaml")],
    )


def test_a_large_or_unreadable_yaml_file_goes_to_no_kubeconform(
    tmp_path: Path, git: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    """`is_kubernetes_manifest` and the helper of #11303 read no file that is larger than
    `CONST_MAX_INSPECT_FILE_SIZE_BYTES` or that cannot be read."""
    import devops_cli.security.kubeconform as kubeconform

    git(tmp_path, "init", "-q")
    (tmp_path / "unreadable.yaml").write_text("bad: [unclosed\n", encoding="utf-8")
    (tmp_path / "unreadable.yaml").chmod(0)
    try:
        assert kubernetes_manifests(tmp_path) == []
    finally:
        (tmp_path / "unreadable.yaml").chmod(0o644)
        (tmp_path / "unreadable.yaml").unlink()

    (tmp_path / "large.yaml").write_text("bad: [unclosed and longer than ten bytes\n")
    monkeypatch.setattr(kubeconform, "CONST_MAX_INSPECT_FILE_SIZE_BYTES", 10)

    assert kubernetes_manifests(tmp_path) == []


def test_only_the_yaml_files_that_do_not_parse_and_are_no_helm_template_go_to_kubeconform(
    scanner_fake: ScannerFake, tmp_path: Path, git: Callable[..., None]
) -> None:
    """A YAML file that PyYAML cannot load is no manifest when it composes as correct YAML. Such
    a file, an `mkdocs.yml` with a `!!python/name:` tag, a GitLab CI file with a `!reference` tag
    and a values file with a tab before a comment would become a HIGH finding. Only a file that
    does not compose, or that composes a document with the key `apiVersion`, goes to
    kubeconform (#11303). A file with `{{` under the `templates` directory of a chart is a Helm
    template, and a file with `{{` outside that directory is not one (#11462)."""
    tree = tmp_path / "tree"
    tree.mkdir()
    git(tree, "init", "-q")
    files = {
        "broken.yaml": "bad: [unclosed\n",
        "configmap.yaml": "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: c\ndata:\n  op: =\n",
        "alerts/alert.yaml": "name: {{ x }}\nbroken: [unclosed\n",
        "mkdocs.yml": "site_name: docs\nplugins:\n  - foo: !!python/name:bar.baz\n",
        ".gitlab-ci.yml": (
            "setup:\n  script:\n    - !reference [.setup, script]\n    - echo 'apiVersion: v1'\n"
        ),
        "values.yaml": "replicaCount: 2\t# note\nimage:\n  tag: 1.27.0\n",
        "chart/Chart.yaml": _NOT_MANIFESTS["k8s/chart/Chart.yaml"],
        "chart/templates/deploy.yaml": _NOT_MANIFESTS["k8s/chart/templates/deploy.yaml"],
    }
    for name, text in files.items():
        (tree / name).parent.mkdir(parents=True, exist_ok=True)
        (tree / name).write_text(text, encoding="utf-8")
    scanner_fake.script("kubeconform", ToolAnswer(stdout='{\n  "resources": []\n}\n'))

    run_kubeconform_validation(tree)

    assert sorted(scanner_fake.runs[0].argv[6:]) == sorted(
        [
            str(tree / "broken.yaml"),
            str(tree / "configmap.yaml"),
            str(tree / "alerts" / "alert.yaml"),
        ]
    )


def test_a_missing_kubeconform_is_unavailable_and_runs_no_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """kubeconform is pinned, so its adapter has no hand-written checks: with no kubeconform on
    PATH, the scan is unavailable and has no findings, also for a manifest with no `kind`."""
    no_scanners = tmp_path / "no-scanners"
    no_scanners.mkdir()
    monkeypatch.setenv("PATH", str(no_scanners))
    (tmp_path / "bad.yaml").write_text("apiVersion: apps/v1\nmetadata:\n  name: x\n")

    outcome = run_kubeconform_validation(tmp_path)

    assert outcome == ScanOutcome("unavailable", [], "Binary 'kubeconform' not found on PATH")


def test_kubeconform_passes_extra_schema_locations(
    scanner_fake: ScannerFake, tmp_path: Path, git: Callable[..., None]
) -> None:
    """Extra `schema_locations` are passed as `-schema-location <value>` after `-strict` (#5084)."""
    manifests = _manifests(tmp_path, git)
    scanner_fake.script("kubeconform", ToolAnswer(stdout='{\n  "resources": []\n}\n'))
    catalog = (
        "https://raw.githubusercontent.com/datreeio/CRDs-catalog/"
        "b50f3fbc45169a14b6d2d3f767b32fd96ef4a3fa/"
        "{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json"
    )

    outcome = run_kubeconform_validation(
        manifests,
        schema_locations=("default", catalog),
    )

    assert outcome == ScanOutcome("ran", [])
    assert scanner_fake.runs[0].argv == [
        "kubeconform",
        "-output",
        "json",
        "-kubernetes-version",
        "master",
        "-strict",
        "-schema-location",
        "default",
        "-schema-location",
        catalog,
        str(manifests / "app.yaml"),
    ]


_POD = """apiVersion: v1
kind: Pod
metadata:
  name: web
spec:
  containers:
    - name: web
      image: nginx:1.27.0
"""
_KUSTOMIZATION = (
    "apiVersion: kustomize.config.k8s.io/v1beta1\nkind: Kustomization\nresources: [pod.yaml]\n"
)
_A, _B = "https://schema-a.example", "https://schema-b.example"


@pytest.mark.parametrize(
    ("locations", "expected"),
    [
        pytest.param((), [], id="none"),
        pytest.param((_A,), ["default", _A], id="one"),
        pytest.param((_B, _A), ["default", _B, _A], id="two-in-the-given-order"),
        pytest.param((_A, _A), ["default", _A], id="repeated"),
        pytest.param(("default", _A), ["default", _A], id="default-given-first"),
        pytest.param((_A, "default"), [_A, "default"], id="default-given-last"),
    ],
)
def test_the_default_schema_location_stays_beside_the_given_ones(
    scanner_fake: ScannerFake,
    tmp_path: Path,
    git: Callable[..., None],
    locations: tuple[str, ...],
    expected: list[str],
) -> None:
    """The adapter keeps the place of a given `default`, and puts it first when none is given."""
    manifests = _manifests(tmp_path, git)
    scanner_fake.script("kubeconform", ToolAnswer(stdout='{"resources": []}'))

    run_kubeconform_validation(manifests, schema_locations=locations)

    flags = [part for value in expected for part in ("-schema-location", value)]
    assert scanner_fake.runs[0].argv[6:] == [*flags, str(manifests / "app.yaml")]


def test_a_file_with_only_kustomization_documents_is_no_manifest_of_the_target(
    tmp_path: Path, git: Callable[..., None]
) -> None:
    """The API group decides, not the file name and not the `kind`, which Kustomize does not need."""
    git(tmp_path, "init", "-q")
    files = {
        "kustomization.yaml": _KUSTOMIZATION,
        "base.yaml": _KUSTOMIZATION,
        "no-kind/kustomization.yaml": "apiVersion: kustomize.config.k8s.io/v1beta1\nresources: []\n",
        "pod.yaml": _POD,
        "mixed.yaml": f"{_POD}---\n{_KUSTOMIZATION}",
    }
    for name, text in files.items():
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")

    assert kubernetes_manifests(tmp_path) == [tmp_path / "mixed.yaml", tmp_path / "pod.yaml"]


_CHART = "apiVersion: v2\nname: web\nversion: 1.0.0\n"


def test_a_helm_chart_yaml_is_no_manifest_of_the_target(
    tmp_path: Path, git: Callable[..., None]
) -> None:
    """Helm needs `apiVersion` and no `kind` in `Chart.yaml`. So the adapter leaves the file out,
    and kubeconform gets no file that it cannot validate (#11582)."""
    git(tmp_path, "init", "-q")
    ok = tmp_path / "ok.yaml"
    ok.write_text(
        "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: settings\n", encoding="utf-8"
    )
    chart = tmp_path / "chart" / "Chart.yaml"
    chart.parent.mkdir()
    chart.write_text(_CHART, encoding="utf-8")

    assert kubernetes_manifests(tmp_path) == [ok]


def test_the_kubeconform_command_holds_no_helm_chart_yaml(
    tmp_path: Path, git: Callable[..., None]
) -> None:
    """The command validates the remaining manifest and gives kubeconform no `Chart.yaml`."""
    git(tmp_path, "init", "-q")
    ok = tmp_path / "ok.yaml"
    ok.write_text(
        "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: settings\n", encoding="utf-8"
    )
    chart = tmp_path / "chart" / "Chart.yaml"
    chart.parent.mkdir()
    chart.write_text(_CHART, encoding="utf-8")

    command = KubeconformScanner().build_command(tmp_path)

    assert (str(ok) in command, [item for item in command if item.endswith("Chart.yaml")]) == (
        True,
        [],
    )


def test_a_target_with_only_a_helm_chart_yaml_is_not_applicable(
    tmp_path: Path, git: Callable[..., None]
) -> None:
    """No manifest is left for kubeconform, so the adapter is not applicable."""
    git(tmp_path, "init", "-q")
    chart = tmp_path / "chart" / "Chart.yaml"
    chart.parent.mkdir()
    chart.write_text(_CHART, encoding="utf-8")

    assert KubeconformScanner().is_applicable(tmp_path) == (
        False,
        "No Kubernetes manifest in the target",
    )


def test_a_document_with_api_version_and_no_kind_in_another_file_stays(
    tmp_path: Path, git: Callable[..., None]
) -> None:
    """Only the file name `Chart.yaml` identifies a Helm chart metadata file. A file with another
    name and no `kind` stays a finding (#11582)."""
    git(tmp_path, "init", "-q")
    other = tmp_path / "other.yaml"
    other.write_text("apiVersion: v1\nname: web\n", encoding="utf-8")

    assert kubernetes_manifests(tmp_path) == [other]


def test_a_chart_yaml_that_holds_a_manifest_document_with_a_kind_stays(
    tmp_path: Path, git: Callable[..., None]
) -> None:
    """A `Chart.yaml` that holds a cluster object is a manifest of the target."""
    git(tmp_path, "init", "-q")
    chart = tmp_path / "Chart.yaml"
    chart.write_text(
        "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: settings\n", encoding="utf-8"
    )

    assert kubernetes_manifests(tmp_path) == [chart]


@pytest.mark.parametrize(
    ("documents", "skips"),
    [
        ([_KUSTOMIZATION], "kustomize.config.k8s.io/v1beta1/Kustomization"),
        (
            [_KUSTOMIZATION, _KUSTOMIZATION.replace("v1beta1", "v1alpha1")],
            "kustomize.config.k8s.io/v1beta1/Kustomization,"
            "kustomize.config.k8s.io/v1alpha1/Kustomization",
        ),
    ],
    ids=["one-version", "two-versions"],
)
def test_kubeconform_skips_each_kustomization_document_of_a_mixed_file(
    tmp_path: Path, git: Callable[..., None], documents: list[str], skips: str
) -> None:
    """The Pod of the file stays validated, and `-skip` names each kustomization by its GVK."""
    git(tmp_path, "init", "-q")
    mixed = tmp_path / "mixed.yaml"
    mixed.write_text("---\n".join([_POD, *documents]), encoding="utf-8")

    assert KubeconformScanner().build_command(tmp_path)[6:] == ["-skip", skips, str(mixed)]


@pytest.mark.parametrize(
    "fields",
    [
        "apiVersion: kustomize.config.k8s.io/v1beta1\n",
        'apiVersion: kustomize.config.k8s.io/v1beta1\nkind: "a,Pod"\n',
        'apiVersion: "kustomize.config.k8s.io/v1,Pod,b"\nkind: Kustomization\n',
    ],
    ids=["no-kind", "comma-in-kind", "comma-in-version"],
)
def test_a_kustomization_document_that_skip_cannot_name_is_not_skipped(
    tmp_path: Path, git: Callable[..., None], fields: str
) -> None:
    """kubeconform splits `-skip` at each comma, so `a,Pod` would skip each Pod of the target."""
    git(tmp_path, "init", "-q")
    mixed = tmp_path / "mixed.yaml"
    mixed.write_text(f"{_POD}---\n{fields}", encoding="utf-8")

    assert KubeconformScanner().build_command(tmp_path)[6:] == [str(mixed)]
