"""The plan of a bootstrap applies the AppProjects of the environment tree before its root
Application, so Argo CD admits the Application whose project the file declares (#8162)."""

from __future__ import annotations

from pathlib import Path

from devops_cli.argo.argo_plans import plan_argocd_bootstrap_gitops


def _bootstrap_folder(tmp_path: Path, *, projects: bool) -> Path:
    """A folder of a bootstrap, with the root Application and, on request, the AppProjects
    beside it."""
    folder = tmp_path / "argocd" / "bootstrap"
    folder.mkdir(parents=True)
    (folder / "bootstrap.yaml").write_text("kind: Application\n", encoding="utf-8")
    if projects:
        (folder / "appprojects.yaml").write_text("kind: AppProject\n", encoding="utf-8")
    return folder


def test_the_plan_applies_the_app_projects_before_the_root_application(tmp_path: Path) -> None:
    folder = _bootstrap_folder(tmp_path, projects=True)

    plan = plan_argocd_bootstrap_gitops(folder / "bootstrap.yaml")

    assert [(request.argv[:3], request.argv[-1]) for request in plan] == [
        (("kubectl", "apply", "-f"), str(folder / "appprojects.yaml")),
        (("kubectl", "apply", "-f"), str(folder / "bootstrap.yaml")),
    ]


def test_the_plan_of_a_folder_without_app_projects_applies_the_root_application_alone(
    tmp_path: Path,
) -> None:
    folder = _bootstrap_folder(tmp_path, projects=False)

    plan = plan_argocd_bootstrap_gitops(folder / "bootstrap.yaml")

    assert [request.argv[-1] for request in plan] == [str(folder / "bootstrap.yaml")]


def test_the_plan_names_the_context_in_each_apply(tmp_path: Path) -> None:
    folder = _bootstrap_folder(tmp_path, projects=True)

    plan = plan_argocd_bootstrap_gitops(folder / "bootstrap.yaml", context="minikube")

    assert [request.argv[:4] for request in plan] == [
        ("kubectl", "--context", "minikube", "apply"),
        ("kubectl", "--context", "minikube", "apply"),
    ]
