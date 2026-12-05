"""Path source resolution and rendering for Argo CD Applications (#6068, #7907).

Argo CD builds a path source with Kustomize. `render_path_source` builds one as
`devops k8s image-pins` builds it: a source of the repository that holds the tree reads the
checkout, and a source of another public repository is fetched at its revision
(`devops_cli.k8s.app_sources`). A dry run fetches nothing, so it builds no source of another
repository. `path_source_folder` gives the local path of a source, which `devops k8s deploy-stack`
and `devops k8s lint` build themselves, and refuses a path out of the folder of its repository, as
Argo CD does (#6681). `devops_cli.k8s.image_pins.write_application_renders` writes the build that
`devops k8s lint` reads.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from devops_cli.exceptions.k8s import ApplicationSourceError
from devops_cli.k8s.app_sources import SourceTrees, source_revision
from devops_cli.k8s.template import build_manifest_path
from devops_cli.lang import ERRORS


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


__all__ = ["path_source_folder", "render_path_source"]
