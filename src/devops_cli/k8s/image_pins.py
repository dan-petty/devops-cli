"""The image pins of the Argo CD Applications, resolved in their registries before a merge (#1994).

Each Application of the environment tree (`devops_cli.k8s.environment`, #5131) is rendered as
Argo CD renders it: a path source with the builder of the Argo CD gate (`kubectl kustomize`), a
chart source with `helm template` and the value files that its `$ref` sources name. A chart source
names one of two repository forms. An `http` or `https` chart repository renders with the chart
name and `--repo`. A path of an OCI registry, which Argo CD writes as a `repoURL` with no scheme,
renders with the chart reference `oci://<repoURL>/<chart>` (#7368). A git source of
the repository that holds the tree reads the checkout, and a source of another public repository is
fetched at its revision (`devops_cli.k8s.app_sources`). A kustomization folder, such as the product
base `k8s/devops`, renders the same way in place of the Applications. Helm's output then passes
through `kubectl kustomize` too, which reads YAML as Kubernetes does: a chart can write YAML that PyYAML refuses, such as a tab after a
value (the Alertmanager StatefulSet of the `prometheus` chart). The chart render leaves out the
chart's test manifests (`--skip-tests`): Argo CD does not apply a Helm test hook, so the image of a
test pod is never pulled.

Each `image` value of a rendered object is a pin, with these exceptions. A chart chooses an image
whose tag no value file of its source names: the chart version moves it, so it needs no digest,
unless another source names it too (#7963). Image Updater moves the
images that an `ImageUpdater` object names, so they are not pins. An image with no digest and the
`latest` tag, or no tag, is not a pin either: each pull can get a different image, so the check
refuses it (#2093). An untagged image of an object that keeps its tag in another key takes that
tag, as the operator of the object pulls it: the `version` next to the `image` of a Mattermost
object, and the `spec.version` of a Plan of system-upgrade-controller, with each `+` replaced by
`-`, for the image of its `prepare` and `upgrade` specs (#7455). An image of a registry that only the cluster or this host reaches cannot be
resolved from a runner: its registry host is an IP address, `localhost`, a name with no dot (a
cluster Service), or a name under `.svc`, `.cluster.local` or `.local`.

`tag_digest` (`devops_cli.docker.registry`) resolves each pinned image once, as an anonymous client,
as the cluster pulls: it sends no stored registry credential, and answers a Bearer challenge with
an anonymous token. It sends a HEAD request of the manifest, which Docker Hub does not count as a
pull of the anonymous client (measured on 2026-11-01: three reads left `ratelimit-remaining`
unchanged, and a GET costs one pull).
"""

from __future__ import annotations

import ipaddress
import itertools
import re
import tempfile
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import dns.name
import httpx2
import tenacity
import yaml

from devops_cli.config.defaults import (
    DEFAULT_DOCKER_TIMEOUT_SECONDS,
    DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
)
from devops_cli.core import clock
from devops_cli.core.binaries import check_binary
from devops_cli.core.process import PlannedProcessResult, run_subprocess
from devops_cli.core.serialization import YAML_SAFE_LOADER
from devops_cli.docker.registry import image_reference, tag_digest
from devops_cli.dry_run.state import is_dry_run
from devops_cli.exceptions.docker import RegistryReadError
from devops_cli.exceptions.k8s import ImagePinError
from devops_cli.exceptions.security import SSRFBlockedError
from devops_cli.k8s.app_render import build_path_source, path_source_folder, render_path_source
from devops_cli.k8s.app_sources import (
    SourceTrees,
    application_sources,
    normalize_git_url,
    ref_sources,
    repository_origin,
)
from devops_cli.k8s.argocd_gate import discover_argocd_applications
from devops_cli.k8s.environment import EnvironmentTree
from devops_cli.k8s.template import build_manifest_path, is_kustomization
from devops_cli.k8s.workers import map_stopping_at_failure, render_worker_count
from devops_cli.lang import MESSAGES
from devops_cli.telemetry import ContextPropagatingThreadPoolExecutor as ThreadPoolExecutor

# The tag of a reference that names none.
_DEFAULT_TAG = "latest"
# The domains of the registries that only the cluster or this host reaches: Kubernetes Services and
# multicast DNS names.
_LOCAL_REGISTRY_DOMAINS = tuple(
    dns.name.from_text(domain) for domain in ("svc", "cluster.local", "local")
)
_UPDATER_KIND = "ImageUpdater"
# The `apiVersion` and `kind` of a Plan of system-upgrade-controller, and the keys of its spec that
# hold a container spec.
_PLAN = ("upgrade.cattle.io/v1", "Plan")
_PLAN_CONTAINERS = ("prepare", "upgrade")
_KUSTOMIZE = ("kubectl", "kustomize")
# The `set-namespace` function of the KRM function catalog (Apache-2.0, license text:
# https://github.com/kptdev/krm-functions-catalog/blob/master/LICENSE), tag v0.4.7 of 2026-11-02,
# pinned by digest: a tag moves, and a moving image changes each render of a folder (#7899).
_SET_NAMESPACE_IMAGE = (
    "ghcr.io/kptdev/krm-functions-catalog/set-namespace"
    "@sha256:fb2bedbc08f3e16bcf17bbe6e31cd2a37b649da3383682f40f246f2432e3e0d8"
)
# The cluster-scoped kinds that the function changes and Argo CD does not: it renames a Namespace
# to the namespace of its config, and it gives that namespace to the subjects of a
# ClusterRoleBinding. The lint sends neither (#7899).
_KINDS_THE_FUNCTION_CHANGES = frozenset({"Namespace", "ClusterRoleBinding"})
# The container engines that start the function, in the order of preference.
_CONTAINER_ENGINES = ("docker", "podman")
# The annotation that gives each item that the function gets its place in the stream: the function
# answers its items sorted by kind and name, and two items can share both.
_INDEX_ANNOTATION = "devops.example.com/index"
# Images resolved at the same time: each resolve waits on its registry, so the CPUs set no bound.
_RESOLVE_WORKERS = 8
# Bounded attempts and transient download patterns when `helm template` downloads a chart (#8046).
_CHART_RENDER_ATTEMPTS = 3
_TRANSIENT_CHART_ERROR = re.compile(
    r"\b(?:429|502|503|504|618)\b"
    r"|jwt:expired"
    r"|connection (?:reset|refused|timed out|closed)"
    r"|i/o timeout"
    r"|tls handshake timeout"
    r"|unexpected eof"
    r"|context deadline exceeded"
    r"|temporary failure",
    re.IGNORECASE,
)


