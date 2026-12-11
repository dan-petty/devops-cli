"""Rows 7, 8 and 12 to 15: the Apps, the labels, the webhook, the Service, the cluster and the RAG
index. The labels, the webhook, `service.repos` and the RAG reads come from `devops roadmap
onboard` (#1359, #3771, #3772), which this command replaces.
"""

from __future__ import annotations

import os
import sys
import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import yaml
from pydantic import ValidationError

from devops_cli.ai.rag.indexer import rag_collection_names, resolve_qdrant_client
from devops_cli.ai.rag.ingest import visibility_from_payload
from devops_cli.config.constants import (
    CONST_CANONICAL_OCI_SOURCE,
    CONST_DEVOPS_CLI_ENTRY_MODULE,
    CONST_RENOVATE_GITHUB_APP_SLUG,
    CONST_ROADMAP_WEBHOOK_EVENTS,
)
from devops_cli.core.process import run_subprocess
from devops_cli.exceptions import ConfigurationError, DevOpsCLIError
from devops_cli.exceptions.k8s import ApplicationSourceError, KubernetesError
from devops_cli.github.labels import LabelSpec, diff_labels
from devops_cli.github.onboard.baseline import LABELS_FILE
from devops_cli.github.onboard.model import (
    DOC_DEPLOY,
    DOC_INSTALL_APP,
    DOC_SERVICES_ENTRY,
    DOC_WEBHOOKS,
    AgentStep,
    PersonStep,
    Row,
    RowContext,
    RowState,
)
from devops_cli.roadmap.title_labels import declared_label_specs
from devops_cli.roadmap.workflow_labels import WORKFLOW_LABELS

if TYPE_CHECKING:
    from devops_cli.ai.rag.qdrant import QdrantClient
    from devops_cli.config.settings import Settings
    from devops_cli.github.app_installation import GitHubApp
    from devops_cli.github.onboard.baseline import Baseline
    from devops_cli.github.onboard.routes import RouteWriter
    from devops_cli.github.session import GitHubSession
    from devops_cli.k8s.app_sources import SourceTrees
    from devops_cli.k8s.environment import EnvironmentTree

_WEBHOOK_SECRET: Final[str] = "service.github_app.webhook_secret"
_WEBHOOK_URL: Final[str] = "service.webhook_url"
_SERVICE_SECRET: Final[str] = "devops/devops-cli"
_SERVICE_STACK: Final[str] = "devops"
_DEPLOY_TIMEOUT_SECONDS: Final[float] = 1800.0
_GIT_TIMEOUT_SECONDS: Final[float] = 120.0


def _write_state(writer: RouteWriter) -> RowState:
    return RowState.APPLIED if writer.confirm else RowState.PENDING


def configured_service_app(settings: Settings, *, owner: str | None = None) -> GitHubApp | None:
    """The configured Service GitHub App, or None when ID, installation, slug, or key is unset."""
    from devops_cli.config.settings import get_service_github_app_private_key
    from devops_cli.github.app_installation import GitHubApp

    service = settings.service.github_app
    service_key = get_service_github_app_private_key(settings)
    installation_id = (
        service.installation_id_for(owner)
        if owner is not None
        else next(iter(service.installation_ids.values()), None)
    )
    if service.app_id and installation_id and service.slug and service_key:
        return GitHubApp(
            app_id=service.app_id,
            installation_id=installation_id,
            slug=service.slug,
            private_key=service_key,
        )
    return None


def configured_apps(settings: Settings, *, owner: str | None = None) -> list[GitHubApp]:
    """The Apps whose ID, installation and key the configuration holds: the Service App and the
    Renovate App."""
    from devops_cli.config.settings import get_renovate_github_app_private_key
    from devops_cli.github.app_installation import GitHubApp

    apps: list[GitHubApp] = []
    service_app = configured_service_app(settings, owner=owner)
    if service_app is not None:
        apps.append(service_app)
    renovate = settings.renovate
    renovate_key = get_renovate_github_app_private_key(settings)
    if renovate.github_app_id and renovate.github_app_installation_id and renovate_key:
        apps.append(
            GitHubApp(
                app_id=renovate.github_app_id,
                installation_id=renovate.github_app_installation_id,
                slug=CONST_RENOVATE_GITHUB_APP_SLUG,
                private_key=renovate_key,
            )
        )
    return apps


