"""Kubeconform, the Kubernetes manifest validator against the JSON schemas, found on PATH (#2214,
#4362)."""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any, ClassVar, Final

from devops_cli.ai.review_schema import Finding
from devops_cli.config.commands import build_kubeconform_schema_args
from devops_cli.config.constants import (
    CONST_K8S_MANIFEST_EXTENSIONS,
    CONST_KUBECONFORM_FINDING_STATUSES,
    CONST_KUBECONFORM_STATUS_INVALID,
    CONST_KUSTOMIZE_API_GROUP,
    CONST_MAX_INSPECT_FILE_SIZE_BYTES,
)
from devops_cli.config.defaults import (
    DEFAULT_KUBECONFORM_VERSION,
    DEFAULT_SECURITY_SCANNER_TIMEOUT_SECONDS,
)
from devops_cli.core.repo import list_repo_files
from devops_cli.core.serialization import YAML_SAFE_LOADER
from devops_cli.lang import MESSAGES
from devops_cli.review.manifests import manifest_object_key
from devops_cli.security.base import BaseSecurityScanner, ScanOutcome
from devops_cli.security.kubelinter import manifest_location
from devops_cli.telemetry import trace_span

logger = logging.getLogger(__name__)

# The suffixes of a YAML file that the adapter gives to kubeconform when it does not parse. A JSON
# file is not YAML, and #11303 names YAML files.
_UNPARSEABLE_YAML_SUFFIXES: Final[frozenset[str]] = frozenset({".yaml", ".yml"})

# The file name that Helm reads as the metadata of a chart. Helm needs `apiVersion` and no `kind`.
_CHART_METADATA_FILENAME: Final = "Chart.yaml"


def _parse_documents(f: Path) -> list[Any] | None:
    """Parse a YAML file into documents, or return ``None`` if it cannot be parsed."""
    import yaml

    try:
        return list(yaml.safe_load_all(f.read_text(encoding="utf-8", errors="replace")))
    except Exception as exc:  # noqa: BLE001
        logger.debug("Could not parse YAML in %s: %s", f, exc)
        return None


def _is_manifest_document(document: Any) -> bool:
    """Report whether a YAML document is a Kubernetes manifest.

    `apiVersion` is the discriminator, not `kind`. Helm charts legitimately expose `kind` as
    a values key, so keying on it reports correct values files as broken manifests. Across
    this repository every real manifest declares both fields.

    A document omitting `apiVersion` is therefore skipped. That trades away detection of a
    manifest missing it entirely, which `kubectl apply` rejects immediately with a clearer
    message, for not flagging correct files -- the failure that teaches people to ignore a
    validator.
    """
    return isinstance(document, dict) and "apiVersion" in document


def is_kubernetes_manifest(path: Path | str) -> bool:
    """Report whether a file exists and contains a Kubernetes manifest document."""
    p = Path(path)
    if not (p.is_file() and p.suffix.lower() in CONST_K8S_MANIFEST_EXTENSIONS):
        return False
    try:
        if p.stat().st_size > CONST_MAX_INSPECT_FILE_SIZE_BYTES:
            return False
        content = p.read_text(encoding="utf-8", errors="replace")
        if "apiVersion" not in content:
            return False
        if p.suffix.lower() == ".json":
            data = json.loads(content)
            return _is_manifest_document(data)
        documents = _parse_documents(p)
        return bool(documents and any(_is_manifest_document(doc) for doc in documents))
    except Exception:  # noqa: BLE001
        return False


def _has_api_version_key(node: Any) -> bool:
    """Report whether a composed YAML document is a mapping with the top-level key `apiVersion`."""
    import yaml

    return isinstance(node, yaml.MappingNode) and any(
        isinstance(key, yaml.ScalarNode) and key.value == "apiVersion" for key, _ in node.value
    )


def _is_helm_template(path: Path, text: str) -> bool:
    """Report whether a file holds `{{` and `}}` and lies below the `templates` directory of a
    Helm chart, which is a directory that holds a `Chart.yaml`.

    The brackets alone make no Helm template: an Argo template or an alert rule also holds them.
    The rule reads the directories above the file, not the target, so it gives one answer for a
    chart, its `templates` directory and one file of it (#11462).
    """
    if "{{" not in text or "}}" not in text:
        return False
    folder = path.parent.resolve()
    return any(
        parent.name == "templates" and (parent.parent / "Chart.yaml").is_file()
        for parent in (folder, *folder.parents)
    )