class _TransientChartError(Exception):
    """Temporary `helm template` download failure that merits another attempt (#8046)."""

    def __init__(self, stderr: str) -> None:
        self.stderr = stderr
        super().__init__(stderr)


def _is_transient_chart_failure(stderr: str) -> bool:
    """Whether `stderr` from `helm template` names a transient download failure (#8046)."""
    return bool(_TRANSIENT_CHART_ERROR.search(stderr))


@dataclass(frozen=True)
class ImagePins:
    """The images that the rendered Applications name.

    `pinned` maps each image to resolve to the Applications that name it. `managed` holds the
    repositories that an `ImageUpdater` object names. `local` holds the images of a registry that
    only the cluster or this host reaches, `latest` the images on the `latest` tag, and `unpinned`
    the non-local, non-managed images that name a tag and no `sha256` digest, each with its
    Applications. `chart_versioned` holds the images of `pinned` with no digest that only a chart
    names, so the chart version fixes them. `planned` holds the render commands of a dry run, which
    renders nothing, and `fetches` holds the git fetch commands of another repository planned in a
    dry run.
    """

    pinned: dict[str, tuple[str, ...]]
    managed: tuple[str, ...]
    local: dict[str, tuple[str, ...]]
    latest: dict[str, tuple[str, ...]]
    unpinned: dict[str, tuple[str, ...]] = field(default_factory=dict)
    chart_versioned: dict[str, tuple[str, ...]] = field(default_factory=dict)
    planned: tuple[tuple[str, ...], ...] = ()
    fetches: tuple[tuple[str, ...], ...] = ()


@dataclass(frozen=True)
class PinResolution:
    """What resolving one image gave: its digest, or the resolver's error."""

    image: str
    applications: tuple[str, ...]
    registry: str
    digest: str | None
    error: str | None

    @property
    def resolved(self) -> bool:
        """Whether the registry holds the image."""
        return self.digest is not None


def names_latest(image: str) -> bool:
    """Whether `image` names no digest, and the `latest` tag or no tag, which the reference grammar
    reads as `latest`. A tag is in the last path component, so a registry's port is not one."""
    name, _, digest = image.partition("@")
    _, colon, tag = name.rsplit("/", 1)[-1].rpartition(":")
    return not digest and (not colon or tag == _DEFAULT_TAG)


def names_digest(image: str) -> bool:
    """Whether `image` names a 64-character lowercase hex `sha256` digest."""
    _, _, digest = image.partition("@")
    return (
        len(digest) == 71
        and digest.startswith("sha256:")
        and all(ch in "0123456789abcdef" for ch in digest[7:])
    )


def is_local_registry(registry: str) -> bool:
    """Whether only the cluster or this host reaches `registry`: an IP address, a name of one label
    (`localhost`, or a Service in the cluster), or a name under a local domain."""
    host = urlsplit("//" + registry).hostname or ""
    try:
        ipaddress.ip_address(host)
    except ValueError:
        name = dns.name.from_text(host)
        # A name's labels end with the root's empty label.
        return len(name.labels) <= 2 or any(name.is_subdomain(d) for d in _LOCAL_REGISTRY_DOMAINS)
    return True


def yaml_mappings(node: yaml.Node) -> Iterator[yaml.MappingNode]:
    """`node`, if it is a mapping, and every mapping below it."""
    if isinstance(node, yaml.MappingNode):
        yield node
        for _, value in node.value:
            yield from yaml_mappings(value)
    elif isinstance(node, yaml.SequenceNode):
        for item in node.value:
            yield from yaml_mappings(item)


def yaml_scalar(node: yaml.MappingNode, key: str) -> str | None:
    """The text of the scalar that `key` holds in `node`, or `None` if `key` holds none."""
    for key_node, value in node.value:
        if key_node.value == key and isinstance(value, yaml.ScalarNode):
            return str(value.value)
    return None


def key_line(node: yaml.MappingNode, key: str) -> int:
    """The line (from 1) of the key `key` in `node`, or 0 if `node` has no such key."""
    for key_node, _ in node.value:
        if key_node.value == key:
            return int(key_node.start_mark.line) + 1
    return 0