def app_row(ctx: RowContext, settings: Settings) -> Row:
    """Row 7: each configured App is installed on the repository. The row only reads: every App
    of the account is installed on all of its repositories, so no step installs one."""
    from devops_cli.github.app_installation import repository_installed

    apps = configured_apps(settings, owner=ctx.repo.partition("/")[0])
    if not apps:
        return Row(
            7,
            "App check",
            RowState.NOT_READABLE,
            reason="no App ID, installation and key is set (service.github_app, renovate)",
        )
    absent = [app.slug for app in apps if not repository_installed(app, ctx.repo)]
    if not absent:
        return Row(7, "App check", RowState.PRESENT, reason=", ".join(app.slug for app in apps))
    steps = tuple(
        PersonStep(
            f"Add {ctx.repo} to the installation of the App {slug} in Settings > Applications. "
            "The App should hold all repositories of the account.",
            DOC_INSTALL_APP,
        )
        for slug in absent
    )
    return Row(
        7, "App check", RowState.PERSON, reason=f"not installed: {', '.join(absent)}", steps=steps
    )


def _label_specs(
    session: GitHubSession, ctx: RowContext, baseline: Baseline | None
) -> list[LabelSpec]:
    """The labels that the repository holds: those of the package and of `.github/labels.yml`,
    the file of the default branch, else the rendered file."""
    text = session.client.get_file_at(ctx.repo, LABELS_FILE, ctx.default_branch)
    if text is None and baseline is not None:
        text = baseline.files.get(LABELS_FILE)
    declared: list[LabelSpec] = []
    if text is not None:
        try:
            raw = yaml.safe_load(text)
            declared = declared_label_specs(text) if isinstance(raw, (list, dict)) else []
        except yaml.YAMLError, ValidationError:
            declared = []
    names = {spec.name for spec in WORKFLOW_LABELS}
    return [*WORKFLOW_LABELS, *(spec for spec in declared if spec.name not in names)]


def labels_row(
    session: GitHubSession, writer: RouteWriter, ctx: RowContext, baseline: Baseline | None
) -> tuple[Row, tuple[str, ...]]:
    """Row 8: create each missing label; a label that differs stays. Gives the row and the names
    of the labels that differ."""
    desired = _label_specs(session, ctx, baseline)
    existing = list(session.paginate(f"/repos/{ctx.repo}/labels"))
    to_create, to_update, _ = diff_labels(desired, existing)
    differing = tuple(spec.name for spec in to_update)
    if not to_create:
        return Row(8, "Labels", RowState.PRESENT), differing
    for spec in to_create:
        writer.rest(
            "label",
            f"/repos/{ctx.repo}/labels",
            {"name": spec.name, "color": spec.color, "description": spec.description},
        )
    changes = tuple(f"create {spec.name}" for spec in to_create)
    return Row(8, "Labels", _write_state(writer), changes=changes), differing


def webhook_step(settings: Settings) -> PersonStep:
    """The step for a person that configures the GitHub App webhook by hand. It names no secret."""
    events = ", ".join(sorted(CONST_ROADMAP_WEBHOOK_EVENTS))
    return PersonStep(
        f"Configure the GitHub App webhook at {settings.service.webhook_url} with content type "
        f"application/json and at least the events {events}, activate it, and store its secret in "
        f"`devops config set {_WEBHOOK_SECRET}`.",
        DOC_WEBHOOKS,
    )


def webhook_url_step() -> PersonStep:
    """The step that gives `service.webhook_url` the URL that the cluster serves. A workstation
    that holds no cluster values has the default, so the row reads no hook (#7308). An agent does
    the step, and an agent never changes the config file, so the step gives the overrides of the
    Service and the variable of the setting (#7785)."""
    from devops_cli.config.env import setting_variables

    variable = setting_variables()[_WEBHOOK_URL]
    return PersonStep(
        f"Set `{_WEBHOOK_URL}` to the public URL of the Service webhook route, as the cluster "
        f"serves it, in the Service overrides of the environment repository, and give the same "
        f"URL to a run of a workstation as `{variable}=<url>`, then run "
        f"`devops repos onboard <repo> --confirm` again. The setting still holds the default "
        f"value of the field, so the App webhook was not checked.",
        DOC_WEBHOOKS,
    )


