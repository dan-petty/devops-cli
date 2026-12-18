"""The roadmap step `infra-plan`: plan an open infra pull request and post or update its marked comment (#5129).

A runner Job runs the step on the three phases of the template (#9286): `prepare` clones the infra
repository into `work/infra` with the App key and writes the commit that it resolved, `agent` runs
the plan on that clone with the SSH key and no GitHub credential, and `publish` posts or updates the
marked comment from the output of `agent`. With no `--phase`, one process runs the plan on the
configured checkout and posts the comment, as it did before.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from devops_cli.config.constants import (
    CONST_ROADMAP_INFRA_CLONE_DIRNAME,
    CONST_ROADMAP_INFRA_PLAN_MARKER,
    CONST_ROADMAP_INFRA_PLAN_OUTPUT_FILE,
)
from devops_cli.config.settings import Settings, load_settings
from devops_cli.exceptions.infra import InfraReadError
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.infra.keys import infra_private_key
from devops_cli.infra.onboard import resolve_target
from devops_cli.infra.plan import (
    PlanRequest,
    plan_entry,
    plan_tables,
    render_plan_footer,
    render_plan_header,
    run_plan,
)
from devops_cli.infra.repo_tree import clone_repo, ref_name, resolve_ref
from devops_cli.lang import ERRORS, MESSAGES
from devops_cli.models.infra import InfraPlan, PlanStatus, ReadCommit
from devops_cli.roadmap.implement.implement_size import runner_size
from devops_cli.roadmap.job_launcher import RunnerUnit
from devops_cli.roadmap.job_result import InfraPlanResult
from devops_cli.roadmap.phases.files import RunFolders
from devops_cli.roadmap.phases.infra import (
    InfraPhaseInput,
    InfraPlanOutput,
    read_input,
    read_plan_output,
    write_input,
    write_output,
)
from devops_cli.roadmap.steps.infra_phase_dry_run import phase_access_allows
from devops_cli.roadmap.stores.comment_registry import CommentJob, CommentKind, JobComment
from devops_cli.roadmap.stores.job_comments import post_client_job_comment, write_job_comment

if TYPE_CHECKING:
    from devops_cli.github.client import GitHubClient

logger = logging.getLogger(__name__)

INFRA_PLAN_MARKER: Final[str] = CONST_ROADMAP_INFRA_PLAN_MARKER


def infra_plan_unit(
    repo: str,
    pull: int,
    head: str,
    *,
    playbook: str = "site.yaml",
) -> RunnerUnit:
    """The runner unit of an infra plan Job."""
    ref = RepoRef(repo)
    return RunnerUnit(
        row=ServiceRow.INFRA_PLAN,
        repo=ref,
        item=pull,
        args=(
            "roadmap",
            "step",
            "infra-plan",
            "--repo",
            repo,
            "--pull",
            str(pull),
            "--head",
            head,
            "--playbook",
            playbook,
        ),
        size=runner_size(ServiceRow.INFRA_PLAN),
        name=ref.unit_name(ServiceRow.INFRA_PLAN, head, pull),
        deadline=7200,
        annotations={
            "roadmap.devops-cli/head": head,
        },
    )


def render_plan_comment(repo: str, head: str, plan: InfraPlan, read: ReadCommit | Any) -> str:
    """Render the pull request comment for an infra plan."""
    header_lines = render_plan_header(plan, read)
    host_columns, host_cells, task_columns, task_cells = plan_tables(plan)
    footer_lines = render_plan_footer(plan)

    parts: list[str] = [INFRA_PLAN_MARKER, f"### Infra Plan for `{repo}@{head[:8]}`", ""]
    parts.extend(header_lines)
    parts.append("")
    if host_cells:
        parts.append("| " + " | ".join(host_columns) + " |")
        parts.append("| " + " | ".join(["---"] * len(host_columns)) + " |")
        for row in host_cells:
            parts.append("| " + " | ".join(row) + " |")
        parts.append("")
    if task_cells:
        parts.append(f"**{MESSAGES.infra.plan_caption}**")
        parts.append("")
        parts.append("| " + " | ".join(task_columns) + " |")
        parts.append("| " + " | ".join(["---"] * len(task_columns)) + " |")
        for row in task_cells:
            parts.append("| " + " | ".join(row) + " |")
        parts.append("")
    parts.extend(footer_lines)
    return "\n".join(parts)


def _post_plan_comment(
    repo: str,
    pull: int,
    head: str,
    plan_record: InfraPlan,
    read: ReadCommit,
    *,
    client: GitHubClient | None = None,
    target: Any = None,
) -> None:
    """Post the marked comment of the plan, or edit the one that the earlier run posted."""
    body = render_plan_comment(repo, head, plan_record, read)
    job_comment = JobComment(
        job=CommentJob.INFRA_PLAN,
        key=CommentJob.INFRA_PLAN.value,
        kind=CommentKind.STATE,
        body=body,
    )
    if target is None:
        post_client_job_comment(repo, pull, job_comment, client=client)
    else:
        from datetime import UTC, datetime

        write_job_comment(
            pull,
            job_comment,
            list_comments=target.list_comments,
            create_comment=lambda rendered: target.create_comment(rendered) and None,
            edit_comment=target.update_comment,
            actor=getattr(target, "session_login", None) or None,
            now=datetime.now(UTC),
            make_result=lambda _url, posted: posted,
        )


def _plan_result(plan: InfraPlan) -> InfraPlanResult:
    """The result of a plan that the step posted: `FAILED` when the plan failed (#10489)."""
    return InfraPlanResult.FAILED if plan.status is PlanStatus.FAILED else InfraPlanResult.PLANNED


def _key_prefix(settings: Settings, repo: str) -> str | None:
    """The `devops ssh` prefix of the repository, or none when the settings hold no entry."""
    entry = settings.infra.entry(RepoRef(repo))
    return None if entry is None else entry.ssh_key_prefix


def require_infra_key(settings: Settings, repo: str) -> Path:
    """The SSH key of the agent phase, after the check that the repository has one: the file of
    `ANSIBLE_SSH_PRIVATE_KEY_FILE`, else the newest key of `ssh.key_dir`. The message names the
    folder and Secret `devops/infra-ssh-key` (#9286).

    Raises:
        InfraReadError: neither source holds a key.
    """
    prefix = _key_prefix(settings, repo)
    key = infra_private_key(settings, prefix)
    if key is None:
        raise InfraReadError(
            ERRORS.infra.phase_key_missing.format(
                repo=repo, folder=settings.ssh.key_dir, prefix=prefix or ""
            )
        )
    return key


def prepare_infra_plan(repo: str, head: str, folders: RunFolders) -> InfraPhaseInput:
    """The phase `prepare` of an infra plan (#9286): clone `repo` into `work/infra` with the App
    key, resolve the ref or commit that `head` names, and write it to `work/infra-state.json`. It
    runs no playbook."""
    folders.make()
    clone = folders.work / CONST_ROADMAP_INFRA_CLONE_DIRNAME
    clone_repo(repo, clone)
    commit = resolve_ref(clone, head)
    held = InfraPhaseInput(repo=repo, ref=ref_name(head), commit=commit)
    write_input(folders, held)
    return held


def collect_infra_plan(
    repo: str,
    folders: RunFolders,
    *,
    playbook: str = "site.yaml",
    settings: Settings | None = None,
) -> InfraPlanOutput:
    """The agent phase of an infra plan (#9286): plan `playbook` on the clone of `prepare` with the
    SSH key and no GitHub request, and write the plan and the commit that it read to
    `out/infra-plan.json`."""
    active_settings = settings or load_settings()
    held = read_input(folders)
    require_infra_key(active_settings, repo)
    clone = folders.work / CONST_ROADMAP_INFRA_CLONE_DIRNAME
    target = resolve_target(repo, path=clone, settings=active_settings)
    entry = plan_entry(target, active_settings)
    request = PlanRequest(playbook=playbook, ref=held.ref)
    read = ReadCommit(
        ref=held.ref, commit=held.commit, checkout_branch=None, checkout_commit=held.commit
    )
    plan_record, read = run_plan(
        target, entry, active_settings, request, commit=held.commit, read=read
    )
    output = InfraPlanOutput(repo=repo, plan=plan_record, read=read)
    write_output(folders, CONST_ROADMAP_INFRA_PLAN_OUTPUT_FILE, output)
    return output


def publish_infra_plan(
    repo: str,
    pull: int,
    head: str,
    folders: RunFolders,
    *,
    client: GitHubClient | None = None,
    target: Any = None,
) -> InfraPlanResult:
    """The phase `publish` of an infra plan (#9286): read the plan of the agent phase as data and
    post or update the marked comment, as one run does. It runs no playbook, and it returns the
    plan result after it posts the comment (#10489)."""
    output = read_plan_output(folders, repo)
    _post_plan_comment(repo, pull, head, output.plan, output.read, client=client, target=target)
    return _plan_result(output.plan)


def run_infra_plan(
    repo: str,
    pull: int,
    head: str,
    *,
    playbook: str = "site.yaml",
    settings: Settings | None = None,
    client: GitHubClient | None = None,
    target: Any = None,
    dry_run: bool = False,
    plan_runner: Callable[..., tuple[InfraPlan, Any]] | None = None,
) -> InfraPlanResult | None:
    """Run an infra plan for a pull request and post or update the marked comment. It returns the
    plan result after it posts the comment, and None when it posts none (#10489)."""
    active_settings = settings or load_settings()
    if not phase_access_allows(repo, "infra-plan", settings=active_settings):
        return None

    if dry_run:
        return None

    runner = plan_runner or run_plan
    target_obj = resolve_target(repo, path=None, settings=active_settings)
    plan_cfg = plan_entry(target_obj, active_settings)
    request = PlanRequest(playbook=playbook, ref=head)
    plan_record, read = runner(target_obj, plan_cfg, active_settings, request)

    _post_plan_comment(repo, pull, head, plan_record, read, client=client, target=target)

    return _plan_result(plan_record)


__all__ = [
    "INFRA_PLAN_MARKER",
    "collect_infra_plan",
    "infra_plan_unit",
    "prepare_infra_plan",
    "publish_infra_plan",
    "render_plan_comment",
    "require_infra_key",
    "run_infra_plan",
]