def _yaml_mapping(node: yaml.MappingNode, key: str) -> yaml.MappingNode | None:
    """The mapping that `key` holds in `node`, or `None` if `key` holds none."""
    for key_node, value in node.value:
        if key_node.value == key and isinstance(value, yaml.MappingNode):
            return value
    return None


def _plan_tags(document: yaml.Node) -> dict[int, str]:
    """The tag that system-upgrade-controller gives the untagged image of each container spec of a
    Plan, by the `id` of the spec's mapping: `spec.version` with each `+` replaced by `-`
    (`MungeVersion` and `WithLatestTag` of v0.21.1). A Plan with no version takes the version that
    its channel names when it runs, so it gives no tag (#7455)."""
    if not isinstance(document, yaml.MappingNode) or _PLAN != (
        yaml_scalar(document, "apiVersion"),
        yaml_scalar(document, "kind"),
    ):
        return {}
    spec = _yaml_mapping(document, "spec")
    version = yaml_scalar(spec, "version") if spec is not None else None
    if spec is None or not version:
        return {}
    containers = (_yaml_mapping(spec, key) for key in _PLAN_CONTAINERS)
    return {id(c): version.replace("+", "-") for c in containers if c is not None}


def _with_tag(image: str, tag: str | None) -> str:
    """`image` with the tag `tag` when `image` names no tag and no digest, as docker-py splits it.
    docker-py is imported here for the reason that `image_reference` gives."""
    from docker.utils import parse_repository_tag

    if tag and parse_repository_tag(image)[1] is None:
        return f"{image}:{tag}"
    return image


def _image_entries(rendered: str) -> list[tuple[str, int, bool]]:
    """Every `image` value of the objects in `rendered`, with its line (from 1) and whether the
    tag came from an operator `version` field rather than the `image` string itself."""
    found: list[tuple[str, int, bool]] = []
    for document in yaml.compose_all(rendered, Loader=YAML_SAFE_LOADER):
        plan_tags = _plan_tags(document)
        for mapping in yaml_mappings(document) if document is not None else ():
            image = yaml_scalar(mapping, "image")
            if image:
                tag = yaml_scalar(mapping, "version") or plan_tags.get(id(mapping))
                resolved = _with_tag(image, tag)
                found.append((resolved, key_line(mapping, "image"), resolved != image))
    return found


def image_nodes(rendered: str) -> list[tuple[str, int]]:
    """Every `image` value of the objects in `rendered`, in order, with its line (from 1).

    An untagged image takes the tag that its object keeps in another key: the `version` of the
    same mapping (the Mattermost form, #1391), or the version of a Plan of
    system-upgrade-controller for the image of its `prepare` or `upgrade` spec (#7455).

    The YAML is composed and not constructed, so a scalar keeps its text whatever tag YAML 1.1
    gives it, such as the `value` tag of a lone `=` that a CRD schema writes.
    """
    return [(image, line) for image, line, _ in _image_entries(rendered)]


def image_values(rendered: str) -> list[str]:
    """Every `image` value of the objects in `rendered`, in order."""
    return [image for image, _ in image_nodes(rendered)]


def _scalar_texts(node: yaml.Node) -> Iterator[str]:
    """The text of each scalar value of a YAML node."""
    if isinstance(node, yaml.ScalarNode):
        yield node.value
    elif isinstance(node, yaml.MappingNode):
        for _, value in node.value:
            yield from _scalar_texts(value)
    elif isinstance(node, yaml.SequenceNode):
        for item in node.value:
            yield from _scalar_texts(item)


def _value_file_texts(command: Sequence[str]) -> frozenset[str]:
    """Each value that the value files and parameters of the `helm template` command `command`
    hold."""
    paths = (Path(path) for flag, path in itertools.pairwise(command) if flag == "--values")
    file_texts = [
        text
        for path in paths
        for document in yaml.compose_all(path.read_text(encoding="utf-8"), Loader=YAML_SAFE_LOADER)
        if document is not None
        for text in _scalar_texts(document)
        if text
    ]
    param_texts = [
        value
        for flag, arg in itertools.pairwise(command)
        if flag in ("--set", "--set-string")
        if (value := arg.partition("=")[2])
    ]
    return frozenset([*file_texts, *param_texts])


def _names_tag(values: frozenset[str], image: str) -> bool:
    """Whether a value names the tag of `image`: the tag, a start of it before `-` (as the value
    `28.4.0` of a rootless image), each with or with no leading `v`, or the image with the tag."""
    from docker.utils import parse_repository_tag

    repository, tag = parse_repository_tag(image)
    if tag is None:
        return False
    reference = f"{repository.rsplit('/', 1)[-1]}:{tag}"
    return any(
        value.endswith(reference)
        or any(tag == form or tag.startswith(f"{form}-") for form in (value, f"v{value}"))
        for value in values
    )


def updater_repositories(rendered: str) -> list[str]:
    """The repositories that the `ImageUpdater` objects in `rendered` name."""
    repositories: list[str] = []
    for document in yaml.compose_all(rendered, Loader=YAML_SAFE_LOADER):
        if (
            not isinstance(document, yaml.MappingNode)
            or yaml_scalar(document, "kind") != _UPDATER_KIND
        ):
            continue
        for mapping in yaml_mappings(document):
            name = yaml_scalar(mapping, "imageName")
            if name:
                repositories.append("/".join(image_reference(name)))
    return repositories


