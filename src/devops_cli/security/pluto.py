"""Fairwinds Pluto deprecated Kubernetes API scanner integration."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar

import yaml

from devops_cli.ai.review_schema import Finding
from devops_cli.config.commands import BIN_PLUTO, build_pluto_cmd
from devops_cli.config.constants import CONST_KUSTOMIZE_API_GROUP
from devops_cli.core.serialization import YAML_SAFE_LOADER
from devops_cli.lang import MESSAGES
from devops_cli.review.manifests import manifest_object_key
from devops_cli.security.base import BaseSecurityScanner, ScanOutcome
from devops_cli.security.kubelinter import manifest_location

if TYPE_CHECKING:
    from devops_cli.security.tool_executor import ToolExecutor

logger = logging.getLogger(__name__)


def _pluto_finding(item: dict[str, Any], target_path: str) -> Finding:
    """One item of a Pluto report as a Finding at its manifest and object.

    Pluto writes the object's `name` and `namespace` and its `api`: `kind`, `version`,
    `deprecated-in`, `removed-in` and `replacement-api`, which is empty when Kubernetes has no
    replacement. `filePath` is Pluto's working directory joined to the path that it read, so from
    another directory it climbs out with `..`. The object is `Kind/namespace/name`, or `Kind/name`
    without a namespace, as kube-linter names it.
    """
    api = item["api"]
    kind, version, name = api["kind"], api["version"], item["name"]
    namespace = item.get("namespace") or ""
    symbol = manifest_object_key(kind, name, namespace)
    removed = bool(item.get("removed"))
    status, release = (
        ("removed", api["removed-in"]) if removed else ("deprecated", api["deprecated-in"])
    )
    replacement = api.get("replacement-api") or ""
    manifest = os.path.normpath(item["filePath"]) if item.get("filePath") else target_path
    if replacement:
        moved = f"Use {replacement}."
        fix = f"Change apiVersion from {version} to {replacement}."
    else:
        moved = "Kubernetes has no replacement API."
        fix = f"Remove {kind} '{name}': no Kubernetes API replaces {version}."
    return Finding(
        severity="HIGH" if removed else "MEDIUM",
        location=f"{manifest_location(manifest, target_path)}:{symbol}",
        title=f"[{status.title()} API] {kind} '{name}' uses {version}",
        description=f"{kind} '{name}' uses {version}, which Kubernetes {status} in {release}. {moved}",
        fix=fix,
        confidence_score=None,
    )


def parse_pluto_json(data: dict[str, Any], target_path: str = "") -> list[Finding]:
    """The findings of a Pluto JSON report: one for each item. A report that finds nothing has no
    `items`."""
    return [_pluto_finding(item, target_path) for item in data.get("items") or []]


class PlutoScanner(BaseSecurityScanner):
    """Declarative security scanner adapter for Fairwinds Pluto deprecated K8s API detector."""

    name: str = "pluto"
    binary_name: str = BIN_PLUTO
    gating: ClassVar[bool] = True

    def build_command(self, target_path: Path, **kwargs: Any) -> list[str]:
        """Build argument command list for invoking Pluto."""
        from devops_cli.review.canary import (
            normalize_kubernetes_version,
            resolve_review_kubernetes_version,
        )

        target_abs = target_path.resolve() if target_path.exists() else target_path
        k8s_ver = normalize_kubernetes_version(
            kwargs.get("kubernetes_version")
        ) or resolve_review_kubernetes_version(tree=kwargs.get("tree"))
        target_versions = f"k8s={k8s_ver}" if k8s_ver else None
        return build_pluto_cmd(
            target_abs,
            binary_name=self.binary_name,
            target_versions=target_versions,
            cwd=kwargs.get("cwd"),
        )

    def parse_output(self, data: Any, target_path: Path) -> list[Finding]:
        """Parse raw Pluto JSON payload into Finding models."""
        if isinstance(data, dict):
            return parse_pluto_json(data, target_path=str(target_path))
        return []

    def dry_run_scan(self, target_path: Path, **kwargs: Any) -> list[Finding]:
        """Return simulated Pluto findings for dry-run validation."""
        return [
            Finding(
                severity="HIGH",
                location=f"{target_path}:Deployment/dry-run-spec",
                title="[DRY-RUN] Simulated Pluto Deprecated K8s API Detection",
                description="Pluto deprecated API detection simulation mode active.",
                fix="Update apiVersion to apps/v1 (dry-run mode)",
                confidence_score=None,
            )
        ]


def _is_object(document: Any) -> bool:
    """Report whether a YAML document is an object of a cluster: it has an `apiVersion` and a
    `kind`, and Kustomize is not its reader. A Helm `Chart.yaml` has no `kind`."""
    if not isinstance(document, dict) or not document.get("kind"):
        return False
    version = str(document.get("apiVersion") or "")
    return bool(version) and not version.startswith(f"{CONST_KUSTOMIZE_API_GROUP}/")


def _holds_object(target: Path) -> bool:
    """Report whether the target holds a Kubernetes object that Pluto can read.

    Pluto reads each file of a folder, whatever its name, and also one that git ignores, such as
    the render of a chart. It skips a file that it cannot parse, such as a Helm template or one with
    a broken UTF-8 byte, and names none of them."""
    for path in [target] if target.is_file() else target.rglob("*"):
        try:
            documents = list(yaml.load_all(path.read_bytes(), Loader=YAML_SAFE_LOADER))
        except (OSError, ValueError, yaml.YAMLError) as exc:
            logger.debug("Could not read YAML in %s: %s", path, exc)
            continue
        if any(_is_object(document) for document in documents):
            return True
    return False


def run_pluto_scan(
    target: Path,
    *,
    isolated: bool = False,
    tree: Path | None = None,
    kubernetes_version: str | None = None,
    require_version: bool = False,
    require_objects: bool = False,
    tool_executor: ToolExecutor | None = None,
) -> ScanOutcome:
    """Execute Pluto deprecated API scanner and return scan outcome; `isolated` for a review.

    Pluto reads no config or ignore file, so an isolated scan only runs it outside the tree.
    Pluto also reports nothing for a target with no Kubernetes object. With `require_objects`, such
    a scan is `not_applicable`, not a scan with no finding.
    """
    from devops_cli.review.canary import (
        normalize_kubernetes_version,
        resolve_review_kubernetes_version,
    )

    k8s_ver = normalize_kubernetes_version(kubernetes_version) or resolve_review_kubernetes_version(
        tree=tree
    )
    if k8s_ver is None and (require_version or tree is not None):
        return ScanOutcome(
            status="coverage_gap",
            findings=[],
            reason="missing review.kubernetes_version in .devops/review.toml",
        )
    scanner = PlutoScanner(tool_executor)
    outcome = scanner.scan(
        target,
        isolated=isolated,
        tree=tree,
        kubernetes_version=k8s_ver,
    )
    found_nothing = outcome.status == "ran" and not outcome.findings
    if require_objects and found_nothing and not _holds_object(target):
        return ScanOutcome("not_applicable", [], MESSAGES.scan.no_kubernetes_manifest)
    return outcome


__all__ = [
    "PlutoScanner",
    "parse_pluto_json",
    "run_pluto_scan",
]
