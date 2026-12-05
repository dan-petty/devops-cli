"""The builds of the path sources of the Argo CD Applications of an environment tree (#6068).

Argo CD builds a path source with Kustomize. `render_path_source` builds one as `devops k8s
image-pins` builds it: a source of the repository that holds the tree reads the checkout, and a
source of another public repository is fetched at its revision (`devops_cli.k8s.app_sources`). A
dry run fetches nothing, so it builds no source of another repository. `path_source_folder` gives
the local path of a source, which `devops k8s deploy-stack` and `devops k8s lint` build
themselves, and refuses a path out of the folder of its repository, as Argo CD does (#6681).

`write_path_renders` writes the build of each path source to a file of its own in one folder,
`<application>-<index>.yaml`, where the index is the place of the source in the Application. The
folder then holds what Argo CD applies from the path sources, and one kube-linter run reads every
object of it. So a check that reads two objects, such as `non-isolated-pod`, finds the
NetworkPolicy of another Application. A chart source is not built here: kube-linter takes an
exception only from an annotation of the object, and the values of some charts cannot annotate
their objects.
"""

from __future__ import annotations

from collections.abc import Mapping

# #7907 deletes write_path_renders, the only user of this pool.
from concurrent.futures import ThreadPoolExecutor  # noqa: TID251
from pathlib import Path
from typing import Any, Final

from devops_cli.exceptions.k8s import ApplicationSourceError
from devops_cli.k8s.app_sources import (
    SourceTrees,
    application_sources,
    normalize_git_url,
    repository_origin,
    source_revision,
)
from devops_cli.k8s.argocd_gate import discover_argocd_applications
from devops_cli.k8s.environment import EnvironmentTree
from devops_cli.k8s.template import build_manifest_path
from devops_cli.k8s.workers import render_worker_count
from devops_cli.lang import ERRORS

# The folders under the work folder of `write_path_renders`: the builds, and the fetched sources.
_RENDERS_DIR: Final[str] = "renders"
_SOURCES_DIR: Final[str] = "sources"


def path_source_folder(trees: SourceTrees, source: Mapping[str, Any]) -> Path | None:
    """The local path of the path source `source` of an Application, or None in a dry run that
    would fetch its repository.

    Raises:
        ApplicationSourceError: the path goes out of the folder of its repository, which Argo CD
            does not build (#6681).
    """
    repo = str(source.get("repoURL") or trees.origin)
    tree = trees.tree(repo, source_revision(source))
    if tree.planned:
        return None
    folder = (tree.root / str(source["path"])).resolve()
    if not folder.is_relative_to(tree.root.resolve()):
        raise ApplicationSourceError(
            ERRORS.k8s.path_source_leaves_repository.format(path=source["path"], repo=repo)
        )
    return folder


def render_path_source(trees: SourceTrees, source: Mapping[str, Any]) -> str | None:
    """The build of the path source `source` of an Application, or None in a dry run that would
    fetch its repository."""
    folder = path_source_folder(trees, source)
    return None if folder is None else build_manifest_path(folder)


def write_path_renders(
    env: EnvironmentTree, workdir: Path, *, origin_url: str | None = None
) -> Path:
    """Build each path source of each Application of `env` into a file of the folder
    `workdir/renders`, and return that folder.

    A git source of the origin of `env.repo` (or `origin_url`) reads the checkout. A fetched
    repository goes under `workdir/sources`, so the folder of the builds holds only the builds.
    """
    origin = normalize_git_url(origin_url or repository_origin(env.repo))
    trees = SourceTrees(env.repo, origin, workdir / _SOURCES_DIR)
    renders = workdir / _RENDERS_DIR
    renders.mkdir(parents=True)
    sources = [
        (renders / f"{name}-{index}.yaml", source)
        for name, doc in sorted(discover_argocd_applications(env.application_dirs).items())
        for index, source in enumerate(application_sources(doc))
        if "path" in source
    ]

    def write(item: tuple[Path, Mapping[str, Any]]) -> None:
        rendered = render_path_source(trees, item[1])
        if rendered is not None:
            item[0].write_text(rendered, encoding="utf-8")

    with ThreadPoolExecutor(max_workers=render_worker_count()) as pool:
        list(pool.map(write, sources))
    return renders


__all__ = ["path_source_folder", "render_path_source", "write_path_renders"]