def _chart_reference(repo: str, chart: str) -> list[str]:
    """The arguments that name the chart `chart` of the repository `repo` for `helm template`.

    A `repoURL` with no `//` part is a path of an OCI registry, with a port or with none, as
    `IsHelmOciRepo` of Argo CD reads it. Helm takes such a chart by its reference
    `oci://<repoURL>/<chart>`, which is the reference that Argo CD pulls, and reads `--repo` only
    as an `http` or `https` chart repository.
    """
    if not urlsplit(repo).netloc:
        return [f"oci://{repo}/{chart}"]
    return [chart, "--repo", repo]


def _append_inline_values(
    command: list[str],
    name: str,
    helm: Mapping[str, Any],
    render_dir: Path,
) -> None:
    """Write `helm.values` or `helm.valuesObject` to `<render_dir>/values.yaml` and append it with
    `--values` after `valueFiles`, or raise `ImagePinError` when both or malformed (#7969)."""
    values_text = helm.get("values")
    values_object = helm.get("valuesObject")
    if values_text is not None and values_object is not None:
        raise ImagePinError(
            f"Application {name} sets both helm.values and helm.valuesObject; set only one."
        )
    if values_object is not None:
        if not isinstance(values_object, Mapping):
            raise ImagePinError(f"Application {name} helm.valuesObject must be a mapping.")
        if not values_object:
            return
        content = yaml.safe_dump(dict(values_object), sort_keys=False)
    elif values_text is not None:
        if not isinstance(values_text, str):
            raise ImagePinError(f"Application {name} helm.values must be a string.")
        if not values_text.strip():
            return
        content = values_text
    else:
        return
    render_dir.mkdir(parents=True, exist_ok=True)
    values_path = render_dir / "values.yaml"
    values_path.write_text(content, encoding="utf-8")
    command += ["--values", str(values_path)]


def _parameter_value(raw: Any) -> str:
    if raw is None:
        return ""
    if isinstance(raw, bool):
        return "true" if raw else "false"
    return str(raw)


def _append_helm_parameters(
    command: list[str],
    name: str,
    helm: Mapping[str, Any],
) -> None:
    """Append each `helm.parameters` entry after inline values using `--set-string` or `--set`
    (#7969)."""
    parameters = helm.get("parameters")
    if parameters is None:
        return
    if not isinstance(parameters, Sequence) or isinstance(parameters, (str, bytes)):
        raise ImagePinError(f"Application {name} helm.parameters must be a list.")
    for entry in parameters:
        if (
            not isinstance(entry, Mapping)
            or not isinstance((param_name := entry.get("name")), str)
            or not param_name.strip()
        ):
            raise ImagePinError(
                f"Application {name} helm.parameters entries must name a parameter."
            )
        flag = "--set-string" if entry.get("forceString") else "--set"
        command += [flag, f"{param_name}={_parameter_value(entry.get('value'))}"]


def _chart_command(
    trees: SourceTrees,
    name: str,
    source: dict[str, Any],
    namespace: str,
    refs: dict[str, Any],
    render_dir: Path,
) -> list[str]:
    helm = source.get("helm") or {}
    command = ["helm", "template", str(helm.get("releaseName") or name)]
    command += _chart_reference(str(source["repoURL"]), str(source["chart"]))
    command += [
        "--version",
        str(source["targetRevision"]),
        "--namespace",
        namespace,
        # Argo CD does not apply a Helm test hook, so a test pod's image is never pulled.
        "--skip-tests",
    ]
    for value_file in helm.get("valueFiles") or []:
        command += ["--values", str(trees.value_file(str(value_file), refs))]
    _append_inline_values(command, name, helm, render_dir)
    _append_helm_parameters(command, name, helm)
    return command


def _kustomize_stream(stream: str, workdir: Path, namespace: str | None = None) -> str:
    """The `kubectl kustomize` build of the YAML `stream` in `workdir`, which reads it as
    Kubernetes does. With `namespace`, each object that names none takes it, as Argo CD applies it
    to the destination namespace of an Application (#7889, #7904). Kustomize gives none to the
    cluster-scoped kinds that it knows. Another cluster-scoped object, such as a custom resource of
    a cluster-scoped definition, takes it."""
    kustomization: dict[str, Any] = {"resources": ["chart.yaml"]}
    if namespace is not None:
        transformer = {
            "apiVersion": "builtin",
            "kind": "NamespaceTransformer",
            "metadata": {"name": "destination", "namespace": namespace},
            # An object keeps the namespace that it names. `none` stops only the RoleBinding step of
            # the transformer: Kustomize still gives a reference to a moved object, such as a
            # ServiceAccount subject or a webhook Service, its namespace, and reads `default` in a
            # reference as none.
            "unsetOnly": True,
            "setRoleBindingSubjects": "none",
            "fieldSpecs": [{"path": "metadata/namespace", "create": True}],
        }
        kustomization["transformers"] = [yaml.safe_dump(transformer)]
    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / "chart.yaml").write_text(stream, encoding="utf-8")
    (workdir / "kustomization.yaml").write_text(yaml.safe_dump(kustomization), encoding="utf-8")
    return build_manifest_path(workdir)


def _function_command(engine: str) -> list[str]:
    """The command that runs the `set-namespace` function with `engine`: no network, a read-only
    root file system and no capability, because the function reads and writes its `ResourceList`
    only (#7899)."""
    return [
        engine,
        "run",
        "--rm",
        "-i",
        "--network",
        "none",
        "--read-only",
        "--cap-drop",
        "all",
        _SET_NAMESPACE_IMAGE,
    ]


