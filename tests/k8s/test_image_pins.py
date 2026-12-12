"""The image pins of the Argo CD Applications: rendered, sorted and resolved (#1994)."""

from __future__ import annotations

import copy
import subprocess
import threading
from collections.abc import Callable, Iterator
from importlib.resources import files
from pathlib import Path
from typing import Any

import httpx2
import pytest
import yaml

from devops_cli.dry_run.state import set_dry_run
from devops_cli.exceptions.k8s import ApplicationSourceError, ImagePinError
from devops_cli.http.egress import EgressLevel
from devops_cli.http.entry import http_client
from devops_cli.k8s.environment import EnvironmentTree
from devops_cli.k8s.image_pins import (
    ImagePins,
    collect_image_pins,
    collect_kustomization_pins,
    image_values,
    is_local_registry,
    names_digest,
    names_latest,
    resolve_image,
)
from tests.support.fakes.clock import ClockFake
from tests.support.fakes.http import WebFake
from tests.support.fakes.oci_registry import ANONYMOUS_TOKEN, RegistryFake
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake
from tests.support.fakes.scanners import ScannerFake, ToolAnswer

_CHART_RENDER = files("tests").joinpath("fixtures", "image_pins", "chart_render.yaml")
_DIGESTS = yaml.safe_load(
    files("tests").joinpath("fixtures", "image_pins", "digests.yaml").read_text(encoding="utf-8")
)


def _digest(name: str) -> str:
    """Return the test digest named *name* from `tests/fixtures/image_pins/digests.yaml`."""
    return str(_DIGESTS[name])


_SERVICE = "ghcr.io/example/service"
_LOCAL = "registry.example.svc:5000/team/tool:1.0"
_CHART_ALERTMANAGER_TAG = "quay.io/example/alertmanager:v1.0.0"
_ALERTMANAGER = f"{_CHART_ALERTMANAGER_TAG}@{_digest('alertmanager')}"
_CLOUDFLARED = f"cloudflare/cloudflared:2026.10.4@{_digest('cloudflared')}"
_PRODUCT_PIN = f"ghcr.io/example/product:2.0@{_digest('product')}"
_HUB = "registry-1.docker.io"
_ORIGIN = "https://github.com/example/repo"
_DIGEST = _digest("default")
_ALT_DIGEST = _digest("alt")
_CRAWL4AI = "unclecode/crawl4ai"
_CRAWL4AI_DIGEST = _digest("crawl4ai")
_SEARXNG = "searxng/searxng"
_SEARXNG_DIGEST = _digest("searxng")
_K3S_UPGRADE = "rancher/k3s-upgrade"

_PATH_APPLICATION = """apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: web
  namespace: argocd
spec:
  project: default
  source:
    repoURL: https://github.com/example/repo
    path: k8s/web
  destination:
    namespace: web
"""

_CHART_APPLICATION = """apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: monitoring
  namespace: argocd
spec:
  project: default
  sources:
    - repoURL: https://charts.example.com
      chart: example
      targetRevision: 1.2.3
      helm:
        valueFiles:
          - $values/k8s/example/values.yaml
    - repoURL: https://github.com/example/repo
      ref: values
  destination:
    namespace: monitoring
"""


def _read_kustomize_resources(directory: Path) -> list[str]:
    """Read the YAML manifests listed by `kustomization.yaml` in `directory` recursively."""
    kustomization = yaml.safe_load((directory / "kustomization.yaml").read_text(encoding="utf-8"))
    out: list[str] = []
    for name in kustomization["resources"]:
        target = (directory / name).resolve()
        if (target / "kustomization.yaml").is_file():
            out.extend(_read_kustomize_resources(target))
        elif target.is_dir():
            out.extend(
                path.read_text(encoding="utf-8")
                for path in sorted(target.iterdir())
                if path.is_file() and path.suffix.lower() in {".yaml", ".yml"}
            )
        else:
            out.append(target.read_text(encoding="utf-8"))
    return out


def _apply_fake_image_overrides(node: Any, overrides: dict[str, dict[str, str]]) -> Any:
    """Apply kustomize `images` entries to `image` fields in YAML structures."""
    if isinstance(node, list):
        return [_apply_fake_image_overrides(item, overrides) for item in node]
    if isinstance(node, dict):
        updated: dict[Any, Any] = {}
        for key, value in node.items():
            if key == "image" and isinstance(value, str):
                base_name = value.partition("@")[0]
                last_slash = base_name.rfind("/")
                colon = base_name.rfind(":")
                if colon > last_slash:
                    base_name = base_name[:colon]
                spec = overrides.get(base_name)
                if spec is not None:
                    new_name = spec.get("newName") or spec["name"]
                    tag = f":{spec['newTag']}" if spec.get("newTag") else ""
                    digest = f"@{spec['digest']}" if spec.get("digest") else ""
                    updated[key] = f"{new_name}{tag}{digest}"
                    continue
            updated[key] = _apply_fake_image_overrides(value, overrides)
        return updated
    return node


def _kustomize(call: ProcessCall) -> ProcessAnswer:
    """`kubectl kustomize <directory>` prints each resource that the kustomization of the directory
    lists, applying any `images` overrides, as one YAML stream."""
    directory = Path(call.argv[2])
    kustomization = yaml.safe_load((directory / "kustomization.yaml").read_text(encoding="utf-8"))
    resources = _read_kustomize_resources(directory)
    images = kustomization.get("images") or []
    if not images:
        return ProcessAnswer(stdout="---\n".join(resources))
    overrides = {str(entry["name"]): entry for entry in images}
    docs = [
        _apply_fake_image_overrides(doc, overrides)
        for text in resources
        for doc in yaml.safe_load_all(text)
        if doc is not None
    ]
    return ProcessAnswer(stdout=yaml.safe_dump_all(docs, sort_keys=False))


@pytest.fixture(autouse=True)
def _kustomize_answers(process_fake: ProcessFake) -> Iterator[None]:
    """`kubectl kustomize` answers from the files of the tree, and helm answers from a test. The
    `image-pins` workflow runs the real kubectl and helm over the committed Applications (#5132)."""
    process_fake.answer(("kubectl", "kustomize"), _kustomize)
    process_fake.answer(
        lambda call: "remote.origin.url" in call.argv, ProcessAnswer(stdout=f"{_ORIGIN}.git\n")
    )
    yield


def _env(root: Path) -> EnvironmentTree:
    """The environment tree `k8s` of the repository at `root`."""
    return EnvironmentTree(root / "k8s", root)


def _tree(root: Path, *images: str) -> Path:
    """A repository with a path Application whose Deployment runs `images`, and a chart one."""
    apps = root / "k8s" / "argocd" / "apps"
    apps.mkdir(parents=True)
    (apps / "web.yaml").write_text(_PATH_APPLICATION, encoding="utf-8")
    (apps / "monitoring.yaml").write_text(_CHART_APPLICATION, encoding="utf-8")
    (root / "k8s" / "example").mkdir()
    (root / "k8s" / "example" / "values.yaml").write_text("replicas: 1\n", encoding="utf-8")
    web = root / "k8s" / "web"
    web.mkdir()
    (web / "kustomization.yaml").write_text("resources:\n- deployment.yaml\n", encoding="utf-8")
    containers = "".join(
        f"        - name: c{index}\n          image: {image}\n"
        for index, image in enumerate(images)
    )
    (web / "deployment.yaml").write_text(
        "apiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: web\nspec:\n"
        "  selector:\n    matchLabels:\n      app: web\n  template:\n    metadata:\n"
        f"      labels:\n        app: web\n    spec:\n      containers:\n{containers}",
        encoding="utf-8",
    )
    return root


def _chart_answers(
    process_fake: ProcessFake,
    *,
    returncode: int = 0,
    stderr: str = "",
    alertmanager: str = _ALERTMANAGER,
) -> None:
    """`helm template` writes the canned chart, with two things that the real charts write and that
    PyYAML refuses, which the committed fixture cannot hold (the repository's hooks read it with
    PyYAML): the tab after a value of the `prometheus` chart's Alertmanager StatefulSet, and the
    lone `=` of a CRD schema of `prometheus-operator-crds`. `kubectl kustomize` of the chart's
    output writes it again as YAML that PyYAML reads, which the committed fixture holds.
    `alertmanager` is the image that the value files give the StatefulSet."""
    normalized = _CHART_RENDER.read_text(encoding="utf-8").replace(
        _CHART_ALERTMANAGER_TAG, alertmanager
    )
    rendered = normalized.replace("- apiVersion: v1\n", "- apiVersion: v1\t\n", 1).replace(
        '- "="\n', "- =\n", 1
    )
    stdout = rendered if returncode == 0 else ""
    process_fake.answer(
        ("helm", "template"), ProcessAnswer(returncode=returncode, stdout=stdout, stderr=stderr)
    )
    process_fake.answer(
        lambda call: (
            call.argv[:2] == ("kubectl", "kustomize")
            and (Path(call.argv[2]) / "chart.yaml").is_file()
        ),
        ProcessAnswer(stdout=normalized),
    )


def test_image_values_reads_each_image_scalar_of_the_rendered_objects() -> None:
    """A container, an init container and a WorkflowTemplate step name images; a CRD schema whose
    property is called `image` names none, and a lone `=` does not stop the read."""
    rendered = """apiVersion: apps/v1
kind: Deployment
metadata:
  name: one
spec:
  template:
    spec:
      initContainers:
        - name: init
          image: busybox:1.37
      containers:
        - name: main
          image: ghcr.io/example/main:2.0
---
apiVersion: argoproj.io/v1alpha1
kind: WorkflowTemplate
metadata:
  name: two
spec:
  templates:
    - name: step
      container:
        image: quay.io/example/step:3.0
---
apiVersion: apiextensions.k8s.io/v1
kind: CustomResourceDefinition
metadata:
  name: things.example.com
spec:
  versions:
    - name: v1
      schema:
        openAPIV3Schema:
          properties:
            image:
              type: string
            operator:
              enum:
                - =
"""
    assert image_values(rendered) == [
        "busybox:1.37",
        "ghcr.io/example/main:2.0",
        "quay.io/example/step:3.0",
    ]


def test_image_values_combines_image_and_version_for_operators() -> None:
    """When a Custom Resource separates repository and version into image and version fields,
    image_values combines them into a single reference (#1391)."""
    rendered = """apiVersion: installation.mattermost.com/v1beta1
kind: Mattermost
metadata:
  name: mattermost
spec:
  image: mattermost/mattermost-team-edition
  version: 11.7.11
"""
    assert image_values(rendered) == ["mattermost/mattermost-team-edition:11.7.11"]