def _is_unparseable_yaml(path: Path) -> bool:
    """Report whether a YAML file does not parse and is not a Helm template.

    `_parse_documents` also returns `None` for correct YAML that PyYAML cannot construct, such as
    an `mkdocs.yml` with a `!!python/name:` tag or a GitLab CI file with a `!reference` tag.
    kubeconform reports each of those as `statusError` with `missing 'kind' key`, which would be a
    HIGH finding for a correct file. So the file qualifies only when `yaml.compose_all` cannot
    compose it, or when it composes a document with the top-level key `apiVersion`, which is a
    manifest that PyYAML cannot construct (#11303).
    """
    import yaml

    if not (path.is_file() and path.suffix.lower() in _UNPARSEABLE_YAML_SUFFIXES):
        return False
    try:
        if path.stat().st_size > CONST_MAX_INSPECT_FILE_SIZE_BYTES:
            return False
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    if _parse_documents(path) is not None:
        return False
    if _is_helm_template(path, text):
        return False
    try:
        documents = list(yaml.compose_all(text, Loader=YAML_SAFE_LOADER))
    except yaml.YAMLError:
        return True
    return any(_has_api_version_key(document) for document in documents)


def _is_kustomization_document(document: Any) -> bool:
    """Report whether a document has the API group of Kustomize. Kustomize needs no `kind`."""
    version = document.get("apiVersion") if isinstance(document, dict) else None
    return isinstance(version, str) and version.startswith(f"{CONST_KUSTOMIZE_API_GROUP}/")


def _documents_naming_kustomize(path: Path) -> list[Any]:
    """The documents of a file whose text holds the API group of Kustomize, else none.

    `is_kubernetes_manifest` already parsed the file, and a second parse of each manifest is slow.
    So the text decides first if this file needs one."""
    if CONST_KUSTOMIZE_API_GROUP not in path.read_text(encoding="utf-8", errors="replace"):
        return []
    return _parse_documents(path) or []


def _is_kustomization_only(path: Path) -> bool:
    """Report whether a file holds manifest documents and each is a kustomization document."""
    manifests = [doc for doc in _documents_naming_kustomize(path) if _is_manifest_document(doc)]
    return bool(manifests) and all(_is_kustomization_document(doc) for doc in manifests)


def _is_chart_metadata_only(path: Path) -> bool:
    """Report whether a file is a Helm chart metadata file, which Helm names `Chart.yaml` and gives
    no `kind`: the file holds manifest documents and each has no `kind` key.

    `Chart.yaml` needs `apiVersion`, so kubeconform gets it and reports `missing 'kind' key`. Yet it
    is no object of a cluster, and kubeconform has no schema for it (#11582). The file name decides
    first, so a normal manifest needs no second parse."""
    if path.name != _CHART_METADATA_FILENAME:
        return False
    manifests = [doc for doc in _parse_documents(path) or [] if _is_manifest_document(doc)]
    return bool(manifests) and all("kind" not in doc for doc in manifests)


def _kustomization_skips(paths: Sequence[Path]) -> list[str]:
    """The distinct `<apiVersion>/<kind>` of the kustomization documents of the files, in order.

    kubeconform splits `-skip` at each comma, so a name with a comma could skip another kind, such
    as each Pod of the target. Such a document gets no skip (#11463)."""
    names = (
        f"{doc['apiVersion']}/{doc['kind']}"
        for path in paths
        for doc in _documents_naming_kustomize(path)
        if _is_kustomization_document(doc) and isinstance(doc.get("kind"), str) and doc["kind"]
    )
    return list(dict.fromkeys(name for name in names if "," not in name))


def kubernetes_manifests(target: Path) -> list[Path]:
    """The files of `target` that kubeconform validates: the target when it is a manifest, else
    each Kubernetes manifest below it that git lists and does not ignore, and each YAML file that
    does not parse and is not a Helm template.

    kubeconform reads each YAML and JSON file of a directory that it is given, and reports each
    file that is not a manifest as a resource that it could not validate. A Helm values file, a
    Helm template, a workflow and a dashboard are such files (#2214). A YAML file that does not
    parse is no manifest, but kubeconform reports it as `statusError`, so it becomes a finding
    (#11303). A file that holds only kustomization documents stays out, whatever its name:
    Kustomize reads it, it is no object of a cluster, and kubeconform has no schema for it
    (#11463). A Helm `Chart.yaml` whose manifest documents all hold no `kind` stays out too
    (#11582).
    """
    return [
        path
        for path in list_repo_files(target)
        if (is_kubernetes_manifest(path) or _is_unparseable_yaml(path))
        and not _is_kustomization_only(path)
        and not _is_chart_metadata_only(path)
    ]