def _needs_namespace(document: Any) -> bool:
    """Whether `document` is a Kubernetes object that names no namespace: it holds `apiVersion`
    and `kind`, and its `metadata`, if any, names none. A document that names one keeps it, and
    the function would overwrite it. A kind in `_KINDS_THE_FUNCTION_CHANGES` stays out. Null
    `annotations` is an empty mapping (#7899)."""
    if not isinstance(document, dict) or not document.get("apiVersion") or not document.get("kind"):
        return False
    if document["kind"] in _KINDS_THE_FUNCTION_CHANGES:
        return False
    metadata = document.get("metadata", {})
    if not isinstance(metadata, dict) or metadata.get("namespace"):
        return False
    annotations = metadata.get("annotations")
    return annotations is None or isinstance(annotations, dict)


def _function_items(answer: str, command: list[str], sent: int) -> dict[int, dict[str, Any]]:
    """The items of the answer of the function by their index annotation, without it. Raise
    `ImagePinError` for an answer that is no `ResourceList`, a result of severity `error`, or an
    item that lacks its place or repeats one (#7899)."""
    try:
        resource_list = yaml.safe_load(answer)
    except yaml.YAMLError as exc:
        raise ImagePinError(f"{' '.join(command)} answered no YAML: {exc}") from exc
    if not isinstance(resource_list, dict) or not isinstance(resource_list.get("items"), list):
        raise ImagePinError(f"{' '.join(command)} answered no ResourceList with items")
    errors = [
        str(result.get("message", ""))
        for result in resource_list.get("results") or []
        if isinstance(result, dict) and result.get("severity") == "error"
    ]
    if errors:
        raise ImagePinError(f"{' '.join(command)} reported an error: {'; '.join(errors)}")
    answered: dict[int, dict[str, Any]] = {}
    for item in resource_list["items"]:
        annotations = (item.get("metadata") or {}).get("annotations") or {}
        try:
            index = int(annotations.pop(_INDEX_ANNOTATION))
        except (KeyError, ValueError, TypeError, AttributeError) as exc:
            raise ImagePinError(f"{' '.join(command)} answered an item with no place") from exc
        if not annotations:
            item["metadata"].pop("annotations")
        answered[index] = item
    if sorted(answered) != list(range(sent)):
        raise ImagePinError(f"{' '.join(command)} answered {len(answered)} of {sent} items")
    return answered


def _unnamed_objects(stream: str) -> list[tuple[int, int, dict[str, Any]]]:
    """The objects of the YAML `stream` that name no namespace, each with the start and the end of
    its text in `stream` (#7899)."""
    found: list[tuple[int, int, dict[str, Any]]] = []
    nodes = yaml.compose_all(stream, Loader=YAML_SAFE_LOADER)
    documents = yaml.load_all(stream, Loader=YAML_SAFE_LOADER)
    for node, document in zip(nodes, documents, strict=True):
        if _needs_namespace(document):
            found.append((node.start_mark.index, node.end_mark.index, document))
    return found


def _run_namespace_function(
    documents: list[dict[str, Any]], namespace: str
) -> dict[int, dict[str, Any]] | None:
    """Give `documents` to the `set-namespace` function in a container, and return its answer by
    the place of each document in the list, or None for a dry run, which starts no container
    (#7899)."""
    engine = next((name for name in _CONTAINER_ENGINES if check_binary(name)), None)
    if engine is None:
        raise ImagePinError(
            "Need a container engine for the namespace of a path folder: "
            f"found none of {' and '.join(_CONTAINER_ENGINES)} on PATH."
        )
    for index, document in enumerate(documents):
        metadata = document.setdefault("metadata", {})
        metadata["annotations"] = {
            **(metadata.get("annotations") or {}),
            _INDEX_ANNOTATION: str(index),
        }
    resource_list = {
        "apiVersion": "config.kubernetes.io/v1",
        "kind": "ResourceList",
        "items": documents,
        "functionConfig": {
            "apiVersion": "v1",
            "kind": "ConfigMap",
            "metadata": {"name": "namespace"},
            "data": {"namespace": namespace},
        },
    }
    command = _function_command(engine)
    proc = run_subprocess(
        command,
        input=yaml.safe_dump(resource_list, sort_keys=False),
        capture_output=True,
        text=True,
        check=False,
        timeout=DEFAULT_DOCKER_TIMEOUT_SECONDS,
    )
    if isinstance(proc, PlannedProcessResult):
        return None
    if proc.returncode != 0:
        raise ImagePinError(f"{' '.join(command)} failed: {(proc.stderr or '').strip()}")
    return _function_items(proc.stdout or "", command, len(documents))


_CRD_API_GROUP = "apiextensions.k8s.io"


def _kind_key(document: Mapping[str, Any]) -> tuple[str, str]:
    """The API group and the kind of an object: `apps/v1` is group `apps`, `v1` has group ``."""
    group = (
        str(document["apiVersion"]).partition("/")[0] if "/" in str(document["apiVersion"]) else ""
    )
    return group, str(document["kind"])


