"""A command that works on a checkout uses the one that it runs in. A clone under the `repos/`
folder of a workspace is a checkout of its own, and so is a linked worktree of the clone."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from devops_cli.security.base import BaseSecurityScanner
from devops_cli.security.kubeconform import KubeconformScanner
from devops_cli.security.kubelinter import KubelinterScanner, parse_kubelinter_json
from devops_cli.security.pluto import PlutoScanner
from tests.support.fakes.process import ProcessFake

PLACES = ("workspace", "clone", "worktree")
_CATALOG = "class Sample:\n    app: str = 'x'\n\n\nclass {name}:\n    sample: Sample = Sample()\n"
_SOURCES = {
    "pyproject.toml": '[project]\nname = "demo"\n',
    "src/devops_cli/core/thing.py": "def pick(a: int) -> int:\n    if a:\n        a = 1\n    return a\n",
    "src/devops_cli/commands/sample.py": "import typer\n\napp = typer.Typer()\n",
    "src/devops_cli/lang/en/help.py": _CATALOG.format(name="HelpCatalog"),
    "src/devops_cli/lang/en/messages.py": _CATALOG.format(name="LanguageCatalog"),
}


@pytest.fixture
def places(tmp_path: Path) -> dict[str, Path]:
    """A workspace folder with a `pyproject.toml` and no `.git`, a clone under its `repos/`, and a
    linked worktree of the clone. Each one holds the same sources and a Python version of its own."""
    workspace = tmp_path.resolve() / "workspace"
    clone = workspace / "repos" / "org" / "app"
    worktree = clone / ".data" / "worktrees" / "w-1"
    gitdir = clone / ".git" / "worktrees" / "w-1"
    for folder in (gitdir, worktree):
        folder.mkdir(parents=True)
    (gitdir / "commondir").write_text("../..\n", encoding="utf-8")
    (worktree / ".git").write_text(f"gitdir: {gitdir}\n", encoding="utf-8")
    trees = dict(zip(PLACES, (workspace, clone, worktree), strict=True))
    for minor, tree in enumerate(trees.values(), start=11):
        for name, text in (_SOURCES | {".python-version": f"3.{minor}\n"}).items():
            (tree / name).parent.mkdir(parents=True, exist_ok=True)
            (tree / name).write_text(text, encoding="utf-8")
    return trees


def _changed(root: Path, action: Callable[[], Any]) -> tuple[Any, list[Path]]:
    """The result of `action` and the files below `root` that it wrote."""

    def files() -> dict[Path, str]:
        return {path: path.read_text() for path in root.rglob("*") if path.is_file()}

    before = files()
    result = action()
    return result, sorted(path for path, text in files().items() if before.get(path) != text)


@pytest.mark.parametrize("place", PLACES)
def test_uv_starts_in_the_checkout_and_reads_its_python_version(
    place: str,
    places: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
    cli: Callable[..., Any],
    process_fake: ProcessFake,
) -> None:
    """Each `devops uv` command starts uv in the checkout, so the environment and the lock file of
    the workspace around it do not change."""
    monkeypatch.chdir(places[place] / "src")

    for argv in (["sync"], ["lock"], ["run", "--", "pytest"], ["python-install"]):
        cli(["uv", *argv])

    version = {"workspace": "3.11", "clone": "3.12", "worktree": "3.13"}[place]
    assert [(call.argv, call.cwd) for call in process_fake.calls] == [
        (("uv", "sync"), places[place]),
        (("uv", "lock"), places[place]),
        (("uv", "run", "pytest"), places[place]),
        (("uv", "python", "install", version), places[place]),
    ]


@pytest.mark.parametrize("place", PLACES)
def test_test_run_starts_pytest_in_the_checkout(
    place: str,
    places: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
    cli: Callable[..., Any],
    process_fake: ProcessFake,
) -> None:
    """`devops test run <file>` finds the test file of the checkout."""
    monkeypatch.chdir(places[place])

    cli("test", "run", "tests/test_a.py")

    assert [(call.argv, call.cwd) for call in process_fake.calls if not call.local_read] == [
        (("uv", "run", "pytest", "tests/test_a.py"), places[place])
    ]


@pytest.mark.parametrize(
    ("argv", "written"),
    [
        (("test", "src/devops_cli/core/thing.py"), ["tests/core/test_thing.py"]),
        (
            ("command", "sample", "hello"),
            [
                "src/devops_cli/commands/sample.py",
                "src/devops_cli/lang/en/help.py",
                "src/devops_cli/lang/en/messages.py",
                "tests/commands/test_sample_hello.py",
            ],
        ),
    ],
    ids=["test", "command"],
)
@pytest.mark.parametrize("place", PLACES)
def test_the_scaffold_writes_into_the_checkout_only(
    place: str,
    argv: tuple[str, ...],
    written: list[str],
    places: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
    cli: Callable[..., Any],
) -> None:
    """`devops new` writes the files of the checkout, and changes no file of the folders around it."""
    monkeypatch.chdir(places[place])

    result, changed = _changed(places["workspace"], lambda: cli("new", *argv))

    assert (result.exit_code, changed) == (0, [places[place] / name for name in written])


def test_the_scaffold_in_a_clone_without_the_group_leaves_the_workspace_as_it_was(
    places: dict[str, Path], monkeypatch: pytest.MonkeyPatch, cli: Callable[..., Any]
) -> None:
    """A clone of another project has no `sample` group, so the command stops. It does not write
    the command into the workspace, which has one."""
    (places["clone"] / "src/devops_cli/commands/sample.py").unlink()
    monkeypatch.chdir(places["clone"])

    result, changed = _changed(places["workspace"], lambda: cli("new", "command", "sample", "hi"))

    assert (result.exit_code, "src/devops_cli/commands/sample.py" in result.output, changed) == (
        1,
        True,
        [],
    )


def _kube_linter_report(manifests: list[str]) -> dict[str, Any]:
    objects = [{"Metadata": {"FilePath": manifest}} for manifest in manifests]
    return {
        "Reports": [{"Check": "c", "Diagnostic": {"Message": "m"}, "Object": o} for o in objects]
    }


@pytest.mark.parametrize("place", PLACES)
def test_a_scan_names_a_file_by_its_path_in_the_checkout(
    place: str,
    places: dict[str, Path],
    monkeypatch: pytest.MonkeyPatch,
    cli: Callable[..., Any],
) -> None:
    """The findings of `devops scan complexity` and of Kube-linter hold the path from the root of
    the checkout, and not from the workspace around it."""
    monkeypatch.chdir(places[place])
    module = "src/devops_cli/core/thing.py"
    report = _kube_linter_report([str(places[place] / "k8s" / "app.yaml")])

    complexity = json.loads(cli("scan", "complexity", module, "-c", "1", "--json").stdout)
    kube_linter = parse_kubelinter_json(report)

    assert [
        *(finding["location"] for finding in complexity),
        *(finding.location for finding in kube_linter),
    ] == [f"{module}:1-4", "k8s/app.yaml:Resource/unnamed"]


def _pluto_report(manifests: list[str]) -> dict[str, Any]:
    api = {"kind": "Ingress", "version": "extensions/v1beta1", "deprecated-in": "v1.14.0"}
    return {"items": [{"name": "web", "filePath": path, "api": api} for path in manifests]}


def _kubeconform_report(manifests: list[str]) -> dict[str, Any]:
    resource = {"kind": "", "name": "", "status": "statusError", "msg": "m"}
    return {"resources": [{"filename": path, **resource} for path in manifests]}


@pytest.mark.parametrize(
    ("scanner", "report"),
    [
        (KubelinterScanner, _kube_linter_report),
        (PlutoScanner, _pluto_report),
        (KubeconformScanner, _kubeconform_report),
    ],
)
def test_a_manifest_scan_of_the_workspace_keeps_its_checkouts_apart(
    scanner: type[BaseSecurityScanner],
    report: Callable[[list[str]], dict[str, Any]],
    places: dict[str, Path],
) -> None:
    """A scan of the workspace names `k8s/app.yaml` of the workspace, of the clone and of the
    worktree by three paths. With one path, `devops scan report` counts them as one finding."""
    manifests = [str(places[place] / "k8s" / "app.yaml") for place in PLACES]

    findings = scanner().parse_output(report(manifests), places["workspace"])

    assert [finding.location.partition(":")[0] for finding in findings] == [
        "k8s/app.yaml",
        "repos/org/app/k8s/app.yaml",
        "repos/org/app/.data/worktrees/w-1/k8s/app.yaml",
    ]