def _webhook_url_is_default(settings: Settings) -> bool:
    """Whether `service.webhook_url` still holds the default of its settings field, which is the
    value of a workstation that holds no cluster values (#7308)."""
    from devops_cli.config.settings import setting_default

    return settings.service.webhook_url == str(setting_default(_WEBHOOK_URL))


def webhook_events_step(missing: Sequence[str]) -> PersonStep:
    """The step for a person that adds missing events on the App settings page. It names no
    secret (#7274)."""
    events = ", ".join(sorted(missing))
    return PersonStep(
        f"Subscribe the GitHub App to the missing webhook events ({events}) on the "
        f"Permissions & events page of the App settings.",
        DOC_WEBHOOKS,
    )


def webhook_row(ctx: RowContext, settings: Settings) -> Row:
    """Row 12: checks the GitHub App webhook config via `GET /app/hook/config` (#4417) and its
    subscribed events via `GET /app` (#7274)."""
    from devops_cli.github.app_installation import app_webhook_config, app_webhook_events

    name = "Webhook"
    if _webhook_url_is_default(settings):
        return Row(
            12,
            name,
            RowState.PERSON,
            reason=f"{_WEBHOOK_URL} holds its default",
            steps=(webhook_url_step(),),
        )
    app = configured_service_app(settings)
    if app is None:
        return Row(
            12,
            name,
            RowState.NOT_READABLE,
            reason="no Service App ID, installation and key is set",
            steps=(webhook_step(settings),),
        )
    try:
        config = app_webhook_config(app)
    except DevOpsCLIError as exc:
        return Row(
            12, name, RowState.NOT_READABLE, reason=exc.message, steps=(webhook_step(settings),)
        )
    url = settings.service.webhook_url
    if not (
        config.get("url") == url
        and config.get("content_type") == "json"
        and ("secret" not in config or bool(config["secret"]))
    ):
        return Row(
            12,
            name,
            RowState.PERSON,
            reason=f"App webhook does not match {url}",
            steps=(webhook_step(settings),),
        )
    try:
        events = app_webhook_events(app)
    except DevOpsCLIError as exc:
        return Row(
            12, name, RowState.NOT_READABLE, reason=exc.message, steps=(webhook_step(settings),)
        )
    missing = sorted(CONST_ROADMAP_WEBHOOK_EVENTS - events)
    if missing:
        return Row(
            12,
            name,
            RowState.PERSON,
            reason=f"App webhook lacks events: {', '.join(missing)}",
            steps=(webhook_events_step(missing),),
        )
    return Row(12, name, RowState.PRESENT)


def _git(workdir: Path, *args: str) -> str | None:
    """The output of a git command in `workdir`, or None when it fails."""
    result = run_subprocess(["git", *args], cwd=workdir, timeout=_GIT_TIMEOUT_SECONDS, quiet=True)
    return result.stdout.strip() if result.returncode == 0 else None


def _stale_reason(checkout: Path) -> str | None:
    """Why `checkout` is not clean at `origin/main`, or None when it is. The fetch reads
    `origin/main` as it stands now."""
    if _git(checkout, "fetch", "--quiet", "origin", "main") is None:
        return "git fetch origin main failed"
    head, main = _git(checkout, "rev-parse", "HEAD"), _git(checkout, "rev-parse", "origin/main")
    if head is None or head != main:
        return "HEAD is not origin/main"
    status = _git(checkout, "status", "--porcelain")
    if status is None:
        return "git status failed"
    if status:
        return f"the checkout has {len(status.splitlines())} changed files"
    return None


def clean_main_reason(workdir: Path) -> str | None:
    """Why `workdir` is no clean checkout of `origin/main` of devops-cli, or None when it is one
    (D4)."""
    from urllib.parse import urlsplit

    from devops_cli.core.repo import find_repo_root, get_repo_origin_name
    from devops_cli.github.repo_ref import RepoRef

    expected = RepoRef(urlsplit(CONST_CANONICAL_OCI_SOURCE).path.strip("/"))
    origin = get_repo_origin_name(find_repo_root(workdir))
    if origin is None or RepoRef(origin) != expected:
        return f"the working directory is no checkout of {expected.display}"
    return _stale_reason(workdir)