def _crd_scopes(stream: str) -> dict[tuple[str, str], str]:
    """The scope, `Namespaced` or `Cluster`, of each custom kind that a CRD in the YAML `stream`
    defines, by its API group and kind (#8091)."""
    scopes: dict[tuple[str, str], str] = {}
    for document in yaml.load_all(stream, Loader=YAML_SAFE_LOADER):
        if not isinstance(document, dict) or document.get("kind") != "CustomResourceDefinition":
            continue
        if not str(document.get("apiVersion", "")).startswith(f"{_CRD_API_GROUP}/"):
            continue
        spec = document.get("spec")
        if not isinstance(spec, dict) or not isinstance(spec.get("names"), dict):
            continue
        group, kind, scope = spec.get("group"), spec["names"].get("kind"), spec.get("scope")
        if isinstance(group, str) and isinstance(kind, str) and scope in ("Namespaced", "Cluster"):
            scopes[(group, kind)] = scope
    return scopes


def _namespaced_text(document: dict[str, Any], namespace: str, ends_with_newline: bool) -> str:
    """The YAML text of `document` with `namespace` on it (#8091)."""
    document.setdefault("metadata", {})["namespace"] = namespace
    text = yaml.safe_dump(document, sort_keys=False)
    return text if ends_with_newline else text.rstrip("\n")


def _namespace_folder_stream(stream: str, namespace: str) -> str:
    """The YAML `stream` of a path folder with no kustomization, with `namespace` on each object
    that names none, as Argo CD applies the namespace of the destination of an Application. The
    `set-namespace` function of the KRM function catalog gives it, as a container, only the objects
    that name no namespace: it skips the cluster-scoped kinds, and it would overwrite one that
    names a namespace. It cannot read the scope of a custom kind, so the lint reads `spec.scope` of
    each CRD in the folder: a custom resource of a `Namespaced` kind gets the namespace here, and
    one of a `Cluster` kind keeps none; neither goes to the function (#8091). The step keeps every
    other document, and each answered object in its place, as the files hold them (#7899)."""
    sent = _unnamed_objects(stream)
    if not sent:
        return stream
    scopes = _crd_scopes(stream)
    scope_of = [scopes.get(_kind_key(document)) for _, _, document in sent]
    for_function = [index for index, scope in enumerate(scope_of) if scope is None]
    slot = {index: n for n, index in enumerate(for_function)}
    answered: dict[int, dict[str, Any]] | None = {}
    if for_function:
        answered = _run_namespace_function([sent[index][2] for index in for_function], namespace)
    result = stream
    for index in reversed(range(len(sent))):
        start, end, document = sent[index]
        ends_with_newline = stream[start:end].endswith("\n")
        if scope_of[index] == "Cluster":
            continue
        if scope_of[index] == "Namespaced":
            text = _namespaced_text(document, namespace, ends_with_newline)
        elif answered is None:
            continue
        else:
            text = yaml.safe_dump(answered[slot[index]], sort_keys=False)
            if not ends_with_newline:
                text = text.rstrip("\n")
        result = result[:start] + text + result[end:]
    return result


def _render_chart(command: list[str], workdir: Path, namespace: str | None = None) -> str:
    """Render a chart with `command`, then build its output in `namespace` (`_kustomize_stream`).

    Temporary download failures retry up to `_CHART_RENDER_ATTEMPTS` times via `tenacity` (#8046).
    """

    def _run_helm_template() -> Any:
        proc = run_subprocess(
            command,
            capture_output=True,
            text=True,
            check=False,
            timeout=DEFAULT_SUBPROCESS_TIMEOUT_SECONDS,
        )
        if isinstance(proc, PlannedProcessResult):
            return proc
        if proc.returncode != 0:
            stderr = (proc.stderr or "").strip()
            if _is_transient_chart_failure(stderr):
                raise _TransientChartError(stderr)
            raise ImagePinError(f"{' '.join(command[:3])} failed: {stderr}")
        return proc

    retrying = tenacity.Retrying(
        stop=tenacity.stop_after_attempt(_CHART_RENDER_ATTEMPTS),
        retry=tenacity.retry_if_exception_type(_TransientChartError),
        wait=tenacity.wait_exponential_jitter(initial=1.0, max=4.0, jitter=1.0),
        sleep=clock.sleep,
        reraise=True,
    )
    try:
        proc = retrying(_run_helm_template)
    except _TransientChartError as exc:
        raise ImagePinError(
            f"{' '.join(command[:4])} failed after {_CHART_RENDER_ATTEMPTS} attempts: {exc.stderr}"
        ) from exc
    if isinstance(proc, PlannedProcessResult):
        return ""
    return _kustomize_stream(proc.stdout or "", workdir, namespace)


def _destination_namespace(doc: Mapping[str, Any]) -> str | None:
    """The namespace that the destination of an Application names, or None when it names none."""
    destination = (doc.get("spec") or {}).get("destination") or {}
    return str(destination.get("namespace") or "") or None


def _application_context(
    doc: Mapping[str, Any],
) -> tuple[str, list[dict[str, Any]], dict[str, Any]]:
    """The namespace that `helm template` gets, the sources, and the `$ref` sources."""
    sources = application_sources(doc)
    return _destination_namespace(doc) or "default", sources, ref_sources(sources)


def application_chart_commands(
    trees: SourceTrees, name: str, doc: Mapping[str, Any]
) -> Iterator[list[str]]:
    """Each `helm template` command of the chart sources of an Application, built once for both
    the dry-run plan and the render (#7371)."""
    namespace, sources, refs = _application_context(doc)
    render_root = trees.workdir / "charts"
    for index, source in enumerate(sources):
        if "chart" in source:
            yield _chart_command(
                trees, name, source, namespace, refs, render_root / f"{name}-{index}"
            )


