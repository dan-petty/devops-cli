"""Validate rendered product Kubernetes manifests against OpenAPI and CRD schemas (#5084).

Kubeconform runs in strict mode on the rendered `kubectl kustomize k8s/devops` output with
`-schema-location default` and a commit-pinned `datreeio/CRDs-catalog` schema location.
Custom resources with no schema fail unless `k8s/kubeconform-skip.yaml` lists their kind with
a non-empty reason.
"""

from __future__ import annotations

import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Final

import yaml

from devops_cli.security.kubeconform import KubeconformScanner, run_kubeconform_validation
from tests.gate.k8s_render import kustomize
from tests.support.paths import REPO_ROOT

DEVOPS_DIR: Final[Path] = REPO_ROOT / "k8s" / "devops"
SKIP_FILE: Final[Path] = REPO_ROOT / "k8s" / "kubeconform-skip.yaml"

CRD_CATALOG_COMMIT: Final[str] = "b50f3fbc45169a14b6d2d3f767b32fd96ef4a3fa"
CRD_CATALOG_SCHEMA_LOCATION: Final[str] = (
    f"https://raw.githubusercontent.com/datreeio/CRDs-catalog/{CRD_CATALOG_COMMIT}/"
    "{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json"
)
KUBECONFORM_SCHEMA_LOCATIONS: Final[tuple[str, ...]] = (
    "default",
    CRD_CATALOG_SCHEMA_LOCATION,
)
_MISSING_SCHEMA_PREFIX: Final[str] = "could not find schema for "


def kubeconform_command(
    manifest_file: Path,
    *,
    schema_locations: Sequence[str] = KUBECONFORM_SCHEMA_LOCATIONS,
) -> list[str]:
    """Build the strict kubeconform command for a rendered manifest file."""
    return KubeconformScanner().build_command(
        manifest_file,
        strict=True,
        schema_locations=schema_locations,
    )


def load_kubeconform_skips(skip_file: Path = SKIP_FILE) -> dict[str, str]:
    """Load `<Kind>: <reason>` entries from `skip_file`, rejecting empty reasons."""
    if not skip_file.is_file():
        return {}
    raw = yaml.safe_load(skip_file.read_text(encoding="utf-8"))
    if raw is None:
        return {}
    assert isinstance(raw, dict), f"{skip_file} must map custom resource kind names to reasons."
    skips: dict[str, str] = {}
    for kind, reason in raw.items():
        assert isinstance(kind, str), f"{skip_file} contains an invalid resource kind: {kind!r}"
        assert kind.strip(), f"{skip_file} contains an empty resource kind: {kind!r}"
        assert isinstance(reason, str), (
            f"{skip_file} entry for kind '{kind}' requires a non-empty reason."
        )
        assert reason.strip(), f"{skip_file} entry for kind '{kind}' requires a non-empty reason."
        skips[kind.strip()] = reason.strip()
    return skips


def kubeconform_problems(
    render_text: str,
    *,
    skip_file: Path = SKIP_FILE,
    schema_locations: Sequence[str] = KUBECONFORM_SCHEMA_LOCATIONS,
) -> list[str]:
    """Validate rendered Kubernetes manifests and return formatted failure lines."""
    skips = load_kubeconform_skips(skip_file)
    with tempfile.TemporaryDirectory(prefix="k8s-kubeconform-") as folder:
        rendered_manifest = Path(folder) / "rendered.yaml"
        rendered_manifest.write_text(render_text, encoding="utf-8")
        outcome = run_kubeconform_validation(
            rendered_manifest,
            strict=True,
            schema_locations=schema_locations,
        )

    if outcome.status != "ran":
        return [
            f"kubeconform is required to validate k8s manifests ({outcome.status}): "
            f"{outcome.reason}"
        ]

    problems: list[str] = []
    for finding in outcome.findings:
        desc = finding.description.strip()
        if desc.startswith(_MISSING_SCHEMA_PREFIX):
            kind = desc.removeprefix(_MISSING_SCHEMA_PREFIX).strip()
            if kind in skips:
                print(f"Skipping kubeconform schema check for {kind}: {skips[kind]}")
                continue
        problems.append(f"{finding.location}: {finding.title} — {desc} ({finding.fix})")
    return problems


def check_product_manifests_match_kubeconform_schemas() -> None:
    """Every object rendered from `k8s/devops` validates strictly against Kubernetes and CRD schemas."""
    problems = kubeconform_problems(kustomize(DEVOPS_DIR).stdout)
    assert not problems, "\n".join(problems)