def _plan(*, prepare: str, upgrade: str, source: str) -> str:
    """A Plan of system-upgrade-controller in the form of the k3s document "Automated Upgrades".
    `source` is the `version` or the `channel` line of its spec, which comes after its images."""
    return f"""apiVersion: upgrade.cattle.io/v1
kind: Plan
metadata:
  name: agent-plan
  namespace: system-upgrade
spec:
  concurrency: 1
  prepare:
    args:
      - prepare
      - server-plan
    image: {prepare}
  serviceAccountName: system-upgrade
  upgrade:
    image: {upgrade}
  {source}
"""


def _plan_folder(root: Path, source: str) -> Path:
    """A kustomization folder of one Plan whose two images name no tag."""
    folder = root / "k8s" / "system-upgrade"
    folder.mkdir(parents=True)
    (folder / "kustomization.yaml").write_text("resources:\n- plans.yaml\n", encoding="utf-8")
    (folder / "plans.yaml").write_text(
        _plan(prepare=_K3S_UPGRADE, upgrade=_K3S_UPGRADE, source=source), encoding="utf-8"
    )
    return folder


def test_the_command_resolves_the_untagged_image_of_a_plan_by_the_version_of_the_plan(
    tmp_path: Path, web: WebFake, cli: Callable[..., Any]
) -> None:
    """system-upgrade-controller pulls the untagged `upgrade` and `prepare` images of a Plan with
    the tag `spec.version`, each `+` replaced by `-` (#7455)."""
    folder = _plan_folder(tmp_path, "version: v1.37.2+k3s1")
    pin = f"{_K3S_UPGRADE}:v1.37.2-k3s1"
    web.serve(RegistryFake({f"{_HUB}/{pin}": _DIGEST}, host=_HUB))

    result = cli("k8s", "image-pins", str(folder))

    assert (result.exit_code, collect_kustomization_pins(folder)) == (
        0,
        ImagePins(pinned={pin: (str(folder),)}, managed=(), local={}, latest={}),
    )


def test_the_command_refuses_the_untagged_image_of_a_plan_that_follows_a_channel(
    tmp_path: Path, web: WebFake, cli: Callable[..., Any]
) -> None:
    """A Plan with a channel and no version takes the tag that the channel names when it runs, so
    its untagged images name `latest`."""
    folder = _plan_folder(tmp_path, "channel: https://update.k3s.io/v1-release/channels/stable")

    result = cli("k8s", "image-pins", str(folder))

    assert (result.exit_code, web.sent, collect_kustomization_pins(folder)) == (
        1,
        [],
        ImagePins(pinned={}, managed=(), local={}, latest={_K3S_UPGRADE: (str(folder),)}),
    )


def test_an_image_of_a_plan_with_its_own_tag_or_digest_keeps_it() -> None:
    """The controller gives the version of the Plan only to an image that names no tag and no
    digest."""
    tagged = f"{_K3S_UPGRADE}:v1.36.9-k3s1"
    digested = f"{_K3S_UPGRADE}@{_DIGEST}"

    rendered = _plan(prepare=tagged, upgrade=digested, source="version: v1.37.2+k3s1")

    assert image_values(rendered) == [tagged, digested]


@pytest.mark.parametrize(
    ("registry", "local"),
    [
        ("docker.io", False),
        ("ghcr.io", False),
        ("quay.io", False),
        ("registry.k8s.io", False),
        ("localhost:5000", True),
        ("192.0.2.10:5000", True),
        ("[2001:db8::1]:5000", True),
        ("gitea-http:3000", True),
        ("registry.example.svc", True),
        ("registry.registry.svc.cluster.local:5000", True),
        ("registry.local", True),
    ],
)
def test_a_registry_that_only_the_cluster_or_this_host_reaches_is_local(
    registry: str, local: bool
) -> None:
    """An IP address, localhost, a name with no dot, or a name under `.svc`, `.cluster.local` or
    `.local` is a registry that a runner cannot reach."""
    assert is_local_registry(registry) is local


@pytest.mark.parametrize(
    ("image", "latest"),
    [
        ("example/app:latest", True),
        ("example/app", True),
        ("traefik", True),
        ("registry.example.com:5000/team/app", True),
        ("localhost:5000/team/app:latest", True),
        ("example/app:1.0", False),
        ("example/app:latest-alpine", False),
        ("registry.example.com:5000/team/app:1.0", False),
        (f"example/app@{_ALT_DIGEST}", False),
        (f"example/app:latest@{_ALT_DIGEST}", False),
    ],
)
def test_an_image_with_no_digest_and_the_latest_tag_or_no_tag_names_latest(
    image: str, latest: bool
) -> None:
    """The reference grammar gives a reference with no tag the tag `latest`; a digest pins the
    image whatever its tag, and a registry's port is not a tag."""
    assert names_latest(image) is latest