def _has_kubernetes_object(rendered: str) -> bool:
    """Whether *rendered* holds at least one YAML mapping object."""
    return any(
        isinstance(doc, yaml.MappingNode)
        for doc in yaml.compose_all(rendered, Loader=YAML_SAFE_LOADER)
    )


def _write_application_sources(
    trees: SourceTrees,
    name: str,
    doc: Mapping[str, Any],
    renders: Path,
    builds: Path,
    *,
    charts: bool,
    require_chart_objects: bool,
) -> None:
    """Render every path source of Application *name*, and with `charts` every chart source, into
    `<renders>/<name>-<index>.yaml` (#6106). Each chart render, and each Kustomize build of a path
    source, takes the namespace that the destination of the Application names. A path folder with
    no kustomization takes it through the `set-namespace` function (#7899)."""
    namespace, sources, refs = _application_context(doc)
    destination = _destination_namespace(doc)
    for index, source in enumerate(sources):
        if "chart" in source:
            if not charts:
                continue
            render_dir = builds / f"{name}-{index}"
            command = _chart_command(trees, name, source, namespace, refs, render_dir)
            rendered = _render_chart(command, render_dir, destination)
            if require_chart_objects and not _has_kubernetes_object(rendered):
                raise ImagePinError(
                    MESSAGES.k8s.kube_linter_empty_chart.format(
                        application=name, chart=str(source["chart"])
                    )
                )
            (renders / f"{name}-{index}.yaml").write_text(rendered, encoding="utf-8")
        elif "path" in source:
            folder = path_source_folder(trees, source)
            if folder is None:
                continue
            rendered = build_path_source(folder, source)
            if destination is not None:
                if is_kustomization(folder):
                    rendered = _kustomize_stream(rendered, builds / f"{name}-{index}", destination)
                else:
                    rendered = _namespace_folder_stream(rendered, destination)
            (renders / f"{name}-{index}.yaml").write_text(rendered, encoding="utf-8")


def chart_sources(env: EnvironmentTree) -> list[str]:
    """Each Helm chart source of the Applications of `env`, as `<application>/<chart>`."""
    return [
        f"{name}/{source['chart']}"
        for name, doc in sorted(discover_argocd_applications(env.application_dirs).items())
        for source in application_sources(doc)
        if "chart" in source
    ]


def write_application_renders(
    env: EnvironmentTree,
    workdir: Path,
    *,
    origin_url: str | None = None,
    charts: bool = True,
    require_chart_objects: bool = True,
) -> Path:
    """Build each path source, and with `charts` each Helm chart source, of each Application of
    `env` into `<workdir>/renders/<application>-<index>.yaml`, and return that folder (#6106)."""
    origin = normalize_git_url(origin_url or repository_origin(env.repo))
    trees = SourceTrees(env.repo, origin, workdir / "sources")
    renders = workdir / "renders"
    builds = workdir / "builds"
    renders.mkdir(parents=True)
    builds.mkdir(parents=True)
    applications = sorted(discover_argocd_applications(env.application_dirs).items())

    with ThreadPoolExecutor(max_workers=render_worker_count()) as pool:
        map_stopping_at_failure(
            pool,
            lambda item: _write_application_sources(
                trees,
                item[0],
                item[1],
                renders,
                builds,
                charts=charts,
                require_chart_objects=require_chart_objects,
            ),
            applications,
        )
    return renders


def application_renders(
    trees: SourceTrees, name: str, doc: dict[str, Any], workdir: Path
) -> Iterator[tuple[str, list[str] | None]]:
    """Each rendered source of an Application, with the chart command that rendered it. A dry run
    renders no path source of another repository, because it fetches nothing."""
    namespace, sources, refs = _application_context(doc)
    for index, source in enumerate(sources):
        if "chart" in source:
            render_dir = workdir / f"{name}-{index}"
            command = _chart_command(trees, name, source, namespace, refs, render_dir)
            yield _render_chart(command, render_dir), command
        elif "path" in source:
            rendered = render_path_source(trees, source)
            if rendered is not None:
                yield rendered, None


@dataclass(frozen=True)
class _Render:
    """What one Application's sources name."""

    name: str
    images: tuple[str, ...]
    managed: tuple[str, ...]
    planned: tuple[tuple[str, ...], ...]
    operator_versioned: tuple[str, ...] = ()
    chart_versioned: tuple[str, ...] = ()
    named: tuple[str, ...] = ()


def _render_application(
    trees: SourceTrees, name: str, doc: dict[str, Any], workdir: Path
) -> _Render:
    images: list[str] = []
    managed: list[str] = []
    planned: list[tuple[str, ...]] = []
    operator_versioned: list[str] = []
    chart_versioned: list[str] = []
    named: list[str] = []
    for rendered, command in application_renders(trees, name, doc, workdir):
        if command is not None and not rendered:
            planned.append(tuple(command))
        entries = _image_entries(rendered)
        # A path source names each of its images. A chart names those whose tag no value moves.
        values = _value_file_texts(command) if command is not None and entries else None
        for image, _, _ in entries:
            by_chart = values is not None and not _names_tag(values, image)
            (chart_versioned if by_chart else named).append(image)
        images.extend(image for image, _, _ in entries)
        operator_versioned.extend(image for image, _, is_op in entries if is_op)
        managed.extend(updater_repositories(rendered))
    return _Render(
        name,
        tuple(images),
        tuple(managed),
        tuple(planned),
        tuple(operator_versioned),
        tuple(chart_versioned),
        tuple(named),
    )


