"""Tests for Argo CD Application path source rendering helpers (#6068, #7907)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest

from devops_cli.exceptions.k8s import ApplicationSourceError
from devops_cli.k8s import app_render
from devops_cli.k8s.app_render import path_source_folder, render_path_source
from devops_cli.k8s.app_sources import SourceTrees
from tests.support.fakes.process import ProcessAnswer, ProcessCall, ProcessFake

_ORIGIN = "https://github.com/example/repo"
_OTHER = "https://github.com/example/other"


def _kustomize(call: ProcessCall) -> ProcessAnswer:
    """`kubectl kustomize <directory>` prints the name of the directory that it builds."""
    return ProcessAnswer(stdout=f"built: {Path(call.argv[2]).name}\n")


def _checkout(call: ProcessCall) -> ProcessAnswer:
    """`git -C <checkout> checkout` of the other repository writes its kustomization `k8s/other`."""
    folder = Path(call.argv[2]) / "k8s" / "other"
    folder.mkdir(parents=True)
    (folder / "kustomization.yaml").write_text("resources: []\n", encoding="utf-8")
    return ProcessAnswer()


@pytest.fixture(autouse=True)
def _answers(process_fake: ProcessFake) -> Iterator[None]:
    """kubectl builds a folder and git checks out another repository."""
    process_fake.answer(("kubectl", "kustomize"), _kustomize)
    process_fake.answer(lambda call: call.argv[3:4] == ("checkout",), _checkout)
    yield


def _local_repo(root: Path) -> Path:
    repo = root / "repo"
    (repo / "k8s" / "web").mkdir(parents=True)
    (repo / "k8s" / "web" / "kustomization.yaml").write_text("resources: []\n", encoding="utf-8")
    return repo


def test_app_render_exports_only_path_source_helpers() -> None:
    """`app_render` exports only the path source helpers and drops dead writers."""
    doc = app_render.__doc__ or ""

    assert app_render.__all__ == ["build_path_source", "path_source_folder", "render_path_source"]
    for removed in ("write_path_renders", "_RENDERS_DIR", "_SOURCES_DIR", "_WORKERS"):
        assert not hasattr(app_render, removed)
    assert "path_source_folder" in doc
    assert "render_path_source" in doc
    assert "write_application_renders" in doc
    assert "write_path_renders" not in doc
    assert "kube-linter" not in doc


def test_render_path_source_builds_local_and_fetched_kustomizations(tmp_path: Path) -> None:
    """`render_path_source` resolves local and fetched kustomize paths through `SourceTrees`."""
    trees = SourceTrees(_local_repo(tmp_path), _ORIGIN, tmp_path / "work")

    local_build = render_path_source(trees, {"repoURL": _ORIGIN, "path": "k8s/web"})
    other_build = render_path_source(
        trees, {"repoURL": _OTHER, "targetRevision": "main", "path": "k8s/other"}
    )

    assert (local_build, other_build) == ("built: web\n", "built: other\n")


def test_a_path_out_of_the_folder_of_its_repository_is_not_built(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Argo CD builds no path that goes out of the folder of its repository, so no build reads a
    folder outside the checkout (#6681)."""
    repo = _local_repo(tmp_path)
    (tmp_path / "outside").mkdir()
    (tmp_path / "outside" / "kustomization.yaml").write_text("resources: []\n", encoding="utf-8")
    trees = SourceTrees(repo, _ORIGIN, tmp_path / "work")

    with pytest.raises(ApplicationSourceError) as caught:
        path_source_folder(trees, {"repoURL": _ORIGIN, "path": "../outside"})

    assert (
        "../outside" in caught.value.message,
        [call.argv for call in process_fake.calls if call.argv[-1].endswith("outside")],
    ) == (True, [])


def test_render_path_source_applies_kustomize_images(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """`render_path_source` passes a temporary overlay with `images` to `kubectl kustomize` (#8543)."""
    from typing import Any

    import yaml

    recorded_argv: list[tuple[str, ...]] = []
    recorded_kustomization: list[dict[str, Any]] = []

    def _capture_kustomize(call: ProcessCall) -> ProcessAnswer:
        kustomization = yaml.safe_load(
            (Path(call.argv[2]) / "kustomization.yaml").read_text(encoding="utf-8")
        )
        recorded_argv.append(call.argv)
        recorded_kustomization.append(kustomization)
        return ProcessAnswer(stdout="built: overlay\n")

    process_fake.answer(("kubectl", "kustomize"), _capture_kustomize)
    repo = _local_repo(tmp_path)
    trees = SourceTrees(repo, _ORIGIN, tmp_path / "work")
    digest = "sha256:" + "a" * 64

    result = render_path_source(
        trees,
        {
            "repoURL": _ORIGIN,
            "path": "k8s/web",
            "kustomize": {"images": [f"example.com/app=example.com/app:v1@{digest}"]},
        },
    )

    assert (
        result,
        recorded_argv[0][0:2],
        len(recorded_argv[0]),
        recorded_kustomization[0]["resources"][0].endswith("k8s/web"),
        recorded_kustomization[0]["images"],
    ) == (
        "built: overlay\n",
        ("kubectl", "kustomize"),
        3,
        True,
        [{"name": "example.com/app", "newTag": "v1", "digest": digest}],
    )


def test_a_folder_with_no_kustomization_builds_as_it_is_with_kustomize_images(
    tmp_path: Path, process_fake: ProcessFake
) -> None:
    """Argo CD applies `kustomize.images` only to a kustomization, so a plain folder builds with no
    overlay (#8543)."""
    repo = tmp_path / "repo"
    (repo / "k8s" / "plain").mkdir(parents=True)
    (repo / "k8s" / "plain" / "web.yaml").write_text("kind: Pod\n", encoding="utf-8")
    trees = SourceTrees(repo, _ORIGIN, tmp_path / "work")

    render_path_source(
        trees,
        {
            "repoURL": _ORIGIN,
            "path": "k8s/plain",
            "kustomize": {"images": ["example.com/app=example.com/app:v1"]},
        },
    )

    assert [
        call.argv for call in process_fake.calls if call.argv[:2] == ("kubectl", "kustomize")
    ] == []