def test_the_pins_are_the_rendered_images_less_the_managed_and_the_local_ones(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A path source renders with kustomize and a chart source with `helm template` and the value
    files of the repository, less its test manifests, which Argo CD does not apply. The image that
    the chart's ImageUpdater names and the image of a cluster-only registry are not pins."""
    root = _tree(tmp_path, _CLOUDFLARED, _SERVICE, _LOCAL)
    _chart_answers(process_fake)

    pins = collect_image_pins(_env(root))

    helm = [call.argv for call in process_fake.calls if call.argv[:2] == ("helm", "template")]
    assert (pins.pinned, pins.managed, pins.local, pins.latest, helm) == (
        {_CLOUDFLARED: ("web",), _ALERTMANAGER: ("monitoring",)},
        (_SERVICE,),
        {_LOCAL: ("web",)},
        {},
        [
            (
                "helm",
                "template",
                "monitoring",
                "example",
                "--repo",
                "https://charts.example.com",
                "--version",
                "1.2.3",
                "--namespace",
                "monitoring",
                "--skip-tests",
                "--values",
                str(root / "k8s" / "example" / "values.yaml"),
            )
        ],
    )


def test_an_image_on_the_latest_tag_is_not_a_pin(tmp_path: Path, process_fake: ProcessFake) -> None:
    """A `latest` tag, no tag, and a `latest` tag of a cluster-only registry name `latest`. The
    untagged image that the chart's ImageUpdater names does not: Image Updater sets its tag."""
    local_latest = "registry.example.svc:5000/team/tool:latest"
    root = _tree(tmp_path, "example/app:latest", "example/plain", _SERVICE, local_latest)
    _chart_answers(process_fake)

    pins = collect_image_pins(_env(root))

    assert (pins.latest, pins.pinned, pins.local) == (
        {"example/app:latest": ("web",), "example/plain": ("web",), local_latest: ("web",)},
        {_ALERTMANAGER: ("monitoring",)},
        {},
    )


def test_a_value_file_that_sets_the_latest_tag_names_a_latest_image(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A tag that a chart's value file sets is in the render, which a check of the raw files does
    not see."""
    root = _tree(tmp_path, _CLOUDFLARED)
    _chart_answers(process_fake, alertmanager="quay.io/example/alertmanager:latest")

    pins = collect_image_pins(_env(root))

    assert (pins.latest, pins.pinned) == (
        {"quay.io/example/alertmanager:latest": ("monitoring",)},
        {_CLOUDFLARED: ("web",)},
    )


def _chart_values(root: Path, values: str) -> None:
    """Give the value file of the chart Application of `_tree` the text `values`."""
    (root / "k8s" / "example" / "values.yaml").write_text(values, encoding="utf-8")


def test_a_chart_default_image_needs_no_digest(tmp_path: Path, process_fake: ProcessFake) -> None:
    """The chart version fixes an image whose tag no value of its source names (#7963)."""
    root = _tree(tmp_path, _CLOUDFLARED)
    _chart_values(root, "replicas: 1\nimage:\n  tag: v9.9.9\n")
    _chart_answers(process_fake, alertmanager=_CHART_ALERTMANAGER_TAG)

    pins = collect_image_pins(_env(root))

    assert (pins.pinned, pins.unpinned, pins.chart_versioned) == (
        {_CLOUDFLARED: ("web",), _CHART_ALERTMANAGER_TAG: ("monitoring",)},
        {},
        {_CHART_ALERTMANAGER_TAG: ("monitoring",)},
    )


@pytest.mark.parametrize(
    ("values", "image"),
    [
        ("image:\n  tag: v1.0.0\n", _CHART_ALERTMANAGER_TAG),
        ("image:\n  tag: 1.0.0\n", _CHART_ALERTMANAGER_TAG),
        ('image:\n  tag: "28.4.0"\n  rootless: true\n', "quay.io/example/gitea:28.4.0-rootless"),
        (f"sidecars:\n  - image: {_CHART_ALERTMANAGER_TAG}\n", _CHART_ALERTMANAGER_TAG),
    ],
    ids=["tag", "tag-without-v", "tag-before-suffix", "whole-reference"],
)
def test_a_chart_image_whose_tag_a_value_names_needs_a_digest(
    tmp_path: Path, process_fake: ProcessFake, values: str, image: str
) -> None:
    """A value file that names the tag moves the image, so it names a digest too (#7963)."""
    root = _tree(tmp_path, _CLOUDFLARED)
    _chart_values(root, values)
    _chart_answers(process_fake, alertmanager=image)

    pins = collect_image_pins(_env(root))

    assert (pins.unpinned, pins.chart_versioned) == ({image: ("monitoring",)}, {})


def test_a_path_source_needs_a_digest_for_a_chart_default_image(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A manifest of the tree that names the image moves it, whatever a chart also runs (#7963)."""
    root = _tree(tmp_path, _CHART_ALERTMANAGER_TAG)
    _chart_answers(process_fake, alertmanager=_CHART_ALERTMANAGER_TAG)

    pins = collect_image_pins(_env(root))

    assert (pins.unpinned, pins.chart_versioned) == (
        {_CHART_ALERTMANAGER_TAG: ("monitoring", "web")},
        {},
    )


def test_a_chart_that_does_not_render_stops_the_check_with_helms_error(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A failed render is not an empty list of images."""
    root = _tree(tmp_path, _CLOUDFLARED)
    _chart_answers(process_fake, returncode=1, stderr="Error: chart example 1.2.3 not found\n")

    with pytest.raises(ImagePinError) as caught:
        collect_image_pins(_env(root))

    assert caught.value.message == (
        "helm template monitoring failed: Error: chart example 1.2.3 not found"
    )


def _oci_tree(root: Path, registry: str) -> Path:
    """The tree of `_tree` with one pinned image, and the chart of Application `monitoring` in the
    OCI registry path `registry`, which Argo CD writes as a `repoURL` with no scheme."""
    _tree(root, _CLOUDFLARED)
    chart_app = root / "k8s" / "argocd" / "apps" / "monitoring.yaml"
    chart_app.write_text(
        chart_app.read_text(encoding="utf-8").replace("https://charts.example.com", registry),
        encoding="utf-8",
    )
    return root


@pytest.mark.parametrize(
    "registry", ["registry.example.com/charts", "registry.example.com:5000/charts"]
)
def test_a_chart_of_an_oci_registry_renders_by_its_oci_reference(
    tmp_path: Path, process_fake: ProcessFake, registry: str
) -> None:
    """Helm reads `--repo` as an http or https chart repository only, so the chart of a registry
    path, with a port or with none, is named by its `oci://` reference. The release, the version,
    the namespace and the value file of the ref source are those of an https chart repository, and
    the image of the render is a pin."""
    root = _oci_tree(tmp_path, registry)
    _chart_answers(process_fake)

    pins = collect_image_pins(_env(root))

    helm = [call.argv for call in process_fake.calls if call.argv[:2] == ("helm", "template")]
    assert (pins.pinned, helm) == (
        {_CLOUDFLARED: ("web",), _ALERTMANAGER: ("monitoring",)},
        [
            (
                "helm",
                "template",
                "monitoring",
                f"oci://{registry}/example",
                "--version",
                "1.2.3",
                "--namespace",
                "monitoring",
                "--skip-tests",
                "--values",
                str(root / "k8s" / "example" / "values.yaml"),
            )
        ],
    )


def test_a_chart_of_an_oci_registry_that_does_not_render_stops_the_check_with_helms_error(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Helm names the reference that the registry does not hold. The check gives that error as it
    gives the error of an https chart repository."""
    root = _oci_tree(tmp_path, "registry.example.com/charts")
    error = (
        'Error: failed to perform "FetchReference" on source: '
        "registry.example.com/charts/example:1.2.3: not found"
    )
    _chart_answers(process_fake, returncode=1, stderr=f"{error}\n")

    with pytest.raises(ImagePinError) as caught:
        collect_image_pins(_env(root))

    assert (caught.value.message, caught.value.error_code, caught.value.exit_code) == (
        f"helm template monitoring failed: {error}",
        "K8S_IMAGE_PIN_ERROR",
        1,
    )


def _resolve(*images: str) -> list[tuple[str, str, str | None, str | None]]:
    with http_client(EgressLevel.PUBLIC) as client:
        resolutions = [resolve_image(image, ("app",), client, timeout=5.0) for image in images]
    return [(r.image, r.registry, r.digest, r.error) for r in resolutions]


def test_each_image_resolves_to_its_digest_or_to_the_resolvers_error(web: WebFake) -> None:
    """The error line names the cause: a missing tag, a missing repository, or a registry that
    refuses an anonymous client. A Docker Hub image is read at the Docker Hub registry host, and
    its registry is `docker.io`."""
    web.serve(RegistryFake({f"{_HUB}/library/traefik:v3.7.16": _DIGEST}, host=_HUB))
    web.serve(RegistryFake({"ghcr.io/example/service:1.0": _DIGEST}))
    web.serve(RegistryFake({}, host="quay.io"))
    web.serve(RegistryFake({}, host="gcr.io", anonymous=False))

    assert _resolve(
        "traefik:v3.7.16",
        "ghcr.io/example/service:1.0",
        "ollama/ollama:0.0.0-does-not-exist",
        "quay.io/argoproj/argocd:v0.0.0-missing",
        "gcr.io/example/private:1.0",
    ) == [
        ("traefik:v3.7.16", "docker.io", _DIGEST, None),
        ("ghcr.io/example/service:1.0", "ghcr.io", _DIGEST, None),
        (
            "ollama/ollama:0.0.0-does-not-exist",
            "docker.io",
            None,
            "The registry gives no manifest for ollama/ollama:0.0.0-does-not-exist (HTTP 404).",
        ),
        (
            "quay.io/argoproj/argocd:v0.0.0-missing",
            "quay.io",
            None,
            "The registry gives no manifest for quay.io/argoproj/argocd:v0.0.0-missing (HTTP 404).",
        ),
        (
            "gcr.io/example/private:1.0",
            "gcr.io",
            None,
            "The registry of gcr.io/example/private:1.0 gives no anonymous pull token, so reading "
            "it needs credentials (HTTP 401).",
        ),
    ]


def test_an_image_with_a_tag_and_a_digest_is_a_pin_that_resolves_by_its_digest(
    tmp_path: Path, process_fake: ProcessFake, web: WebFake
) -> None:
    """The Crawl4AI image names a release tag and the digest of its index (#3884). It is a pin, not
    a `latest` image, and the registry is asked for the manifest of the digest."""
    image = f"{_CRAWL4AI}:0.9.5@{_CRAWL4AI_DIGEST}"
    _chart_answers(process_fake)
    web.serve(RegistryFake({f"{_HUB}/{_CRAWL4AI}:{_CRAWL4AI_DIGEST}": _CRAWL4AI_DIGEST}, host=_HUB))

    pins = collect_image_pins(_env(_tree(tmp_path, image)))

    assert (pins.pinned[image], pins.latest, _resolve(image)) == (
        ("web",),
        {},
        [(image, "docker.io", _CRAWL4AI_DIGEST, None)],
    )


def test_the_render_pools_of_the_image_pins_follow_the_render_worker_count(
    tmp_path: Path, process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The renders of the collect and of the write run in pools that `render_worker_count()` sizes.
    The resolve waits on the registries, so its pool keeps 8 workers on any CPU count (#8002)."""
    from devops_cli.k8s import image_pins as image_pins_module
    from devops_cli.telemetry import ContextPropagatingThreadPoolExecutor

    sizes: list[int] = []

    class RecordingPool(ContextPropagatingThreadPoolExecutor):
        """A real pool that records the size it was asked for."""

        def __init__(self, max_workers: int | None = None) -> None:
            sizes.append(max_workers or 0)
            super().__init__(max_workers=max_workers)

    monkeypatch.setattr(image_pins_module, "render_worker_count", lambda: 2)
    monkeypatch.setattr(image_pins_module, "ThreadPoolExecutor", RecordingPool)
    _chart_answers(process_fake)
    env = _env(_tree(tmp_path / "repo", _PRODUCT_PIN))

    collect_image_pins(env)
    image_pins_module.write_application_renders(env, tmp_path / "work")
    with http_client(EgressLevel.PUBLIC) as client:
        image_pins_module.resolve_image_pins(
            ImagePins(pinned={}, managed=(), local={}, latest={}), client, timeout=5.0
        )

    assert sizes == [2, 2, 8]


@pytest.mark.parametrize("entry", ["collect_image_pins", "write_application_renders"])
def test_a_failed_render_stops_the_queued_renders(
    tmp_path: Path, process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch, entry: str
) -> None:
    """The first render that fails ends the run while an earlier render still runs: the queued
    renders do not start. `Executor.map` cancels them only when its iterator reaches the failed
    result in input order, so they would go on while render 0 runs (#8504)."""
    from devops_cli.exceptions.k8s import KubernetesContextError
    from devops_cli.k8s import image_pins as image_pins_module

    names = [f"app{index:02d}" for index in range(10)]
    apps = tmp_path / "k8s" / "argocd" / "apps"
    apps.mkdir(parents=True)
    for name in names:
        (apps / f"{name}.yaml").write_text(
            _PATH_APPLICATION.replace("name: web", f"name: {name}").replace(
                "k8s/web", f"k8s/{name}"
            ),
            encoding="utf-8",
        )
        (tmp_path / "k8s" / name).mkdir()
        (tmp_path / "k8s" / name / "kustomization.yaml").write_text(
            "resources: []\n", encoding="utf-8"
        )
    rendered: list[str] = []
    last_rendered = threading.Event()

    def kustomize(call: ProcessCall) -> ProcessAnswer:
        name = Path(call.argv[2]).name
        if name == names[0]:
            # The first render holds one worker until the last render starts, or 0.5 s pass.
            last_rendered.wait(0.5)
        elif name == names[1]:
            return ProcessAnswer(returncode=1, stderr="accumulating resources failed")
        else:
            rendered.append(name)
            threading.Event().wait(0.02)
            if name == names[-1]:
                last_rendered.set()
        return ProcessAnswer(stdout="")

    process_fake.answer(("kubectl", "kustomize"), kustomize)
    monkeypatch.setattr(image_pins_module, "render_worker_count", lambda: 2)
    env = _env(tmp_path)

    with pytest.raises(KubernetesContextError, match="accumulating resources failed"):
        if entry == "collect_image_pins":
            collect_image_pins(env)
        else:
            image_pins_module.write_application_renders(env, tmp_path / "work")

    assert names[-1] not in rendered


def test_an_image_with_a_registry_host_a_date_tag_and_a_digest_resolves_by_its_digest(
    tmp_path: Path, process_fake: ProcessFake, web: WebFake
) -> None:
    """The SearXNG image names Docker Hub in full and a date tag with a commit (#3924). It is a
    pin, and the registry is asked for the manifest of the digest."""
    image = f"docker.io/{_SEARXNG}:2026.10.23-629368e40@{_SEARXNG_DIGEST}"
    _chart_answers(process_fake)
    web.serve(RegistryFake({f"{_HUB}/{_SEARXNG}:{_SEARXNG_DIGEST}": _SEARXNG_DIGEST}, host=_HUB))

    pins = collect_image_pins(_env(_tree(tmp_path, image)))

    assert (pins.pinned[image], pins.latest, _resolve(image)) == (
        ("web",),
        {},
        [(image, "docker.io", _SEARXNG_DIGEST, None)],
    )


def test_each_image_resolves_as_an_anonymous_client(web: WebFake) -> None:
    """The cluster pulls without credentials. The first request of a pin has no `Authorization`
    header, and the only one sent later is the anonymous token that the registry gave."""
    cloudflared_tag = "cloudflare/cloudflared:2026.10.4"
    web.serve(RegistryFake({f"{_HUB}/{cloudflared_tag}": _DIGEST}, host=_HUB))

    _resolve(cloudflared_tag)

    assert [(r.method, r.url.path, r.headers.get("authorization")) for r in web.sent] == [
        ("HEAD", "/v2/cloudflare/cloudflared/manifests/2026.10.4", None),
        ("GET", "/token", None),
        ("HEAD", "/v2/cloudflare/cloudflared/manifests/2026.10.4", f"Bearer {ANONYMOUS_TOKEN}"),
    ]


def test_a_manifest_with_no_digest_does_not_resolve(web: WebFake) -> None:
    """A reply of 200 alone is not a resolved image."""
    web.respond("HEAD", "https://quay.io/v2/example/alertmanager/manifests/v1.0.0", 200)

    assert _resolve(_CHART_ALERTMANAGER_TAG) == [
        (
            _CHART_ALERTMANAGER_TAG,
            "quay.io",
            None,
            f"The registry reply for {_CHART_ALERTMANAGER_TAG} names no digest.",
        )
    ]


def test_a_registry_that_does_not_answer_is_an_error_of_the_pin(web: WebFake) -> None:
    """A lost connection fails one pin with its text, and not the whole run with a traceback."""
    web.fail(
        "https://quay.io/v2/example/alertmanager/manifests/v1.0.0",
        httpx2.ReadTimeout("The read operation timed out"),
    )

    [(_, _, digest, error)] = _resolve(_CHART_ALERTMANAGER_TAG)

    assert (digest, error) == (None, "The read operation timed out")


def _serve_registries(web: WebFake) -> None:
    cloudflared_digest = _digest("cloudflared")
    alertmanager_digest = _digest("alertmanager")
    web.serve(
        RegistryFake(
            {f"{_HUB}/cloudflare/cloudflared:{cloudflared_digest}": cloudflared_digest}, host=_HUB
        )
    )
    web.serve(
        RegistryFake(
            {f"quay.io/example/alertmanager:{alertmanager_digest}": alertmanager_digest},
            host="quay.io",
        )
    )


def test_the_command_resolves_a_chart_default_image_and_says_it_has_no_digest(
    tmp_path: Path,
    web: WebFake,
    process_fake: ProcessFake,
    cli: Callable[..., Any],
) -> None:
    """An accepted chart default is resolved by its tag and named, so the exception is visible
    (#7963)."""
    root = _tree(tmp_path, _CLOUDFLARED)
    _chart_answers(process_fake, alertmanager=_CHART_ALERTMANAGER_TAG)
    cloudflared = _digest("cloudflared")
    web.serve(
        RegistryFake({f"{_HUB}/cloudflare/cloudflared:{cloudflared}": cloudflared}, host=_HUB)
    )
    web.serve(RegistryFake({"quay.io/example/alertmanager:v1.0.0": _DIGEST}, host="quay.io"))

    result = cli("k8s", "image-pins", "--k8s-dir", str(root / "k8s"))

    assert (
        result.exit_code,
        "1 chart image(s) have no digest and pass: no value names the tag, so the chart version "
        f"fixes the image: {_CHART_ALERTMANAGER_TAG}" in " ".join(result.output.split()),
    ) == (0, True), result.output


def test_the_command_reports_each_pin_and_passes_when_each_resolves(
    tmp_path: Path,
    web: WebFake,
    process_fake: ProcessFake,
    cli: Callable[..., Any],
) -> None:
    """The managed and the local images are named, and are not resolved. Every request to a
    manifest is a HEAD, and none goes to `docker.io`, which redirects to the web site."""
    root = _tree(tmp_path, _CLOUDFLARED, _SERVICE, _LOCAL)
    _chart_answers(process_fake)
    _serve_registries(web)

    result = cli("k8s", "image-pins", "--k8s-dir", str(root / "k8s"))

    manifests = [r for r in web.sent if "/manifests/" in r.url.path]
    assert (
        result.exit_code,
        sorted({r.url.host for r in web.sent}),
        {r.method for r in manifests},
        "Each of the 2 image(s) that the Argo CD Applications pin resolves" in result.output,
        f"so they are not pins: {_SERVICE}" in " ".join(result.output.split()),
        _LOCAL in result.output,
    ) == (0, ["quay.io", _HUB], {"HEAD"}, True, True, True)


def test_the_command_follows_the_redirect_of_a_registry_to_its_storage(
    tmp_path: Path,
    web: WebFake,
    process_fake: ProcessFake,
    cli: Callable[..., Any],
) -> None:
    """registry.k8s.io answers a manifest request with HTTP 307 to the host that stores the image."""
    tool_digest = _digest("tool")
    alertmanager_digest = _digest("alertmanager")
    image = f"registry.k8s.io/example/tool:v1.0.0@{tool_digest}"
    root = _tree(tmp_path, image)
    _chart_answers(process_fake)
    web.redirect(
        f"https://registry.k8s.io/v2/example/tool/manifests/{tool_digest}",
        f"https://storage.example.com/v2/example/tool/manifests/{tool_digest}",
        status=307,
    )
    web.serve(
        RegistryFake(
            {f"quay.io/example/alertmanager:{alertmanager_digest}": alertmanager_digest},
            host="quay.io",
        )
    )
    web.answer(
        f"https://storage.example.com/v2/example/tool/manifests/{tool_digest}",
        200,
        method="HEAD",
        headers={"docker-content-digest": tool_digest},
    )

    result = cli("k8s", "image-pins", "--k8s-dir", str(root / "k8s"))

    assert (result.exit_code, f"registry.k8s.io  {tool_digest}" in result.output) == (0, True)


def test_the_command_fails_on_an_image_that_its_registry_does_not_hold(
    tmp_path: Path,
    web: WebFake,
    process_fake: ProcessFake,
    cli: Callable[..., Any],
) -> None:
    """The error names the image, its Applications, its registry and the resolver's error."""
    missing = f"ollama/ollama:0.0.0-does-not-exist@{_digest('ollama')}"
    alertmanager_digest = _digest("alertmanager")
    root = _tree(tmp_path, missing)
    _chart_answers(process_fake)
    web.serve(RegistryFake({}, host=_HUB))
    web.serve(
        RegistryFake(
            {f"quay.io/example/alertmanager:{alertmanager_digest}": alertmanager_digest},
            host="quay.io",
        )
    )

    result = cli("k8s", "image-pins", "--k8s-dir", str(root / "k8s"))

    assert (
        result.exit_code,
        "1 image(s) that the Argo CD Applications pin do not resolve: "
        f"{missing} (Application web, registry docker.io): "
        f"The registry gives no manifest for {missing} (HTTP 404)."
        in " ".join(result.output.split()),
    ) == (1, True)


def test_the_command_refuses_an_image_on_the_latest_tag_and_resolves_nothing(
    tmp_path: Path,
    web: WebFake,
    process_fake: ProcessFake,
    cli: Callable[..., Any],
) -> None:
    """The error names each `latest` image and its Applications. No image is resolved, so the
    refused check sends no request."""
    root = _tree(tmp_path, "example/app:latest", _CLOUDFLARED)
    _chart_answers(process_fake)

    result = cli("k8s", "image-pins", "--k8s-dir", str(root / "k8s"))

    assert (
        result.exit_code,
        web.sent,
        "1 image(s) that the Argo CD Applications name use the latest tag and no digest, so each "
        "pull can get a different image. Set a version tag or a digest: "
        "example/app:latest (Application web)" in " ".join(result.output.split()),
    ) == (1, [], True)


def test_a_dry_run_renders_and_resolves_nothing(
    tmp_path: Path,
    web: WebFake,
    process_fake: ProcessFake,
    cli: Callable[..., Any],
) -> None:
    """The renders are planned, not run, and no request goes to a registry. The output names the
    request that a run sends for each image."""
    root = _tree(tmp_path, _CLOUDFLARED)
    _chart_answers(process_fake)

    try:
        result = cli("k8s", "image-pins", "--k8s-dir", str(root / "k8s"), "--dry-run")
    finally:
        set_dry_run(False)

    assert (
        result.exit_code,
        web.sent,
        "HEAD https://<registry>/v2/<repository>/manifests/<reference>"
        in " ".join(result.output.split()),
    ) == (0, [], True)


def test_a_dry_run_plans_the_command_of_a_chart_of_an_oci_registry_and_renders_nothing(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A dry run pulls no chart from the registry: the `helm template` command of the chart is a
    planned command, which the process runner prints and does not start. So the image that the
    render of the chart names is no pin of the run."""
    root = _oci_tree(tmp_path, "registry.example.com/charts")
    _chart_answers(process_fake)

    set_dry_run(True)
    try:
        pins = collect_image_pins(_env(root))
    finally:
        set_dry_run(False)

    assert (pins.planned, pins.pinned) == (
        (
            (
                "helm",
                "template",
                "monitoring",
                "oci://registry.example.com/charts/example",
                "--version",
                "1.2.3",
                "--namespace",
                "monitoring",
                "--skip-tests",
                "--values",
                str(root / "k8s" / "example" / "values.yaml"),
            ),
        ),
        {},
    )


_PRODUCT = "https://github.com/example/product"

_FOREIGN_PATH_APPLICATION = f"""apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: devops
  namespace: argocd
spec:
  project: default
  source:
    repoURL: {_PRODUCT}
    targetRevision: main
    path: k8s/devops
  destination:
    namespace: devops
"""

_TWO_REF_APPLICATION = f"""apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: monitoring
  namespace: argocd
spec:
  project: default
  sources:
    - repoURL: https://charts.example.com
      chart: example
      targetRevision: 1.2.3
      helm:
        valueFiles:
          - $values/k8s/example/values.yaml
          - $product/k8s/devops/monitoring/rules-values.yaml
    - repoURL: {_ORIGIN}
      targetRevision: main
      ref: values
    - repoURL: {_PRODUCT}.git
      targetRevision: main
      ref: product
  destination:
    namespace: monitoring
"""


def _product_files(checkout: Path, image: str) -> None:
    """The files of the product repository at its revision: a kustomization of one Deployment,
    and a values file of the rules."""
    base = checkout / "k8s" / "devops"
    (base / "monitoring").mkdir(parents=True)
    (base / "kustomization.yaml").write_text("resources:\n- deployment.yaml\n", encoding="utf-8")
    (base / "deployment.yaml").write_text(
        f"apiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: service\nspec:\n  template:\n"
        f"    spec:\n      containers:\n        - name: service\n          image: {image}\n",
        encoding="utf-8",
    )
    (base / "monitoring" / "rules-values.yaml").write_text("rules: {}\n", encoding="utf-8")


def _serve_product(process_fake: ProcessFake, image: str) -> list[ProcessCall]:
    """git fetches the product repository: `git init` makes the folder and the fetch writes its
    files. The fetch calls are returned as the fake records them."""
    fetches: list[ProcessCall] = []

    def fetch(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        fetches.append(call)
        _product_files(Path(call.argv[2]), image)
        return subprocess.CompletedProcess(list(call.argv), 0, "", "")

    def init(call: ProcessCall) -> subprocess.CompletedProcess[str]:
        Path(call.argv[-1]).mkdir(parents=True)
        return subprocess.CompletedProcess(list(call.argv), 0, "", "")

    process_fake.answer(("git", "init"), ProcessAnswer(side_effect=init))
    process_fake.answer(
        lambda call: call.argv[:1] == ("git",) and "fetch" in call.argv,
        ProcessAnswer(side_effect=fetch),
    )
    return fetches


def test_a_source_of_another_public_repository_is_fetched_once_at_its_revision(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """An infra repo names the product base of another repository and a second ref on it, as
    Application `devops` and Application `prometheus` do in the infra repo (#5131). The origin reads
    the checkout, and the other repository is fetched once, at `main`, after `--end-of-options`."""
    root = _tree(tmp_path, _CLOUDFLARED)
    apps = root / "k8s" / "argocd" / "apps"
    (apps / "devops.yaml").write_text(_FOREIGN_PATH_APPLICATION, encoding="utf-8")
    (apps / "monitoring.yaml").write_text(_TWO_REF_APPLICATION, encoding="utf-8")
    _chart_answers(process_fake)
    fetches = _serve_product(process_fake, _PRODUCT_PIN)

    pins = collect_image_pins(_env(root))

    [helm] = [call.argv for call in process_fake.calls if call.argv[:2] == ("helm", "template")]
    [fetch] = fetches
    checkout = Path(fetch.argv[2])
    assert (
        pins.pinned,
        fetch.argv[-3:],
        helm[-4:],
    ) == (
        {
            _CLOUDFLARED: ("web",),
            _ALERTMANAGER: ("monitoring",),
            _PRODUCT_PIN: ("devops",),
        },
        ("--end-of-options", _PRODUCT, "main"),
        (
            "--values",
            str(root / "k8s" / "example" / "values.yaml"),
            "--values",
            str(checkout / "k8s" / "devops" / "monitoring" / "rules-values.yaml"),
        ),
    )


def test_a_source_that_is_not_an_https_repository_is_not_fetched(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Only an https repository is fetched: a `file://` or an `ext::` URL could read the host or
    run a command."""
    root = _tree(tmp_path, _CLOUDFLARED)
    apps = root / "k8s" / "argocd" / "apps"
    (apps / "devops.yaml").write_text(
        _FOREIGN_PATH_APPLICATION.replace(_PRODUCT, "file:///srv/product"), encoding="utf-8"
    )
    _chart_answers(process_fake)

    with pytest.raises(ApplicationSourceError) as caught:
        collect_image_pins(_env(root))

    assert (caught.value.message, [c for c in process_fake.calls if "fetch" in c.argv]) == (
        f"The git source file:///srv/product is not the origin {_ORIGIN} and not an https "
        "repository, so it is not fetched.",
        [],
    )


def test_a_dry_run_lists_the_fetch_of_another_repository_and_runs_none(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    root = _tree(tmp_path, _CLOUDFLARED)
    (root / "k8s" / "argocd" / "apps" / "devops.yaml").write_text(
        _FOREIGN_PATH_APPLICATION, encoding="utf-8"
    )
    _chart_answers(process_fake)

    set_dry_run(True)
    try:
        pins = collect_image_pins(_env(root))
    finally:
        set_dry_run(False)

    fetches = [command for command in pins.planned if "fetch" in command]
    assert (
        [command[-3:] for command in fetches],
        [c.argv for c in process_fake.calls if c.argv[:1] == ("git",) and "fetch" in c.argv],
        "devops" in {app for apps in pins.pinned.values() for app in apps},
        pins.fetches,
    ) == (
        [("--end-of-options", _PRODUCT, "main")],
        [],
        False,
        tuple(c for c in pins.planned if c[0] == "git"),
    )


def test_dry_run_command_prints_planned_fetch_before_resolve_line(
    tmp_path: Path,
    web: WebFake,
    process_fake: ProcessFake,
    cli: Callable[..., Any],
) -> None:
    """`devops k8s image-pins --dry-run` prints each planned fetch of another repository before the
    dry-run info line, runs no fetch, and does not reprint chart commands from `planned` (#7372)."""
    root = _tree(tmp_path, _CLOUDFLARED)
    (root / "k8s" / "argocd" / "apps" / "devops.yaml").write_text(
        _FOREIGN_PATH_APPLICATION, encoding="utf-8"
    )
    _chart_answers(process_fake)

    try:
        result = cli("k8s", "image-pins", "--k8s-dir", str(root / "k8s"), "--dry-run")
    finally:
        set_dry_run(False)

    joined = " ".join(result.output.split())
    fetch_calls = [call.argv for call in process_fake.calls if "fetch" in call.argv]
    assert (
        result.exit_code,
        web.sent,
        fetch_calls,
        "Would run command:" in joined
        and "git" in joined
        and "fetch" in joined
        and _PRODUCT in joined,
        joined.index(_PRODUCT)
        < joined.index("HEAD https://<registry>/v2/<repository>/manifests/<reference>"),
        "Would run command: helm template" in joined,
    ) == (0, [], [], True, True, False)


def test_dry_run_command_prints_no_fetch_for_origin_only_tree(
    tmp_path: Path,
    web: WebFake,
    process_fake: ProcessFake,
    cli: Callable[..., Any],
) -> None:
    """When every source belongs to the origin, the dry run prints no fetch line (#7372)."""
    root = _tree(tmp_path, _CLOUDFLARED)
    _chart_answers(process_fake)

    try:
        result = cli("k8s", "image-pins", "--k8s-dir", str(root / "k8s"), "--dry-run")
    finally:
        set_dry_run(False)

    assert (result.exit_code, "fetch" in result.output) == (0, False)


def test_a_kustomization_folder_renders_in_place_of_the_applications(
    tmp_path: Path,
    web: WebFake,
    cli: Callable[..., Any],
) -> None:
    """`devops k8s image-pins k8s/devops` renders the product base alone, with no Application and
    no environment tree, and names the folder as the Application of each image."""
    product_digest = _digest("product")
    _product_files(tmp_path, _PRODUCT_PIN)
    web.serve(RegistryFake({f"ghcr.io/example/product:{product_digest}": product_digest}))
    base = tmp_path / "k8s" / "devops"

    result = cli("k8s", "image-pins", str(base))

    assert (
        result.exit_code,
        "Each of the 1 image(s) that the Argo CD Applications pin resolves" in result.output,
        collect_kustomization_pins(base).pinned,
    ) == (0, True, {_PRODUCT_PIN: (str(base),)})


def test_managed_names_a_repository_whose_tag_the_deploy_sets(
    tmp_path: Path, web: WebFake, cli: Callable[..., Any]
) -> None:
    """The product base names its own images with no tag, because Image Updater of the infra repo
    sets them. The folder holds no `ImageUpdater` object, so `--managed` names such a repository:
    the command does not refuse or resolve its images, and it names the repository (#5131)."""
    _product_files(tmp_path, _SERVICE)
    base = tmp_path / "k8s" / "devops"

    refused = cli("k8s", "image-pins", str(base))
    result = cli("k8s", "image-pins", str(base), "--managed", _SERVICE)

    assert (
        refused.exit_code,
        result.exit_code,
        web.sent,
        f"so they are not pins: {_SERVICE}" in " ".join(result.output.split()),
    ) == (1, 0, [], True)


def test_the_command_refuses_a_fixed_tag_with_no_digest_and_resolves_nothing(
    tmp_path: Path,
    web: WebFake,
    process_fake: ProcessFake,
    cli: Callable[..., Any],
) -> None:
    """A third-party image with a fixed tag and no sha256 digest fails before resolving any
    image, and names the image, its Application, and the missing digest without claiming latest
    (#6067)."""
    image = "example.com/team/app:1.2.3"
    root = _tree(tmp_path, image)
    _chart_answers(process_fake)

    result = cli("k8s", "image-pins", "--k8s-dir", str(root / "k8s"))
    joined = " ".join(result.output.split())

    assert (
        result.exit_code,
        web.sent,
        image in joined,
        "Application web" in joined,
        "digest" in joined.lower(),
        "latest tag" in joined.lower(),
    ) == (1, [], True, True, True, False)


def test_the_command_passes_for_a_fixed_tag_with_a_digest(
    tmp_path: Path,
    web: WebFake,
    process_fake: ProcessFake,
    cli: Callable[..., Any],
) -> None:
    """A third-party image naming a tag and its sha256 digest resolves and passes (#6067)."""
    app_digest = _digest("app")
    alertmanager_digest = _digest("alertmanager")
    image = f"example.com/team/app:1.2.3@{app_digest}"
    root = _tree(tmp_path, image)
    _chart_answers(process_fake)
    web.serve(RegistryFake({f"example.com/team/app:{app_digest}": app_digest}, host="example.com"))
    web.serve(
        RegistryFake(
            {f"quay.io/example/alertmanager:{alertmanager_digest}": alertmanager_digest},
            host="quay.io",
        )
    )

    result = cli("k8s", "image-pins", "--k8s-dir", str(root / "k8s"))

    assert (result.exit_code, app_digest in result.output) == (0, True)


def test_the_command_names_a_cluster_only_registry_image_without_digest_and_exits_zero(
    tmp_path: Path,
    web: WebFake,
    process_fake: ProcessFake,
    cli: Callable[..., Any],
) -> None:
    """A cluster-only registry image with a fixed tag and no digest is named as a local registry
    image and does not fail (#6067)."""
    root = _tree(tmp_path, _LOCAL)
    _chart_answers(process_fake)
    alertmanager_digest = _digest("alertmanager")
    web.serve(
        RegistryFake(
            {f"quay.io/example/alertmanager:{alertmanager_digest}": alertmanager_digest},
            host="quay.io",
        )
    )

    result = cli("k8s", "image-pins", "--k8s-dir", str(root / "k8s"))
    joined = " ".join(result.output.split())

    assert (
        result.exit_code,
        "Only the cluster or this host reaches the registry of these images" in joined,
        _LOCAL in joined,
    ) == (0, True, True)


def _chart_script(
    process_fake: ProcessFake, *failures: str, succeed_after_failures: bool = True
) -> None:
    """Answer each `helm template` call with `failures` in order, then a rendered chart."""
    normalized = _CHART_RENDER.read_text(encoding="utf-8").replace(
        _CHART_ALERTMANAGER_TAG, _ALERTMANAGER
    )
    rendered = normalized.replace("- apiVersion: v1\n", "- apiVersion: v1\t\n", 1).replace(
        '- "="\n', "- =\n", 1
    )
    remaining = list(failures)

    def _answer(_call: ProcessCall) -> ProcessAnswer:
        if remaining:
            return ProcessAnswer(returncode=1, stderr=remaining.pop(0))
        if succeed_after_failures:
            return ProcessAnswer(returncode=0, stdout=rendered)
        return ProcessAnswer(returncode=1, stderr=failures[-1])

    process_fake.answer(("helm", "template"), _answer)
    process_fake.answer(
        lambda call: (
            call.argv[:2] == ("kubectl", "kustomize")
            and (Path(call.argv[2]) / "chart.yaml").is_file()
        ),
        ProcessAnswer(stdout=normalized),
    )


@pytest.mark.parametrize(
    "error",
    [
        "618 jwt:expired\n",
        "Error: 429 Too Many Requests\n",
        "Error: 503 Service Unavailable\n",
        "Error: read tcp 192.0.2.1:443: connection reset by peer\n",
    ],
    ids=["618", "429", "503", "connection-reset"],
)
def test_a_chart_render_retries_after_a_temporary_download_failure(
    tmp_path: Path,
    web: WebFake,
    process_fake: ProcessFake,
    clock: ClockFake,
    cli: Callable[..., Any],
    error: str,
) -> None:
    """A chart download that fails with a temporary HTTP or transport error retries and succeeds (#8046)."""
    root = _tree(tmp_path, _LOCAL)
    _chart_script(process_fake, error)
    alertmanager_digest = _digest("alertmanager")
    web.serve(
        RegistryFake(
            {f"quay.io/example/alertmanager:{alertmanager_digest}": alertmanager_digest},
            host="quay.io",
        )
    )

    result = cli("k8s", "image-pins", "--k8s-dir", str(root / "k8s"))

    helm = [call.argv for call in process_fake.calls if call.argv[:2] == ("helm", "template")]
    assert (result.exit_code, len(helm), len(clock.waits)) == (0, 2, 1)


def test_a_chart_render_stops_after_three_attempts_and_names_the_chart_and_status(
    tmp_path: Path,
    process_fake: ProcessFake,
    clock: ClockFake,
    cli: Callable[..., Any],
) -> None:
    """A chart download that fails on all 3 attempts stops and names the chart and status (#8046)."""
    root = _tree(tmp_path, _LOCAL)
    _chart_script(process_fake, "618 jwt:expired\n", succeed_after_failures=False)

    result = cli("k8s", "image-pins", "--k8s-dir", str(root / "k8s"))

    helm = [call.argv for call in process_fake.calls if call.argv[:2] == ("helm", "template")]
    output = f"{result.output}\n{getattr(result.exception, 'message', '')}"
    assert (
        result.exit_code != 0,
        len(helm),
        len(clock.waits),
        "example" in output,
        "618" in output,
    ) == (True, 3, 2, True, True)


def test_a_chart_render_does_not_retry_a_permanent_failure(
    tmp_path: Path,
    process_fake: ProcessFake,
    clock: ClockFake,
    cli: Callable[..., Any],
) -> None:
    """A permanent `helm template` failure makes one attempt with no retry (#8046)."""
    root = _tree(tmp_path, _LOCAL)
    _chart_script(
        process_fake, "Error: chart example 1.2.3 not found\n", succeed_after_failures=False
    )

    result = cli("k8s", "image-pins", "--k8s-dir", str(root / "k8s"))

    helm = [call.argv for call in process_fake.calls if call.argv[:2] == ("helm", "template")]
    assert (result.exit_code != 0, len(helm), clock.waits) == (True, 1, [])


def test_k8s_lint_retries_a_chart_render_after_a_temporary_download_failure(
    tmp_path: Path,
    process_fake: ProcessFake,
    scanner_fake: ScannerFake,
    clock: ClockFake,
    cli: Callable[..., Any],
) -> None:
    """`devops k8s lint` retries a transient `helm template` download failure through `_render_chart` (#8046)."""
    root = _tree(tmp_path, _LOCAL)
    _chart_script(process_fake, "618 jwt:expired\n")
    scanner_fake.answer_with(
        "kube-linter", lambda _req: ToolAnswer(exit_code=0, stdout='{"Reports":[]}')
    )

    result = cli("k8s", "lint", "--k8s-dir", str(root / "k8s"))

    helm = [call.argv for call in process_fake.calls if call.argv[:2] == ("helm", "template")]
    assert (result.exit_code, len(helm), len(clock.waits)) == (0, 2, 1)


def _write_chart_app(root: Path, helm_spec: dict[str, Any], *, name: str = "demo") -> Path:
    """Write an Application `name` with a single chart source using `helm_spec`."""
    apps = root / "k8s" / "argocd" / "apps"
    apps.mkdir(parents=True, exist_ok=True)
    values_file = root / "k8s" / "example" / "values.yaml"
    values_file.parent.mkdir(parents=True, exist_ok=True)
    values_file.write_text("replicas: 1\n", encoding="utf-8")
    app = {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Application",
        "metadata": {"name": name, "namespace": "argocd"},
        "spec": {
            "project": "default",
            "source": {
                "repoURL": "https://charts.example.com",
                "chart": "example",
                "targetRevision": "1.2.3",
                "helm": helm_spec,
            },
            "destination": {"namespace": "demo"},
        },
    }
    (apps / f"{name}.yaml").write_text(yaml.safe_dump(app, sort_keys=False), encoding="utf-8")
    return root


def test_chart_command_writes_values_object_and_parameters_in_argocd_order(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """`helm.valuesObject` writes an inline values file after `valueFiles` and `helm.parameters`
    follow with `--set-string` for `forceString: true` and `--set` otherwise (#7969)."""
    from devops_cli.k8s.app_sources import SourceTrees
    from devops_cli.k8s.image_pins import application_renders

    root = _write_chart_app(
        tmp_path,
        {
            "valueFiles": ["$values/k8s/example/values.yaml"],
            "valuesObject": {"replicaCount": 2},
            "parameters": [
                {"name": "image.tag", "value": "1.2.3", "forceString": True},
                {"name": "replicaCount", "value": "2"},
            ],
        },
    )
    app_path = root / "k8s" / "argocd" / "apps" / "demo.yaml"
    app_doc = yaml.safe_load(app_path.read_text(encoding="utf-8"))
    chart_source = app_doc["spec"].pop("source")
    app_doc["spec"]["sources"] = [
        chart_source,
        {"repoURL": _ORIGIN, "ref": "values"},
    ]
    app_path.write_text(yaml.safe_dump(app_doc, sort_keys=False), encoding="utf-8")
    _chart_answers(process_fake)

    trees = SourceTrees(root, _ORIGIN, tmp_path / "sources", dry_run=True)
    set_dry_run(True)
    try:
        (_, cmd) = next(application_renders(trees, "demo", app_doc, tmp_path / "renders"))
    finally:
        set_dry_run(False)

    assert cmd is not None
    value_indices = [i for i, token in enumerate(cmd) if token == "--values"]
    assert len(value_indices) == 2
    file_values = cmd[value_indices[0] + 1]
    inline_values = Path(cmd[value_indices[1] + 1])
    assert Path(file_values) == root / "k8s" / "example" / "values.yaml"
    assert inline_values == tmp_path / "renders" / "demo-0" / "values.yaml"
    assert yaml.safe_load(inline_values.read_text(encoding="utf-8")) == {"replicaCount": 2}
    tail = list(cmd[value_indices[1] + 2 :])
    assert tail == ["--set-string", "image.tag=1.2.3", "--set", "replicaCount=2"]


def test_chart_command_writes_inline_values_text_after_value_files(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """`helm.values` writes raw YAML text to an inline values file passed with `--values`
    after `valueFiles` (#7969)."""
    from devops_cli.k8s.app_sources import SourceTrees
    from devops_cli.k8s.image_pins import application_renders

    root = _write_chart_app(
        tmp_path,
        {
            "values": "replicaCount: 3\n",
        },
    )
    app_doc = yaml.safe_load(
        (root / "k8s" / "argocd" / "apps" / "demo.yaml").read_text(encoding="utf-8")
    )
    _chart_answers(process_fake)

    trees = SourceTrees(root, _ORIGIN, tmp_path / "sources", dry_run=True)
    set_dry_run(True)
    try:
        (_, cmd) = next(application_renders(trees, "demo", app_doc, tmp_path / "renders"))
    finally:
        set_dry_run(False)

    assert cmd is not None
    idx = cmd.index("--values")
    inline_values = Path(cmd[idx + 1])
    assert inline_values == tmp_path / "renders" / "demo-0" / "values.yaml"
    assert inline_values.read_text(encoding="utf-8") == "replicaCount: 3\n"


def test_chart_command_rejects_both_helm_values_and_values_object(tmp_path: Path) -> None:
    """Setting both `helm.values` and `helm.valuesObject` on a chart source raises
    `ImagePinError` naming the Application and `valuesObject` (#7969)."""
    root = _write_chart_app(
        tmp_path,
        {"values": "replicaCount: 3\n", "valuesObject": {"replicaCount": 2}},
        name="demo",
    )

    with pytest.raises(ImagePinError) as caught:
        collect_image_pins(_env(root))

    assert "demo" in caught.value.message
    assert "valuesObject" in caught.value.message


def test_inline_values_object_tag_counts_as_named_and_renders_cleanly(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """An image tag named only in `helm.valuesObject` is returned by `_value_file_texts`, makes
    `_names_tag` return True, marks the image unpinned, and renders via `write_application_renders`
    without colliding on the source render directory (#7969)."""
    from devops_cli.k8s import image_pins as image_pins_module

    tag_image = "quay.io/example/app:1.2.3"
    root = _write_chart_app(tmp_path, {"valuesObject": {"image": {"tag": "1.2.3"}}})
    _chart_answers(process_fake, alertmanager=tag_image)

    pins = collect_image_pins(_env(root))
    renders_dir = image_pins_module.write_application_renders(
        _env(root), tmp_path / "work", origin_url=_ORIGIN
    )

    helm_calls = [c for c in process_fake.calls if c.argv[:2] == ("helm", "template")]
    values_paths = [
        Path(path)
        for flag, path in zip(helm_calls[-1].argv, helm_calls[-1].argv[1:], strict=False)
        if flag == "--values"
    ]
    assert len(values_paths) == 1
    texts = image_pins_module._value_file_texts(
        ["helm", "template", "--values", str(values_paths[0])]
    )
    assert "1.2.3" in texts
    assert image_pins_module._names_tag(texts, tag_image) is True
    assert (pins.unpinned, pins.chart_versioned) == ({tag_image: ("demo",)}, {})
    assert (renders_dir / "demo-0.yaml").is_file()


def test_helm_parameters_tag_and_boolean_empty_values_and_chart_commands(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """`helm.parameters` formats booleans and None cleanly, counts as a named image tag, and
    works through `application_chart_commands` (#7969)."""
    from devops_cli.k8s import image_pins as image_pins_module
    from devops_cli.k8s.app_sources import SourceTrees

    tag_image = "quay.io/example/app:1.2.3"
    root = _write_chart_app(
        tmp_path,
        {
            "valuesObject": {"enabled": True},
            "parameters": [
                {"name": "image.tag", "value": "1.2.3", "forceString": True},
                {"name": "flag", "value": True},
                {"name": "off", "value": False},
                {"name": "empty"},
            ],
        },
    )
    app_doc = yaml.safe_load(
        (root / "k8s" / "argocd" / "apps" / "demo.yaml").read_text(encoding="utf-8")
    )
    trees = SourceTrees(root, _ORIGIN, tmp_path / "sources", dry_run=True)
    (cmd,) = list(image_pins_module.application_chart_commands(trees, "demo", app_doc))
    texts = image_pins_module._value_file_texts(cmd)
    _chart_answers(process_fake, alertmanager=tag_image)
    pins = collect_image_pins(_env(root))

    inline_values = Path(cmd[cmd.index("--values") + 1])
    assert (
        "--set-string" in cmd,
        "flag=true" in cmd,
        "off=false" in cmd,
        "empty=" in cmd,
        inline_values == tmp_path / "sources" / "charts" / "demo-0" / "values.yaml",
        "1.2.3" in texts,
        image_pins_module._names_tag(texts, tag_image),
        pins.unpinned,
    ) == (True, True, True, True, True, True, True, {tag_image: ("demo",)})


@pytest.mark.parametrize(
    "helm_spec",
    [{"valuesObject": {}}, {"values": ""}, {"values": "   \n"}],
    ids=["empty-values-object", "empty-values", "whitespace-values"],
)
def test_empty_inline_helm_values_write_no_values_file(
    tmp_path: Path, helm_spec: dict[str, Any]
) -> None:
    """Empty `helm.values` or `helm.valuesObject` adds no inline `--values` file (#7969)."""
    from devops_cli.k8s.app_sources import SourceTrees
    from devops_cli.k8s.image_pins import application_chart_commands

    root = _write_chart_app(tmp_path, helm_spec)
    app_doc = yaml.safe_load(
        (root / "k8s" / "argocd" / "apps" / "demo.yaml").read_text(encoding="utf-8")
    )
    trees = SourceTrees(root, _ORIGIN, tmp_path / "sources", dry_run=True)
    (cmd,) = list(application_chart_commands(trees, "demo", app_doc))

    assert "--values" not in cmd
    assert not (tmp_path / "sources" / "charts" / "demo-0" / "values.yaml").exists()


@pytest.mark.parametrize(
    ("helm_spec", "expected_fragment"),
    [
        ({"valuesObject": ["not-a-mapping"]}, "valuesObject"),
        ({"values": {"not": "a-string"}}, "helm.values"),
        ({"parameters": "not-a-list"}, "helm.parameters"),
        ({"parameters": [{"value": "x"}]}, "helm.parameters"),
        ({"parameters": [{"name": 123, "value": "x"}]}, "helm.parameters"),
        ({"parameters": [{"name": "  ", "value": "x"}]}, "helm.parameters"),
    ],
    ids=[
        "values-object-type",
        "values-type",
        "parameters-type",
        "parameter-missing-name",
        "parameter-non-string-name",
        "parameter-blank-name",
    ],
)
def test_malformed_inline_helm_fields_raise_image_pin_error(
    tmp_path: Path, helm_spec: dict[str, Any], expected_fragment: str
) -> None:
    """Malformed inline Helm fields raise `ImagePinError` naming the Application and field
    (#7969)."""
    root = _write_chart_app(tmp_path, helm_spec, name="demo")

    with pytest.raises(ImagePinError) as caught:
        collect_image_pins(_env(root))

    assert "demo" in caught.value.message
    assert expected_fragment in caught.value.message


_FOLDER_APPLICATION = """apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: web
  namespace: argocd
spec:
  project: default
  source:
    repoURL: https://github.com/example/repo
    path: k8s/folder
  destination:
    namespace: web
"""
_UNNAMED_ACCOUNT = "apiVersion: v1\nkind: ServiceAccount\nmetadata:\n  name: app\n"
_KUBE_SYSTEM_ACCOUNT = (
    "apiVersion: v1\nkind: ServiceAccount\nmetadata:\n  name: system\n  namespace: kube-system\n"
)
_NOT_A_MANIFEST = "# not a manifest\nname: plain\n"
_CLUSTER_ROLE = (
    "apiVersion: rbac.authorization.k8s.io/v1\nkind: ClusterRole\nmetadata:\n  name: reader\n"
)
_NAMESPACE = "apiVersion: v1\nkind: Namespace\nmetadata:\n  name: team\n"
_CLUSTER_ROLE_BINDING = (
    "apiVersion: rbac.authorization.k8s.io/v1\nkind: ClusterRoleBinding\n"
    "metadata:\n  name: reader\n"
    "roleRef:\n  apiGroup: rbac.authorization.k8s.io\n  kind: ClusterRole\n  name: reader\n"
    "subjects:\n  - kind: ServiceAccount\n    name: app\n    namespace: team\n"
)


def _folder_tree(root: Path, files: dict[str, str], *, destination: str | None = "web") -> Path:
    """A repository whose Application `web` has the path source `k8s/folder`, a folder with no
    kustomization that holds `files`, and the destination namespace `destination`."""
    apps = root / "k8s" / "argocd" / "apps"
    apps.mkdir(parents=True)
    application = _FOLDER_APPLICATION
    if destination is None:
        application = application.replace(
            "    namespace: web\n", "    server: https://example.com\n"
        )
    (apps / "web.yaml").write_text(application, encoding="utf-8")
    folder = root / "k8s" / "folder"
    folder.mkdir()
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8")
    return root


def _is_custom_group(api_version: str) -> bool:
    """Whether `api_version` names a group of a custom resource: the real function gave a custom
    resource no namespace (the run of #8353), because it cannot read the scope of its kind."""
    group = api_version.partition("/")[0] if "/" in api_version else ""
    return "." in group and not group.endswith("k8s.io")


def _function(process_fake: ProcessFake) -> list[dict[str, Any]]:
    """The `set-namespace` function as the real image answered it (#7899): it gives the namespace
    of the function config to each item, an explicit namespace included. It renames a Namespace,
    gives the namespace to the ServiceAccount subjects of a ClusterRoleBinding, and gives no
    namespace to the other cluster-scoped kinds that it knows, such as a ClusterRole. It answers
    the items sorted by kind and name. Return the `ResourceList` of each call."""
    sent: list[dict[str, Any]] = []

    def answer(call: ProcessCall) -> ProcessAnswer:
        resource_list = yaml.safe_load(str(call.stdin))
        sent.append(copy.deepcopy(resource_list))
        namespace = resource_list["functionConfig"]["data"]["namespace"]
        items = sorted(
            resource_list["items"],
            key=lambda item: (item["kind"], item["metadata"].get("name", "")),
        )
        for item in items:
            if item["kind"] == "Namespace":
                item["metadata"]["name"] = namespace
            elif item["kind"] == "ClusterRoleBinding":
                for subject in item["subjects"]:
                    subject["namespace"] = namespace
            elif item["kind"] != "ClusterRole" and not _is_custom_group(item["apiVersion"]):
                item["metadata"]["namespace"] = namespace
        return ProcessAnswer(
            stdout=yaml.safe_dump({**resource_list, "items": items, "results": []})
        )

    process_fake.answer(lambda call: call.argv[1:2] == ("run",), answer)
    return sent


def _folder_render(root: Path, workdir: Path) -> list[dict[str, Any]]:
    """The objects that the lint reads from the render of the folder path source `web-0`."""
    from devops_cli.k8s import image_pins as image_pins_module

    renders = image_pins_module.write_application_renders(
        _env(root), workdir, origin_url=_ORIGIN, charts=False
    )
    text = (renders / "web-0.yaml").read_text(encoding="utf-8")
    return [doc for doc in yaml.safe_load_all(text) if doc is not None]


def test_a_folder_path_source_sends_its_unnamed_objects_to_the_namespace_function(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A folder with no kustomization gives its objects that name no namespace to the function in
    one call with the destination namespace, and the render holds the answer (#7899)."""
    from devops_cli.k8s import image_pins as image_pins_module

    root = _folder_tree(tmp_path, {"account.yaml": _UNNAMED_ACCOUNT})
    sent = _function(process_fake)

    objects = _folder_render(root, tmp_path / "work")

    calls = [call.argv for call in process_fake.calls if call.argv[1:2] == ("run",)]
    assert calls == [
        (
            "docker",
            "run",
            "--rm",
            "-i",
            "--network",
            "none",
            "--read-only",
            "--cap-drop",
            "all",
            image_pins_module._SET_NAMESPACE_IMAGE,
        )
    ]
    assert (
        sent[0]["functionConfig"]["data"],
        [item["metadata"]["name"] for item in sent[0]["items"]],
        [(doc["metadata"]["name"], doc["metadata"]["namespace"]) for doc in objects],
    ) == ({"namespace": "web"}, ["app"], [("app", "web")])


def test_a_folder_object_that_names_a_namespace_is_never_sent_to_the_function(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The function rewrites an explicit namespace (the real run of #7899), so the lint sends it
    no object that names one, and no file that is no manifest. Both stay as the file holds them."""
    root = _folder_tree(
        tmp_path,
        {
            "a-system.yaml": _KUBE_SYSTEM_ACCOUNT,
            "b-account.yaml": _UNNAMED_ACCOUNT,
            "c-plain.yaml": _NOT_A_MANIFEST,
            "d-role.yaml": _CLUSTER_ROLE,
        },
    )
    sent = _function(process_fake)

    objects = _folder_render(root, tmp_path / "work")

    assert ([item["metadata"]["name"] for item in sent[0]["items"]], objects) == (
        ["app", "reader"],
        [
            {
                "apiVersion": "v1",
                "kind": "ServiceAccount",
                "metadata": {"name": "system", "namespace": "kube-system"},
            },
            {
                "apiVersion": "v1",
                "kind": "ServiceAccount",
                "metadata": {"name": "app", "namespace": "web"},
            },
            {"name": "plain"},
            {
                "apiVersion": "rbac.authorization.k8s.io/v1",
                "kind": "ClusterRole",
                "metadata": {"name": "reader"},
            },
        ],
    )


def test_a_folder_cluster_object_that_the_function_changes_is_never_sent_to_it(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The real function renames a Namespace to the function-config namespace, and gives that
    namespace to the subjects of a ClusterRoleBinding. Argo CD does neither, so the lint sends
    neither object, and the render keeps them as the files hold them (#7899)."""
    root = _folder_tree(
        tmp_path,
        {
            "a-namespace.yaml": _NAMESPACE,
            "b-account.yaml": _UNNAMED_ACCOUNT,
            "c-binding.yaml": _CLUSTER_ROLE_BINDING,
        },
    )
    sent = _function(process_fake)

    objects = _folder_render(root, tmp_path / "work")

    assert (
        [item["kind"] for item in sent[0]["items"]],
        [(doc["kind"], doc["metadata"]["name"]) for doc in objects],
        objects[2]["subjects"][0]["namespace"],
        objects[1]["metadata"]["namespace"],
    ) == (
        ["ServiceAccount"],
        [("Namespace", "team"), ("ServiceAccount", "app"), ("ClusterRoleBinding", "reader")],
        "team",
        "web",
    )


def test_a_folder_object_with_null_annotations_goes_to_the_function(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """`annotations:` with no value is an empty mapping, as for Kubernetes: the object gets the
    namespace like one with no annotations (#7899)."""
    account = f"{_UNNAMED_ACCOUNT}  annotations:\n"
    root = _folder_tree(tmp_path, {"account.yaml": account})
    sent = _function(process_fake)

    objects = _folder_render(root, tmp_path / "work")

    assert (
        [item["metadata"]["name"] for item in sent[0]["items"]],
        [(doc["metadata"]["name"], doc["metadata"]["namespace"]) for doc in objects],
        [doc["metadata"].get("annotations") for doc in objects],
    ) == (["app"], [("app", "web")], [None])


def test_the_render_keeps_the_order_of_the_folder_files(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """The function answers its items sorted by kind and name, and the render keeps the order of
    the files. Two ConfigMaps of one name and a Pod with `generateName` stay three objects, and the
    lint leaves no mark of its own on them (#7899)."""
    config = "apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: same\ndata:\n  key: {}\n"
    pod = "apiVersion: v1\nkind: Pod\nmetadata:\n  generateName: job-\nspec: {}\n"
    root = _folder_tree(
        tmp_path,
        {
            "a-pod.yaml": pod,
            "b-config.yaml": config.format("one"),
            "c-config.yaml": config.format("two"),
        },
    )
    sent = _function(process_fake)

    objects = _folder_render(root, tmp_path / "work")

    assert (
        len(sent[0]["items"]),
        [doc["kind"] for doc in objects],
        [doc.get("data", {}).get("key") for doc in objects],
        {doc["metadata"]["namespace"] for doc in objects},
        [doc["metadata"].get("annotations") for doc in objects],
    ) == (3, ["Pod", "ConfigMap", "ConfigMap"], [None, "one", "two"], {"web"}, [None] * 3)


def _crd(scope: str) -> str:
    return (
        "apiVersion: apiextensions.k8s.io/v1\nkind: CustomResourceDefinition\n"
        "metadata:\n  name: foos.example.com\n"
        f"spec:\n  group: example.com\n  scope: {scope}\n"
        "  names:\n    kind: Foo\n    plural: foos\n"
    )


_FOO = "apiVersion: example.com/v1\nkind: Foo\nmetadata:\n  name: one\n"


@pytest.mark.parametrize(
    ("files", "namespace"),
    [
        pytest.param(
            {"a-crd.yaml": _crd("Namespaced"), "b-foo.yaml": _FOO}, "web", id="namespaced"
        ),
        pytest.param({"a-crd.yaml": _crd("Cluster"), "b-foo.yaml": _FOO}, None, id="cluster"),
        pytest.param({"b-foo.yaml": _FOO}, None, id="no-crd"),
    ],
)
def test_a_folder_custom_kind_gets_the_namespace_by_the_scope_of_its_crd(
    tmp_path: Path, process_fake: ProcessFake, files: dict[str, str], namespace: str | None
) -> None:
    """The lint reads `spec.scope` of the CRD in the folder (#8091): a custom resource of a
    `Namespaced` kind gets the destination namespace, one of a `Cluster` kind keeps none, and one
    with no CRD keeps none, as the function leaves it. The lint sends the function no custom
    resource whose CRD it read."""
    root = _folder_tree(tmp_path, files)
    sent = _function(process_fake)

    objects = _folder_render(root, tmp_path / "work")

    foo = next(doc for doc in objects if doc.get("kind") == "Foo")
    sent_kinds = [item["kind"] for call in sent for item in call["items"]]
    assert foo["metadata"].get("namespace") == namespace
    assert ("Foo" in sent_kinds) == ("a-crd.yaml" not in files)


@pytest.mark.parametrize(
    "files",
    [
        pytest.param({"account.yaml": _UNNAMED_ACCOUNT}, id="no destination namespace"),
        pytest.param({"system.yaml": _KUBE_SYSTEM_ACCOUNT}, id="no object without a namespace"),
    ],
)
def test_a_folder_path_source_makes_no_function_call_when_no_namespace_is_needed(
    tmp_path: Path, process_fake: ProcessFake, files: dict[str, str]
) -> None:
    """With no destination namespace, or no object that needs one, the lint makes no container
    call and keeps the files as they are (#7899)."""
    destination = None if "account.yaml" in files else "web"
    root = _folder_tree(tmp_path, files, destination=destination)
    _function(process_fake)

    objects = _folder_render(root, tmp_path / "work")

    calls = [call.argv for call in process_fake.calls if call.argv[1:2] == ("run",)]
    assert (calls, objects) == ([], [yaml.safe_load(text) for text in files.values()])


def test_a_folder_path_source_needs_a_container_engine(
    tmp_path: Path, process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With neither `docker` nor `podman` on `PATH`, the lint raises an error that names both
    (#7899)."""
    root = _folder_tree(tmp_path, {"account.yaml": _UNNAMED_ACCOUNT})
    monkeypatch.setattr("shutil.which", lambda *_args, **_kwargs: None)

    with pytest.raises(ImagePinError) as caught:
        _folder_render(root, tmp_path / "work")

    assert ("docker" in caught.value.message, "podman" in caught.value.message) == (True, True)


def test_a_folder_path_source_uses_podman_when_docker_is_missing(
    tmp_path: Path, process_fake: ProcessFake, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`PATH` that holds only `podman` gives the `podman` command (#7899)."""
    root = _folder_tree(tmp_path, {"account.yaml": _UNNAMED_ACCOUNT})
    _function(process_fake)
    monkeypatch.setattr(
        "shutil.which",
        lambda name, *_args, **_kwargs: "/usr/bin/podman" if name == "podman" else None,
    )

    _folder_render(root, tmp_path / "work")

    assert [call.argv[0] for call in process_fake.calls if call.argv[1:2] == ("run",)] == ["podman"]


def test_a_failed_namespace_function_call_names_its_command_and_error(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A non-zero exit raises an error with the command and the error output (#7899)."""
    root = _folder_tree(tmp_path, {"account.yaml": _UNNAMED_ACCOUNT})
    process_fake.answer(
        lambda call: call.argv[1:2] == ("run",),
        ProcessAnswer(returncode=125, stderr="Error: image not known\n"),
    )

    with pytest.raises(ImagePinError) as caught:
        _folder_render(root, tmp_path / "work")

    assert ("docker run" in caught.value.message, "image not known" in caught.value.message) == (
        True,
        True,
    )


@pytest.mark.parametrize(
    ("answer", "message"),
    [
        pytest.param(
            "items: []\nresults:\n- message: bad input\n  severity: error\n",
            "bad input",
            id="error result",
        ),
        pytest.param("items: []\n", "answered 0 of 1 items", id="missing items"),
        pytest.param("not: [a list\n", "answered no YAML", id="no YAML"),
    ],
)
def test_a_namespace_function_answer_that_does_not_hold_is_an_error(
    tmp_path: Path, process_fake: ProcessFake, answer: str, message: str
) -> None:
    """A result of severity `error`, an answer that holds none of the sent items and an answer that
    is no YAML each raise an error and never write a half render (#7899)."""
    root = _folder_tree(tmp_path, {"account.yaml": _UNNAMED_ACCOUNT})
    process_fake.answer(lambda call: call.argv[1:2] == ("run",), ProcessAnswer(stdout=answer))

    with pytest.raises(ImagePinError) as caught:
        _folder_render(root, tmp_path / "work")

    assert message in caught.value.message


def test_a_folder_path_source_makes_no_function_call_in_a_dry_run(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """A dry run starts no container and keeps the files as they are (#7899)."""
    root = _folder_tree(tmp_path, {"account.yaml": _UNNAMED_ACCOUNT})
    set_dry_run(True)
    try:
        objects = _folder_render(root, tmp_path / "work")
    finally:
        set_dry_run(False)

    assert objects == [yaml.safe_load(_UNNAMED_ACCOUNT)]


def test_the_namespace_function_image_names_a_digest() -> None:
    """A tag moves, so the reference of the function image names a digest (#7899)."""
    from devops_cli.k8s import image_pins as image_pins_module

    assert names_digest(image_pins_module._SET_NAMESPACE_IMAGE)


def test_a_path_source_applies_kustomize_images_of_its_application(tmp_path: Path) -> None:
    """A path Application's `kustomize.images` overrides run before the pins check (#8543)."""
    digest = "sha256:" + "a" * 64
    pinned = f"example.com/app:v1@{digest}"
    apps = tmp_path / "k8s" / "argocd" / "apps"
    apps.mkdir(parents=True)
    (apps / "web.yaml").write_text(
        "apiVersion: argoproj.io/v1alpha1\n"
        "kind: Application\n"
        "metadata:\n"
        "  name: web\n"
        "  namespace: argocd\n"
        "spec:\n"
        "  project: default\n"
        "  source:\n"
        "    repoURL: https://github.com/example/repo\n"
        "    path: k8s/web\n"
        "    kustomize:\n"
        "      images:\n"
        f"        - example.com/app={pinned}\n"
        "  destination:\n"
        "    namespace: web\n",
        encoding="utf-8",
    )
    web = tmp_path / "k8s" / "web"
    web.mkdir(parents=True)
    (web / "kustomization.yaml").write_text("resources:\n- deployment.yaml\n", encoding="utf-8")
    (web / "deployment.yaml").write_text(
        "apiVersion: apps/v1\nkind: Deployment\nmetadata:\n  name: web\nspec:\n"
        "  selector:\n    matchLabels:\n      app: web\n  template:\n    metadata:\n"
        "      labels:\n        app: web\n    spec:\n      containers:\n"
        "        - name: app\n          image: example.com/app:placeholder\n",
        encoding="utf-8",
    )

    pins = collect_image_pins(_env(tmp_path))

    assert (pins.pinned, pins.latest, pins.unpinned) == ({pinned: ("web",)}, {}, {})