def _deploy_tree(settings: Settings, ctx: RowContext) -> tuple[EnvironmentTree | None, str | None]:
    """The environment tree that the deploy from `ctx.options.workdir` reads, or why the deploy
    must not read it: no tree, a tree with no Application or Secret table, or one whose checkout is
    not clean at `origin/main`. The deploy writes the live cluster, so a stale tree must not reach
    it."""
    from devops_cli.k8s.environment import find_repository, resolve_environment

    try:
        env = resolve_environment(ctx.options.k8s_dir, settings=settings, start=ctx.options.workdir)
        env.require_applications()
        env.require(env.cluster_secrets)
    except ConfigurationError as exc:
        return None, exc.message
    checkout = find_repository(env.root.resolve())
    reason = "it is in no git checkout" if checkout is None else _stale_reason(checkout)
    if reason is not None:
        return None, f"environment tree {env.root}: {reason}"
    return env, None


_NOT_WANTED: Final[str] = "row 13 is not in --only"
_NO_DEPLOY: Final[str] = "--no-deploy is set"


@dataclass(frozen=True, slots=True)
class DeployPlan:
    """What the deploy of row 13 gives, and whether row 12 may write a hook secret: the refusal of
    the clean-checkout checks, the environment tree, whether the run deploys, and the text of why
    row 12 writes no secret."""

    reason: str | None = None
    tree: EnvironmentTree | None = None
    deploy: bool = False
    withheld: str = ""


def _read_deploy_plan(
    settings: Settings, ctx: RowContext, *, wanted: Callable[[int], bool]
) -> DeployPlan:
    """The plan of the deploy of row 13, as the two rows read it. A `--plan` run reads no checkout,
    and only a refusal of the checks makes row 13 refuse."""
    if not wanted(13):
        return DeployPlan(withheld=_NOT_WANTED)
    if not ctx.options.deploy:
        return DeployPlan(withheld=_NO_DEPLOY)
    if not ctx.options.confirm:
        return DeployPlan(deploy=True)
    reason = clean_main_reason(ctx.options.workdir)
    if reason is not None:
        return DeployPlan(reason=reason, withheld=reason)
    tree, tree_reason = _deploy_tree(settings, ctx)
    if tree_reason is not None:
        return DeployPlan(reason=tree_reason, withheld=tree_reason)
    return DeployPlan(tree=tree, deploy=True)


def deploy_plan(
    settings: Settings, ctx: RowContext, *, wanted: Callable[[int], bool]
) -> Callable[[], DeployPlan]:
    """The callable that gives the plan of the deploy of row 13, which rows 12 and 13 share. The
    checkout is read at the first call and at no later call, so a run that needs no deploy starts
    no git, and a run whose two rows need the plan reads the checkout once."""
    plan: DeployPlan | None = None

    def read() -> DeployPlan:
        nonlocal plan
        if plan is None:
            plan = _read_deploy_plan(settings, ctx, wanted=wanted)
        return plan

    return read


def _run_devops(workdir: Path, *args: str) -> None:
    """Run one devops command as a child of the person, or raise naming it."""
    argv = [sys.executable, "-P", "-m", CONST_DEVOPS_CLI_ENTRY_MODULE, *args]
    result = run_subprocess(
        argv, cwd=workdir, timeout=_DEPLOY_TIMEOUT_SECONDS, isolate_env=False, capture_output=False
    )
    if result.returncode != 0:
        raise DevOpsCLIError(f"devops {' '.join(args)} exited {result.returncode}.")


def _add_to_service_repos(settings: Settings, repo: str) -> None:
    """Add `repo` to `service.repos` in the config file."""
    from devops_cli.config.settings import save_settings

    settings.service.repos = [*settings.service.repos, repo]
    save_settings(settings, keys=("service.repos",))


_PUSH_ARGS: Final[tuple[str, ...]] = ("k8s", "push-secrets", "--only", _SERVICE_SECRET, "--rotate")
_DEPLOY_ARGS: Final[tuple[str, ...]] = ("k8s", "deploy-stack", "--stack", _SERVICE_STACK)
_DEPLOY_COMMAND: Final[str] = f"devops {' '.join(_PUSH_ARGS)} && devops {' '.join(_DEPLOY_ARGS)}"
_DEPLOY_STEP: Final[AgentStep] = AgentStep(
    text=(
        "From clean checkouts of origin/main of devops-cli and the infra repo, run "
        f"`devops {' '.join(_PUSH_ARGS)}` and `devops {' '.join(_DEPLOY_ARGS)}`"
    ),
    command=_DEPLOY_COMMAND,
    limit="1 deploy of stack devops",
    review="a second agent checks `devops k8s status`",
    document=DOC_DEPLOY,
)