def _kubeconform_finding(resource: dict[str, Any], target_path: str) -> Finding:
    """One resource of a kubeconform report as a HIGH finding at its manifest and object.

    kubeconform writes the `filename`, `kind`, `name`, `status` and `msg` of each resource, and
    `validationErrors` for an invalid one, but no namespace and no line. The object is
    `Kind/name`, as kube-linter and Pluto name it. A resource that kubeconform could not read,
    such as a file that is not YAML, has an empty `kind`, and is named by its manifest alone.
    """
    manifest = manifest_location(resource["filename"], target_path)
    kind, name, status = resource["kind"], resource["name"], resource["status"]
    location = f"{manifest}:{manifest_object_key(kind, name)}" if kind else manifest
    subject = f"{kind} '{name}'" if kind else manifest
    if status == CONST_KUBECONFORM_STATUS_INVALID:
        errors = "; ".join(
            f"{error['path']}: {error['msg']}" if error["path"] else error["msg"]
            for error in resource.get("validationErrors") or []
        )
        title = f"[Kubeconform {status}] {subject} does not match its schema"
        fix = (
            f"Correct the resource to match its schema: {errors}."
            if errors
            else "Correct the resource to match its schema."
        )
    else:
        title = f"[Kubeconform {status}] {subject} could not be validated"
        fix = (
            "Correct the resource so that kubeconform can read it, or give kubeconform a schema "
            "for its kind."
        )
    return Finding(
        severity="HIGH",
        location=location,
        title=title,
        description=resource["msg"],
        fix=fix,
        confidence_score=None,
    )


def parse_kubeconform_json(data: dict[str, Any], target_path: str = "") -> list[Finding]:
    """The findings of the one JSON object that `kubeconform -output json` writes: one for each
    resource with `statusInvalid` or `statusError`, in the order of the report. A resource that
    is valid or that kubeconform skipped, which only `-verbose` lists, is no finding."""
    return [
        _kubeconform_finding(resource, target_path)
        for resource in data["resources"]
        if resource["status"] in CONST_KUBECONFORM_FINDING_STATUSES
    ]


class KubeconformScanner(BaseSecurityScanner):
    """Declarative security scanner adapter for Kubeconform OpenAPI manifest validator."""

    name: str = "kubeconform"
    binary_name: str = "kubeconform"
    gating: ClassVar[bool] = True

    def is_applicable(self, target_path: Any, **kwargs: Any) -> tuple[bool, str]:
        """Applicable where the target holds a Kubernetes manifest or a YAML file that does not
        parse and is not a Helm template. A Helm `Chart.yaml` without a `kind` stays out, so a
        target with only that file is not applicable."""
        if kubernetes_manifests(Path(target_path)):
            return True, ""
        return False, MESSAGES.scan.kubeconform_not_applicable

    def build_command(
        self,
        target_path: Path,
        k8s_version: str = DEFAULT_KUBECONFORM_VERSION,
        strict: bool = True,
        schema_locations: Sequence[str] = (),
        **kwargs: Any,
    ) -> list[str]:
        """The kubeconform command that validates the manifests of the target, and each YAML file
        that does not parse, each by its path, and no Helm `Chart.yaml` without a `kind`.

        The default schema location stays in use beside `schema_locations`. In a file that also
        holds another manifest, `-skip` names each kustomization document (#11463)."""
        cmd = [self.binary_name, "-output", "json", "-kubernetes-version", k8s_version]
        if strict:
            cmd.append("-strict")
        cmd.extend(build_kubeconform_schema_args(schema_locations))
        manifests = kubernetes_manifests(Path(target_path))
        if skips := _kustomization_skips(manifests):
            cmd.extend(["-skip", ",".join(skips)])
        cmd.extend(str(path) for path in manifests)
        return cmd

    def parse_output(self, data: Any, target_path: Path) -> list[Finding]:
        """Parse the one JSON object that kubeconform writes into Finding models."""
        return parse_kubeconform_json(data, target_path=str(target_path))


@trace_span("k8s.kubeconform")
def run_kubeconform_validation(
    manifest_path: Path,
    k8s_version: str = DEFAULT_KUBECONFORM_VERSION,
    strict: bool = True,
    timeout: float = DEFAULT_SECURITY_SCANNER_TIMEOUT_SECONDS,
    schema_locations: Sequence[str] = (),
) -> ScanOutcome:
    """Validate Kubernetes manifests against target version schema using Kubeconform.

    kubeconform reads the distinct `schema_locations` in their order. The default location comes
    first when they do not hold `default`. A relative path is a path of the folder of the
    manifests, because kubeconform starts there."""
    scanner = KubeconformScanner()
    return scanner.scan(
        manifest_path,
        timeout=timeout,
        k8s_version=k8s_version,
        strict=strict,
        schema_locations=schema_locations,
    )


__all__ = [
    "KubeconformScanner",
    "is_kubernetes_manifest",
    "kubernetes_manifests",
    "parse_kubeconform_json",
    "run_kubeconform_validation",
]
