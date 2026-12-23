"""Invariant: `review-data` reads sweep clones at the path `roadmap-sweep` writes (#11119)."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Any

import yaml

from tests.support.paths import REPO_ROOT

DEVOPS_K8S = REPO_ROOT / "k8s" / "devops"


def _mount_path(template_name: str, volume_name: str) -> PurePosixPath:
    doc: dict[str, Any] = yaml.safe_load((DEVOPS_K8S / template_name).read_text(encoding="utf-8"))
    for template in doc["spec"]["templates"]:
        container = template.get("container")
        if not container:
            continue
        for mount in container.get("volumeMounts", []):
            if mount.get("name") == volume_name:
                return PurePosixPath(mount["mountPath"])
    raise AssertionError(f"{template_name} has no mount for volume {volume_name!r}")


def _review_data_args() -> str:
    doc: dict[str, Any] = yaml.safe_load(
        (DEVOPS_K8S / "workflowtemplate-review-data.yaml").read_text(encoding="utf-8")
    )
    container = doc["spec"]["templates"][0]["container"]
    return " ".join(container["args"])


def test_review_data_reads_sweep_clones_from_matching_pvc_path() -> None:
    """`roadmap-sweep` mounts `roadmap-service-home` at `/home/devops/.data` and writes clones to
    `<mount>/roadmap/<owner>/<name>/clone`. `review-data` mounts the same claim at `/home/devops`,
    so its loop must scan `/home/devops/roadmap/*/*/clone`."""
    sweep_mount = _mount_path("workflowtemplate-roadmap-sweep.yaml", "home")
    review_mount = _mount_path("workflowtemplate-review-data.yaml", "home")
    # Relative clone path inside the PVC matches what `ensure_checkout` writes under `data_dir`.
    assert sweep_mount == PurePosixPath("/home/devops/.data")
    expected_glob = str(review_mount / "roadmap" / "*" / "*" / "clone")
    args = _review_data_args()

    assert expected_glob in args
    assert "/home/devops/.data/roadmap/*/*/clone" not in args