def _overrides_agent_step(source: str, repo: str) -> AgentStep:
    """Return the agent step that adds `repo` to rendered `devops-cli-config-overrides`."""
    return AgentStep(
        text=f"Open a pull request adding {repo} to `{source}` in the environment repository",
        command="devops pr create",
        limit="1 pull request",
        review=f"a second agent checks rendered `{_OVERRIDES_CONFIGMAP}` includes {repo}",
        document=DOC_DEPLOY,
    )


_OVERRIDES_CONFIGMAP: Final[str] = "devops-cli-config-overrides"
_OVERRIDES_DATA_KEY: Final[str] = "overrides.yaml"
_KUSTOMIZE_OVERLAY_KEYS: Final[tuple[str, ...]] = (
    "patches",
    "patchesStrategicMerge",
    "patchesJson6902",
    "configMapGenerator",
)


@dataclass(frozen=True, slots=True)
class _OverridesRead:
    """What reading the rendered `devops-cli-config-overrides` ConfigMap gave (#7874)."""

    repos: frozenset[str] | None
    source: str
    reason: str = ""


def _parse_overrides_repos(rendered: str) -> frozenset[str] | None:
    """The `service.repos` list inside rendered ConfigMap `devops-cli-config-overrides`, or
    None when no matching ConfigMap exists in `rendered`."""
    for doc in yaml.safe_load_all(rendered):
        if not isinstance(doc, Mapping) or doc.get("kind") != "ConfigMap":
            continue
        meta = doc.get("metadata")
        if not isinstance(meta, Mapping):
            continue
        cm_name = str(meta.get("name") or "")
        if cm_name != _OVERRIDES_CONFIGMAP and not cm_name.startswith(f"{_OVERRIDES_CONFIGMAP}-"):
            continue
        data = doc.get("data")
        raw = str(data.get(_OVERRIDES_DATA_KEY) or "") if isinstance(data, Mapping) else ""
        parsed = yaml.safe_load(raw) if raw.strip() else {}
        if not isinstance(parsed, Mapping):
            return frozenset()
        service_cfg = parsed.get("service")
        repos = service_cfg.get("repos") if isinstance(service_cfg, Mapping) else None
        if not isinstance(repos, list):
            return frozenset()
        return frozenset(item.strip() for item in repos if isinstance(item, str) and item.strip())
    return None


def _overlay_resources(folder: Path, tmpdir: Path) -> list[str]:
    from devops_cli.k8s.template import is_kustomization

    if is_kustomization(folder):
        return [os.path.relpath(folder, tmpdir)]
    return [
        os.path.relpath(path, tmpdir)
        for path in sorted(folder.iterdir())
        if path.is_file() and path.suffix.lower() in (".yaml", ".yml")
    ]


def _render_kustomize_source(folder: Path, source: Mapping[str, Any]) -> str:
    """Render Application path `folder`, applying inline `source.kustomize` patches when
    present (#7874)."""
    from devops_cli.k8s.template import build_manifest_path

    kustomize = source.get("kustomize")
    if isinstance(kustomize, Mapping) and any(key in kustomize for key in _KUSTOMIZE_OVERLAY_KEYS):
        with tempfile.TemporaryDirectory(prefix="devops-onboard-overrides-") as root:
            tmpdir = Path(root)
            overlay: dict[str, Any] = {
                "apiVersion": "kustomize.config.k8s.io/v1beta1",
                "kind": "Kustomization",
                "resources": _overlay_resources(folder, tmpdir),
            }
            for key in _KUSTOMIZE_OVERLAY_KEYS:
                if key in kustomize:
                    overlay[key] = kustomize[key]
            (tmpdir / "kustomization.yaml").write_text(
                yaml.safe_dump(overlay, sort_keys=False), encoding="utf-8"
            )
            return build_manifest_path(tmpdir, local_read=True)
    return build_manifest_path(folder, local_read=True)


def _source_priority(app_name: str, source: Mapping[str, Any]) -> tuple[int, str]:
    path_text = str(source.get("path") or "")
    kustomize_text = yaml.safe_dump(source.get("kustomize")) if source.get("kustomize") else ""
    if app_name == "devops" or _OVERRIDES_CONFIGMAP in kustomize_text or "devops" in path_text:
        return (0, app_name)
    if not source.get("repoURL"):
        return (1, app_name)
    return (2, app_name)


