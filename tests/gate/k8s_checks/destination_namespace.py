"""The namespace that `devops k8s lint` gives the objects of a Kustomize path source, with the real
`kubectl kustomize` (#7904).

A test of `src/` starts no program (docs/TESTING.md), and a fake of `kubectl` cannot show what the
build does with the namespace of a destination. Each case writes a small environment tree, and
reads the objects that kube-linter reads. A chart render passes through the same build.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

import pytest
import yaml

from devops_cli.k8s.environment import tree_at
from devops_cli.k8s.image_pins import write_application_renders

_ORIGIN: Final[str] = "https://github.com/example/repo"
_OBJECTS: Final[str] = """apiVersion: v1
kind: ServiceAccount
metadata: {name: unnamed}
---
apiVersion: v1
kind: ServiceAccount
metadata: {name: named, namespace: kube-system}
---
apiVersion: rbac.authorization.k8s.io/v1
kind: ClusterRole
metadata: {name: cluster-scoped}
"""


@pytest.mark.parametrize(
    ("destination", "namespace"),
    [
        pytest.param({"namespace": "web"}, "web", id="a destination with a namespace"),
        pytest.param({}, None, id="a destination with no namespace"),
    ],
)
def check_a_kustomize_path_build_takes_the_namespace_that_its_destination_names(
    tmp_path: Path, destination: dict[str, str], namespace: str | None
) -> None:
    """A namespaced object that names no namespace takes the one of the destination, an object keeps
    the namespace that it names, and a cluster-scoped object that Kustomize knows gets none."""
    (tmp_path / ".git").mkdir()
    tree = tmp_path / "k8s"
    (tree / "argocd" / "apps").mkdir(parents=True)
    (tree / "web").mkdir()
    (tree / "web" / "objects.yaml").write_text(_OBJECTS, encoding="utf-8")
    (tree / "web" / "kustomization.yaml").write_text("resources: [objects.yaml]\n", "utf-8")
    application = {
        "apiVersion": "argoproj.io/v1alpha1",
        "kind": "Application",
        "metadata": {"name": "web"},
        "spec": {"source": {"repoURL": _ORIGIN, "path": "k8s/web"}, "destination": destination},
    }
    (tree / "argocd" / "apps" / "web.yaml").write_text(yaml.safe_dump(application), "utf-8")

    renders = write_application_renders(tree_at(tree), tmp_path / "work", origin_url=_ORIGIN)

    built = yaml.safe_load_all((renders / "web-0.yaml").read_text(encoding="utf-8"))
    assert {obj["metadata"]["name"]: obj["metadata"].get("namespace") for obj in built} == {
        "unnamed": namespace,
        "named": "kube-system",
        "cluster-scoped": None,
    }