def collect_image_pins(
    env: EnvironmentTree, *, origin_url: str | None = None, managed: Iterable[str] = ()
) -> ImagePins:
    """Render every Argo CD Application of the environment tree `env`, a few at a time, and sort
    the images they name. A git source of the origin of `env.repo` (or `origin_url`) reads the
    checkout. `managed` names more repositories whose tag the deploy sets."""
    env.require_applications()
    documents = sorted(discover_argocd_applications(env.application_dirs).items())
    origin = normalize_git_url(origin_url or repository_origin(env.repo))
    with tempfile.TemporaryDirectory(prefix="image-pins-") as tmp:
        trees = SourceTrees(env.repo, origin, Path(tmp) / "sources")
        with ThreadPoolExecutor(max_workers=render_worker_count()) as pool:
            renders = map_stopping_at_failure(
                pool,
                lambda item: _render_application(trees, item[0], item[1], Path(tmp)),
                documents,
            )
    _require_images(renders, str(env.root))
    pins = _sorted_pins(renders, managed)
    return replace(pins, planned=(*trees.planned, *pins.planned), fetches=trees.planned)


def collect_kustomization_pins(path: Path, *, managed: Iterable[str] = ()) -> ImagePins:
    """Build the kustomization folder `path`, such as the product base `k8s/devops`, as a path
    source of an Application builds, and sort the images it names. The folder is the name of the
    Application in the result. A folder holds no `ImageUpdater` object, so `managed` names each
    repository whose tag the deploy sets."""
    target = path.resolve()
    rendered = build_manifest_path(target)
    planned = () if rendered else ((*_KUSTOMIZE, str(target)),)
    entries = _image_entries(rendered)
    render = _Render(
        str(path),
        tuple(image for image, _, _ in entries),
        tuple(updater_repositories(rendered)),
        planned,
        tuple(image for image, _, is_op in entries if is_op),
    )
    _require_images([render], str(path))
    return _sorted_pins([render], managed)


def _require_images(renders: list[_Render], source: str) -> None:
    """Refuse renders that name no image: a check that read none proved nothing. A dry run builds
    nothing, so it has none to count."""
    if not is_dry_run() and not any(render.images for render in renders):
        raise ImagePinError(MESSAGES.k8s.image_pins_none.format(source=source))


def _sorted_pins(renders: list[_Render], extra_managed: Iterable[str] = ()) -> ImagePins:
    """The images of the renders, sorted: managed, `latest`, local and pinned. A repository of
    `extra_managed` is managed, as a repository that an `ImageUpdater` object names."""
    named: dict[str, set[str]] = {}
    managed = {"/".join(image_reference(name)) for name in extra_managed}
    planned: list[tuple[str, ...]] = []
    for render in renders:
        for image in render.images:
            named.setdefault(image, set()).add(render.name)
        managed.update(render.managed)
        planned.extend(render.planned)
    pinned: dict[str, tuple[str, ...]] = {}
    local: dict[str, tuple[str, ...]] = {}
    latest: dict[str, tuple[str, ...]] = {}
    unpinned: dict[str, tuple[str, ...]] = {}
    operator_versioned: set[str] = set()
    for render in renders:
        operator_versioned.update(render.operator_versioned)
    # An image that one source names needs a digest, even when a chart chooses it elsewhere.
    chart_only = {image for render in renders for image in render.chart_versioned} - {
        image for render in renders for image in render.named
    }
    chart_versioned: dict[str, tuple[str, ...]] = {}
    for image, applications in sorted(named.items()):
        registry, repository = image_reference(image)
        if f"{registry}/{repository}" in managed:
            continue
        if names_latest(image):
            target = latest
        elif is_local_registry(registry):
            target = local
        elif names_digest(image) or image in operator_versioned:
            target = pinned
        elif image in chart_only:
            target = pinned
            chart_versioned[image] = tuple(sorted(applications))
        else:
            target = unpinned
        target[image] = tuple(sorted(applications))
    return ImagePins(
        pinned=pinned,
        managed=tuple(sorted(managed)),
        local=local,
        latest=latest,
        unpinned=unpinned,
        chart_versioned=chart_versioned,
        planned=tuple(planned),
    )


def resolve_image(
    image: str, applications: tuple[str, ...], client: httpx2.Client, *, timeout: float
) -> PinResolution:
    """Resolve `image` in its registry as an anonymous client, without pulling it.

    A registry that refuses the read, does not answer, or is on an address the client's egress level
    refuses gives a resolution with its error, not an exception: the other pins are still read.
    """
    registry, _ = image_reference(image)
    try:
        digest = tag_digest(image, client, timeout=timeout)
    except (RegistryReadError, SSRFBlockedError, httpx2.HTTPError) as exc:
        return PinResolution(image, applications, registry, None, str(exc))
    return PinResolution(image, applications, registry, digest, None)


def resolve_image_pins(
    pins: ImagePins, client: httpx2.Client, *, timeout: float
) -> list[PinResolution]:
    """Resolve each pinned image once, a few at a time, with one client."""

    def resolve(item: tuple[str, tuple[str, ...]]) -> PinResolution:
        return resolve_image(item[0], item[1], client, timeout=timeout)

    with ThreadPoolExecutor(max_workers=_RESOLVE_WORKERS) as pool:
        return list(pool.map(resolve, pins.pinned.items()))