def _prioritized_app_sources(env: EnvironmentTree) -> list[tuple[str, Mapping[str, Any]]]:
    from devops_cli.k8s.app_sources import application_sources
    from devops_cli.k8s.argocd_gate import discover_argocd_applications

    dirs = [folder for folder in env.application_dirs if folder.is_dir()]
    if not dirs:
        return []
    candidates = [
        (app_name, source)
        for app_name, doc in sorted(discover_argocd_applications(dirs).items())
        for source in application_sources(doc)
        if "path" in source
    ]
    return sorted(candidates, key=lambda entry: _source_priority(entry[0], entry[1]))


def _resolve_source_folder(
    source: Mapping[str, Any],
    env: EnvironmentTree,
    trees_holder: list[SourceTrees],
    tmpdir: Path,
) -> Path | None:
    """Resolve local or fetched path folder for an Application `source`, avoiding `git` calls
    when `source` has no `repoURL` (#7874)."""
    if not source.get("repoURL"):
        folder = (env.repo / str(source["path"])).resolve()
        if not folder.is_relative_to(env.repo.resolve()):
            return None
        return folder if folder.exists() else None
    from devops_cli.k8s.app_render import path_source_folder
    from devops_cli.k8s.app_sources import SourceTrees, normalize_git_url, repository_origin

    if not trees_holder:
        trees_holder.append(
            SourceTrees(env.repo, normalize_git_url(repository_origin(env.repo)), tmpdir)
        )
    resolved = path_source_folder(trees_holder[0], source)
    return resolved if resolved is not None and resolved.exists() else None


def _render_overrides_from_env(env: EnvironmentTree) -> _OverridesRead:
    """Render `env` with Kustomize to find `devops-cli-config-overrides` (#7874)."""
    from devops_cli.k8s.template import build_manifest_path, is_kustomization

    candidates = _prioritized_app_sources(env)
    trees_holder: list[SourceTrees] = []
    try:
        with tempfile.TemporaryDirectory(prefix="devops-onboard-sources-") as fetch_root:
            fetch_dir = Path(fetch_root)
            for app_name, source in candidates:
                folder = _resolve_source_folder(source, env, trees_holder, fetch_dir)
                if folder is None:
                    continue
                rendered = _render_kustomize_source(folder, source)
                repos = _parse_overrides_repos(rendered)
                if repos is not None:
                    return _OverridesRead(repos, f"{_OVERRIDES_CONFIGMAP} ({app_name})")
        if is_kustomization(env.root):
            rendered = build_manifest_path(env.root, local_read=True)
            repos = _parse_overrides_repos(rendered)
            if repos is not None:
                return _OverridesRead(repos, _OVERRIDES_CONFIGMAP)
    except (KubernetesError, ApplicationSourceError, OSError, yaml.YAMLError) as exc:
        detail = exc.message if isinstance(exc, DevOpsCLIError) else str(exc)
        return _OverridesRead(None, _OVERRIDES_CONFIGMAP, f"could not render {env.root}: {detail}")
    return _OverridesRead(
        None,
        _OVERRIDES_CONFIGMAP,
        f"environment tree {env.root} renders no ConfigMap {_OVERRIDES_CONFIGMAP}",
    )


def _read_deployed_overrides(ctx: RowContext, settings: Settings) -> _OverridesRead:
    """Read `devops-cli-config-overrides` from the resolved environment tree (#7874)."""
    from devops_cli.k8s.environment import find_environment

    try:
        env = find_environment(ctx.options.k8s_dir, settings=settings, start=ctx.options.workdir)
    except ConfigurationError as exc:
        return _OverridesRead(None, _OVERRIDES_CONFIGMAP, exc.message)
    if env is None:
        return _OverridesRead(
            None,
            _OVERRIDES_CONFIGMAP,
            "no environment tree found (set infra.repos or pass --k8s-dir)",
        )
    return _render_overrides_from_env(env)


