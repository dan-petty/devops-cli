"""The environment tree of a cluster: the Kubernetes folder of an infra repo (#5131).

The environment tree holds what one cluster runs: its Argo CD Applications, the values of its
charts, its overlays and dashboards. devops-cli ships no environment tree, and a command that needs
a path the tree does not hold fails (`EnvironmentTree.require`, #7290). A command that reads one
takes its root from the option `--k8s-dir`, else from the project profile fact `kubernetes.dir`
(`.devops/project.toml`, or detection) of the repository of the current folder, else from the one
entry of `infra.repos` whose profile gives `kubernetes.dir`. A path in the tree is relative to its
root, and a source path of an Application is relative to the repository that holds the tree.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Final

from devops_cli.config.constants import CONST_GIT_CLI
from devops_cli.core.process import run_subprocess
from devops_cli.exceptions import ConfigurationError
from devops_cli.lang import ERRORS
from devops_cli.output.console import print_warning
from devops_cli.project.profile import PROJECT_FILE, resolve_profile

if TYPE_CHECKING:
    from devops_cli.config.settings import Settings
    from devops_cli.k8s.app_sources import SourceTrees

_GIT: Final[str] = ".git"
_APPLICATION_DIRS: Final[tuple[Path, ...]] = (Path("argocd/apps"), Path("argocd/bootstrap"))
_ROOT_APPLICATION: Final[Path] = Path("argocd/bootstrap/bootstrap.yaml")
_DASHBOARDS: Final[Path] = Path("monitoring/dashboards")
_GATEWAY_CONFIG: Final[Path] = Path("llm/gateway/config.yaml")
_OLLAMA_PROFILES: Final[Path] = Path("llm/profiles/ollama-profiles.yaml")
_GPU_THRESHOLDS: Final[Path] = Path("llm/profiles/gpu-thresholds.yaml")
_TIER_TEMPLATES: Final[Path] = Path("llm/profiles/tier-templates")
_LLM_SERVICES: Final[Path] = Path("llm/profiles/services.yaml")
_PRODUCT_BASE: Final[Path] = Path("k8s/devops")
_CLUSTER_SECRETS: Final[Path] = Path("cluster-secrets.toml")
_ROOT_KUSTOMIZATION: Final[Path] = Path("kustomization.yaml")
OPTION: Final[str] = "--k8s-dir"
PRODUCT_OPTION: Final[str] = "--product-dir"


@dataclass(frozen=True)
class EnvironmentTree:
    """An environment tree: its root folder, and the repository that holds it.

    `repo` is the folder that the source paths of the Applications are relative to: the nearest
    folder at or above `root` with a `.git`, else the parent of `root`, so a copy of the tree
    outside a repository reads as it reads in the repository.
    """

    root: Path
    repo: Path
    checkout: Path | None = None
    branch: str | None = None

    def path(self, relative: str | Path) -> Path:
        """`relative`, a path in the tree, under the root."""
        return self.root / relative

    @property
    def application_dirs(self) -> tuple[Path, ...]:
        """The folders of the Argo CD Applications: the leaf Applications, then the root ones."""
        return tuple(self.root / folder for folder in _APPLICATION_DIRS)

    @property
    def root_kustomization(self) -> Path:
        """The file of the root kustomization, which holds the namespaces that the stacks use."""
        return self.root / _ROOT_KUSTOMIZATION

    @property
    def root_application(self) -> Path:
        """The file of the root Application, which `devops argo cd applications bootstrap-gitops` applies."""
        return self.root / _ROOT_APPLICATION

    @property
    def dashboards(self) -> Path:
        """The folder of the Grafana dashboard files."""
        return self.root / _DASHBOARDS

    @property
    def gateway_config(self) -> Path:
        """The LiteLLM config of the LLM gateway."""
        return self.root / _GATEWAY_CONFIG

    @property
    def ollama_profiles(self) -> Path:
        """The Ollama tier DaemonSets."""
        return self.root / _OLLAMA_PROFILES

    @property
    def gpu_thresholds(self) -> Path:
        """The GPU architecture thresholds of the Ollama tiers."""
        return self.root / _GPU_THRESHOLDS

    @property
    def tier_templates(self) -> Path:
        """The folder of the Ollama tier templates."""
        return self.root / _TIER_TEMPLATES

    @property
    def llm_services(self) -> Path:
        """The Services of the Ollama tiers."""
        return self.root / _LLM_SERVICES

    @property
    def cluster_secrets(self) -> Path:
        """The cluster secrets file holding environment Secret rows."""
        return self.root / _CLUSTER_SECRETS

    def require(self, path: Path) -> Path:
        """`path`, a file or folder of the tree that a command reads.

        Raises:
            ConfigurationError: the tree has no such path.
        """
        if not path.exists():
            relative = path.relative_to(self.root).as_posix()
            raise ConfigurationError(
                ERRORS.k8s.environment_path_missing.format(
                    root=self.root, path=relative, option=OPTION
                ),
                key="kubernetes.dir",
            )
        return path

    def require_applications(self) -> None:
        """Refuse a tree with no Argo CD Application: a command over it reads nothing, so it must
        not report success.

        Raises:
            ConfigurationError: the folders of the Applications hold none.
        """
        # `argocd_gate` imports this module.
        from devops_cli.k8s.argocd_gate import discover_argocd_applications

        if not discover_argocd_applications(self.application_dirs):
            folders = ", ".join(folder.as_posix() for folder in _APPLICATION_DIRS)
            raise ConfigurationError(
                ERRORS.k8s.environment_applications_missing.format(
                    root=self.root, folders=folders, option=OPTION
                ),
                key="kubernetes.dir",
            )

    def require_value_files(self, trees: SourceTrees) -> None:
        """Refuse an environment tree whose Application chart sources name an absent Helm values
        file inside the tree root (#7316).

        Values files outside `self.root` or on non-origin `$ref` sources are skipped offline.

        Raises:
            ConfigurationError: one or more in-tree Helm values files do not exist.
        """
        from devops_cli.k8s.app_sources import chart_sources

        tree_root = self.root.resolve()
        missing: list[str] = []
        for chart in chart_sources(self.application_dirs).values():
            for value_file in chart.value_files:
                candidate = trees.origin_value_file(value_file, chart.refs)
                if candidate is None:
                    continue
                resolved = candidate.resolve()
                if not resolved.is_relative_to(tree_root) or resolved.exists():
                    continue
                display = str(self.root / resolved.relative_to(tree_root))
                if display not in missing:
                    missing.append(display)
        if missing:
            raise ConfigurationError(
                ERRORS.k8s.environment_value_files_missing.format(
                    root=self.root, paths=", ".join(missing), option=OPTION
                ),
                key="kubernetes.dir",
            )


def tree_at(root: Path) -> EnvironmentTree:
    """The environment tree whose root is `root`, kept as given, so a relative root gives relative
    paths in the output of a command."""
    given = root.expanduser()
    resolved = given.resolve()
    return EnvironmentTree(given, _repository(resolved) or resolved.parent)


def resolve_environment(
    k8s_dir: Path | None = None,
    *,
    settings: Settings | None = None,
    start: Path | None = None,
    write: bool = False,
) -> EnvironmentTree:
    """The environment tree that a command reads.

    `k8s_dir` (the option `--k8s-dir`) wins. Else the profile of the repository that holds `start`
    (the current folder), else the one infra repo of `settings.infra.repos` whose checkout has a
    profile with `kubernetes.dir`. The reads are local files and local git metadata only.

    Raises:
        ConfigurationError: no source gives a tree, two infra repos give one, a project file
            does not fit the profile, or `write=True` hits a stale, dirty, or bare checkout.
    """
    if k8s_dir is not None:
        return tree_at(k8s_dir)
    current = _repository((start or Path.cwd()).resolve())
    found = _profile_tree(current) if current is not None else None
    if found is not None:
        return found
    if settings is None:
        from devops_cli.config.settings import load_settings

        settings = load_settings()
    trees = [
        tree
        for checkout in _infra_checkouts(settings)
        if (tree := _profile_tree(checkout)) is not None
    ]
    if len(trees) > 1:
        raise ConfigurationError(
            ERRORS.k8s.environment_root_ambiguous.format(
                option=OPTION, roots=", ".join(str(tree.root) for tree in trees)
            ),
            key="infra.repos",
        )
    if not trees:
        raise ConfigurationError(
            ERRORS.k8s.environment_root_not_found.format(option=OPTION, file=PROJECT_FILE),
            key="kubernetes.dir",
        )
    return _finalize_infra_tree(trees[0], write=write)


def _git_read(checkout: Path, *args: str) -> subprocess.CompletedProcess[str] | None:
    """Run one local read-only git command against `checkout`, returning None on OS failure."""
    try:
        return run_subprocess(
            [CONST_GIT_CLI, "-C", str(checkout), *args],
            cwd=checkout,
            quiet=True,
            local_read=True,
            check=False,
        )
    except OSError:
        return None


def _behind_count(checkout: Path) -> int:
    """Number of commits HEAD is behind its local upstream tracking branch."""
    upstream = _git_read(
        checkout, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}"
    )
    if upstream is None or upstream.returncode != 0:
        return 0
    counts = _git_read(checkout, "rev-list", "--left-right", "--count", "HEAD...@{upstream}")
    if counts is None or counts.returncode != 0:
        return 0
    parts = counts.stdout.split()
    return int(parts[1]) if len(parts) == 2 and parts[1].isdigit() else 0


def _dirty_count(checkout: Path) -> int:
    """Number of changed or untracked entries reported by `git status --porcelain`."""
    status = _git_read(checkout, "status", "--porcelain")
    if status is None or status.returncode != 0:
        return 0
    return len([line for line in status.stdout.splitlines() if line])


def _inspect_infra_checkout(checkout: Path) -> tuple[str | None, list[str]]:
    """Inspect local git state of `checkout` without network calls."""
    bare = _git_read(checkout, "config", "--get", "core.bare")
    if bare is None or bare.returncode not in (0, 1):
        return None, []
    has_worktree = any(entry.name != _GIT for entry in checkout.iterdir())
    if bare.returncode == 0 and bare.stdout.strip().lower() == "true" and has_worktree:
        return None, [ERRORS.k8s.environment_checkout_bare.format(checkout=checkout)]

    branch_proc = _git_read(checkout, "branch", "--show-current")
    if branch_proc is None or branch_proc.returncode != 0:
        return None, []
    branch = branch_proc.stdout.strip() or None
    branch_label = branch or "HEAD"
    issues: list[str] = []
    if (behind := _behind_count(checkout)) > 0:
        issues.append(
            ERRORS.k8s.environment_checkout_behind.format(
                checkout=checkout, branch=branch_label, count=behind
            )
        )
    if (dirty := _dirty_count(checkout)) > 0:
        issues.append(
            ERRORS.k8s.environment_checkout_dirty.format(
                checkout=checkout, branch=branch_label, count=dirty
            )
        )
    return branch, issues


def _finalize_infra_tree(tree: EnvironmentTree, *, write: bool) -> EnvironmentTree:
    """Attach checkout/branch provenance and warn or refuse when `tree.repo` is stale/dirty."""
    checkout = tree.repo
    branch, issues = _inspect_infra_checkout(checkout)
    if issues:
        message = " ".join(issues)
        if write:
            raise ConfigurationError(message, key="infra.repos")
        print_warning(message, prefix=False, to_stderr=True)
    return EnvironmentTree(tree.root, tree.repo, checkout=checkout, branch=branch)


def resolve_product_root(product_dir: Path | None = None, *, start: Path | None = None) -> Path:
    """The product base `k8s/devops` that devops-cli ships, apart from the environment tree.

    `product_dir` (the option `--product-dir`) wins, else `k8s/devops` of the repository that holds
    `start` (the current folder), else of the current folder.
    """
    if product_dir is not None:
        return product_dir.expanduser().resolve()
    folder = (start or Path.cwd()).resolve()
    return (_repository(folder) or folder) / _PRODUCT_BASE


def find_repository(folder: Path) -> Path | None:
    """The nearest folder at or above `folder` that holds `.git`."""
    return next((path for path in (folder, *folder.parents) if (path / _GIT).exists()), None)


_repository = find_repository


def _profile_tree(checkout: Path) -> EnvironmentTree | None:
    """The tree that the profile of the repository at `checkout` names, or None."""
    if not checkout.is_dir():
        return None
    folder = resolve_profile(checkout).profile.kubernetes.dir
    if folder is None:
        return None
    return EnvironmentTree((checkout / folder).resolve(), checkout.resolve())


def _infra_checkouts(settings: Settings) -> list[Path]:
    """The checkout of each infra repo: its `path`, else `<repos.base_dir>/<owner>/<name>`."""
    from devops_cli.github.repo_ref import RepoRef
    from devops_cli.infra.onboard import default_checkout

    return [
        (entry.path or default_checkout(RepoRef(entry.repo), settings)).expanduser().resolve()
        for entry in settings.infra.repos
    ]


__all__ = [
    "OPTION",
    "PRODUCT_OPTION",
    "EnvironmentTree",
    "resolve_environment",
    "resolve_product_root",
    "tree_at",
]