def _service_row_when_listed(
    writer: RouteWriter, ctx: RowContext, overrides: _OverridesRead
) -> Row:
    name = "Service"
    if overrides.repos is None:
        step = AgentStep(
            text=(
                f"Configure `infra.repos` or pass `--k8s-dir` to read rendered "
                f"`{_OVERRIDES_CONFIGMAP}` ({overrides.reason})"
            ),
            command="devops repos onboard <repo> --k8s-dir <infra-checkout>/k8s",
            limit="1 read pass",
            review="a second agent checks row 13 reads rendered overrides",
            document=DOC_DEPLOY,
        )
        return Row(13, name, RowState.PERSON, reason=overrides.reason, agent_steps=(step,))
    if ctx.repo in overrides.repos:
        return Row(13, name, RowState.PRESENT)
    if not writer.confirm:
        return Row(
            13,
            name,
            RowState.PENDING,
            changes=(f"add {ctx.repo} to {overrides.source}",),
        )
    step = _overrides_agent_step(overrides.source, ctx.repo)
    return Row(
        13,
        name,
        RowState.PERSON,
        reason=f"{ctx.repo} is not in {overrides.source}",
        agent_steps=(step,),
    )


def service_row(
    writer: RouteWriter,
    ctx: RowContext,
    settings: Settings,
    *,
    deploy: Callable[[], DeployPlan],
) -> Row:
    """Row 13 (D4): the repository in `service.repos` and rendered `devops-cli-config-overrides`,
    then push-secrets and deploy-stack only from a clean checkout of `origin/main` of devops-cli,
    with an environment tree whose checkout is clean at its `origin/main` (#7290, #7874). The plan
    of the deploy comes from `deploy`, which row 12 shares."""
    name = "Service"
    listed = ctx.repo in settings.service.repos
    overrides = _read_deployed_overrides(ctx, settings)
    if listed:
        return _service_row_when_listed(writer, ctx, overrides)
    override_change = (
        [f"add {ctx.repo} to {overrides.source}"]
        if overrides.repos is None or ctx.repo not in overrides.repos
        else []
    )
    changes = (
        [f"add {ctx.repo} to service.repos"]
        + override_change
        + (
            [f"devops {' '.join(_PUSH_ARGS)}", f"devops {' '.join(_DEPLOY_ARGS)}"]
            if ctx.options.deploy
            else []
        )
    )
    if not writer.confirm:
        return Row(13, name, RowState.PENDING, changes=tuple(changes))
    plan = deploy()
    if plan.reason is not None:
        step = AgentStep(
            text=(
                f"Add {ctx.repo} to service.repos with `devops config set service.repos`, then "
                "deploy secrets and stack from clean origin/main checkouts"
            ),
            command=f"devops config set service.repos ... && {_DEPLOY_COMMAND}",
            limit="1 deploy of stack devops",
            review="a second agent checks `devops k8s status`",
            document=DOC_DEPLOY,
        )
        return Row(13, name, RowState.REFUSED, reason=plan.reason, agent_steps=(step,))
    writer.run("service-repos", lambda: _add_to_service_repos(settings, ctx.repo))
    extra_steps: list[AgentStep] = []
    if plan.tree is None:
        extra_steps.append(_DEPLOY_STEP)
    else:
        # The child commands read the tree that the check read.
        tree = ("--k8s-dir", str(plan.tree.root))
        writer.run("push-secrets", lambda: _run_devops(ctx.options.workdir, *_PUSH_ARGS, *tree))
        writer.run("deploy-stack", lambda: _run_devops(ctx.options.workdir, *_DEPLOY_ARGS, *tree))
    if overrides.repos is None or ctx.repo not in overrides.repos:
        extra_steps.append(_overrides_agent_step(overrides.source, ctx.repo))
    return Row(13, name, RowState.APPLIED, changes=tuple(changes), agent_steps=tuple(extra_steps))


def cluster_row(ctx: RowContext) -> Row:
    """Row 14: with `--service`, the services entry of the repository in the environment
    repository. Its values belong to the service repository (#8262)."""
    if not ctx.options.service:
        return Row(14, "Cluster", RowState.SKIPPED, reason="no --service")
    step = AgentStep(
        text=(
            f"Open a pull request adding `k8s/services/{ctx.options.repo.name}.yaml` for "
            f"{ctx.repo} to the environment repository"
        ),
        command="devops pr create",
        limit="1 pull request",
        review="a second agent checks the services entry and required checks",
        document=DOC_SERVICES_ENTRY,
    )
    return Row(14, "Cluster", RowState.PERSON, agent_steps=(step,))


def _first_point(qdrant: QdrantClient, collection: str, repo: str) -> dict[str, Any] | None:
    """One point of `repo` in `collection`, or None when the collection holds none."""
    points = qdrant.scroll_points(
        collection, filter_payload={"project_name": repo}, limit=1, with_payload=True
    )
    return points[0] if points else None


def _count_points(qdrant: QdrantClient, settings: Settings, repo: str) -> tuple[int, int]:
    """The points of `repo` by code and docs category."""
    code_collection, docs_collection = rag_collection_names(settings)
    if code_collection == docs_collection:
        return (
            qdrant.count_points(
                code_collection, filter_payload={"project_name": repo, "category": "code"}
            ),
            qdrant.count_points(
                docs_collection, filter_payload={"project_name": repo, "category": "docs"}
            ),
        )
    return (
        qdrant.count_points(code_collection, filter_payload={"project_name": repo}),
        qdrant.count_points(docs_collection, filter_payload={"project_name": repo}),
    )


def _index_lines(
    repo: str, settings: Settings, payload: dict[str, Any] | None
) -> tuple[list[str], bool]:
    """The `indexed`, `rag visibility` and `rag schedule` lines, and whether the index is current:
    both collections hold points with the visibility that GitHub returns (#3771). A count raises
    `DevOpsCLIError` when the store cannot be read."""
    qdrant = resolve_qdrant_client(settings=settings)
    code, docs = _count_points(qdrant, settings, repo)
    counts = f"code {code}, docs {docs}"
    indexed = "present" if code and docs else ("partial" if code or docs else "missing")
    lines = [f"indexed: {indexed}" + (f" ({counts})" if code or docs else "")]
    current = indexed == "present"
    if code or docs:
        code_collection, docs_collection = rag_collection_names(settings)
        point = _first_point(qdrant, code_collection if code else docs_collection, repo)
        value = ((point or {}).get("payload") or {}).get("visibility")
        recorded = str(value).lower() if value else None
        published = visibility_from_payload(payload) if payload else None
        if published is None:
            lines.append("rag visibility: not readable (the repository read failed)")
        elif recorded == published:
            lines.append(f"rag visibility: {published}")
        else:
            lines.append(
                f"rag visibility: mismatch (points {recorded or 'not recorded'}, github {published})"
            )
            current = False
    else:
        lines.append("rag visibility: not indexed")
    return lines, current


def rag_row(writer: RouteWriter, ctx: RowContext, settings: Settings) -> Row:
    """Row 15: the RAG index of the repository. With `--confirm` and a repository in
    `service.repos`, an index that is not current gets the ingestion pass of #1389 for that
    repository alone. The row informs only."""
    from devops_cli.ai.rag.ingest import run_ingest_pass

    name = "RAG"
    listed = ctx.repo in settings.service.repos
    schedule = "rag schedule: present" if listed else "rag schedule: missing (not in service.repos)"
    try:
        lines, current = _index_lines(ctx.repo, settings, ctx.repo_payload)
    except DevOpsCLIError as exc:
        return Row(
            15,
            name,
            RowState.NOT_READABLE,
            changes=(f"indexed: not readable ({exc.message})", schedule),
            informs_only=True,
        )
    lines.append(schedule)
    if current or not listed:
        return Row(
            15,
            name,
            RowState.PRESENT if current else RowState.SKIPPED,
            changes=tuple(lines),
            informs_only=True,
        )

    def ingest() -> tuple[int, int]:
        run_ingest_pass(repo_filter=[ctx.repo], settings=settings)
        return _count_points(resolve_qdrant_client(settings=settings), settings, ctx.repo)

    try:
        counts = writer.run("rag-pass", ingest)
    except DevOpsCLIError as exc:
        return Row(
            15, name, RowState.FAILED, changes=tuple(lines), reason=exc.message, informs_only=True
        )
    if counts is not None:
        lines.append(f"RAG points: code {counts[0]}, docs {counts[1]}")
    return Row(15, name, _write_state(writer), changes=tuple(lines), informs_only=True)


__all__ = [
    "DeployPlan",
    "app_row",
    "clean_main_reason",
    "cluster_row",
    "configured_apps",
    "deploy_plan",
    "labels_row",
    "rag_row",
    "service_row",
    "webhook_row",
    "webhook_step",
    "webhook_url_step",
]
