"""The roadmap step `infra-apply`: plan and apply a merged infra pull request (#5130).

A runner Job runs the step on the three phases of the template (#9286): `prepare` clones the infra
repository into `work/infra` with the App key, resolves the commit and checks that `origin` holds it,
`agent` plans and applies on that clone with the SSH key and no GitHub credential, and `publish`
posts the comment, manages the failure issue and writes the `infra_apply` result line. With no
`--phase`, one process runs the plan and the apply on the configured checkout, as it did before.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from typing import TYPE_CHECKING, Any, Final

from devops_cli.config.constants import (
    CONST_ROADMAP_INFRA_APPLY_MARKER,
    CONST_ROADMAP_INFRA_APPLY_OUTPUT_FILE,
    CONST_ROADMAP_INFRA_CLONE_DIRNAME,
)
from devops_cli.config.settings import Settings, load_settings
from devops_cli.exceptions.infra import InfraApplyRefusedError
from devops_cli.exceptions.k8s import ClusterJobExistsError
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.github.session import get_github_session
from devops_cli.infra.access import _ORDER, AgentAccess
from devops_cli.infra.apply import (
    ApplyRequest,
    apply_saved_plan,
    apply_table,
    audit_details,
    record_apply,
    render_apply_footer,
    render_apply_header,
)
from devops_cli.infra.onboard import resolve_target
from devops_cli.infra.plan import (
    PlanRequest,
    plan_entry,
    plan_tables,
    render_plan_footer,
    render_plan_header,
    run_plan,
)
from devops_cli.infra.repo_tree import clone_repo, origin_holds, ref_name, resolve_ref
from devops_cli.k8s.cluster_job_api import ClusterJobs
from devops_cli.lang import ERRORS, MESSAGES
from devops_cli.models.infra import (
    ApplyReport,
    ApplyResult,
    HostOutcome,
    InfraPlan,
    PlanStatus,
    ReadCommit,
)
from devops_cli.roadmap.job_launcher import RunnerUnit, launch
from devops_cli.roadmap.phases.files import RunFolders
from devops_cli.roadmap.phases.infra import (
    InfraApplyOutput,
    InfraPhaseInput,
    read_apply_output,
    read_input,
    write_input,
    write_output,
)
from devops_cli.roadmap.steps.infra_phase_dry_run import phase_access_allows
from devops_cli.roadmap.steps.infra_plan import require_infra_key
from devops_cli.roadmap.stores.comment_registry import (
    CommentJob,
    CommentKind,
    JobComment,
    infra_apply_failure_marker,
)
from devops_cli.roadmap.stores.job_comments import post_client_job_comment, write_job_comment

if TYPE_CHECKING:
    from devops_cli.github.client import GitHubClient

logger = logging.getLogger(__name__)

INFRA_APPLY_MARKER: Final[str] = CONST_ROADMAP_INFRA_APPLY_MARKER


def infra_apply_unit(
    repo: str,
    pull: int,
    commit: str,
    *,
    playbook: str = "site.yaml",
) -> RunnerUnit:
    """The runner unit of an infra apply Job."""
    ref = RepoRef(repo)
    return RunnerUnit(
        row=ServiceRow.INFRA_APPLY,
        repo=ref,
        item=pull,
        args=(
            "roadmap",
            "step",
            "infra-apply",
            "--repo",
            repo,
            "--pull",
            str(pull),
            "--commit",
            commit,
            "--playbook",
            playbook,
        ),
        name=ref.unit_name(ServiceRow.INFRA_APPLY, commit, pull),
        deadline=7200,
        annotations={
            "roadmap.devops-cli/commit": commit,
        },
    )


def launch_infra_apply(
    repo: str,
    pull: int,
    commit: str,
    *,
    playbook: str = "site.yaml",
    settings: Settings | None = None,
    jobs: ClusterJobs | None = None,
) -> str | None:
    """Launch a cluster Job for infra apply if the repository is at level safe or full."""
    active_settings = settings or load_settings()
    ref = RepoRef(repo)
    entry = active_settings.infra.entry(ref)
    access = entry.agent_access if entry is not None else AgentAccess.NONE
    if _ORDER.index(access) < _ORDER.index(AgentAccess.SAFE):
        return None
    unit = infra_apply_unit(repo, pull, commit, playbook=playbook)
    cluster_jobs = jobs or ClusterJobs()
    try:
        return launch(cluster_jobs, unit)
    except ClusterJobExistsError:
        return None


def render_apply_comment(repo: str, commit: str, report: ApplyReport) -> str:
    """Render the pull request comment for an infra apply with its result and audit record."""
    header_lines = render_apply_header(report)
    columns, cells = apply_table(report)
    footer_lines = render_apply_footer(report)
    audit = audit_details(report)
    audit_json = json.dumps(audit, indent=2)

    parts: list[str] = [
        f"{INFRA_APPLY_MARKER} commit={commit}",
        f"### Infra Apply for `{repo}@{commit[:8]}`",
        "",
    ]
    parts.extend(header_lines)
    parts.append("")
    if cells:
        parts.append("| " + " | ".join(columns) + " |")
        parts.append("| " + " | ".join(["---"] * len(columns)) + " |")
        for row in cells:
            parts.append("| " + " | ".join(row) + " |")
        parts.append("")
    parts.extend(footer_lines)
    parts.append("")
    parts.append("<details><summary>Audit record (infra.apply)</summary>")
    parts.append("")
    parts.append("```json")
    parts.append(audit_json)
    parts.append("```")
    parts.append("</details>")
    return "\n".join(parts)


def render_failed_plan_comment(
    repo: str, commit: str, plan: InfraPlan, read: ReadCommit | Any
) -> str:
    """Render the pull request comment when the plan failed."""
    header_lines = render_plan_header(plan, read)
    host_columns, host_cells, task_columns, task_cells = plan_tables(plan)
    footer_lines = render_plan_footer(plan)
    parts: list[str] = [
        f"{INFRA_APPLY_MARKER} commit={commit}",
        f"### Infra Apply for `{repo}@{commit[:8]}`",
        "",
        "**Plan failed; apply not started.**",
        "",
    ]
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


def failure_marker(repo: str, host: str) -> str:
    """The marker string for an apply failure issue."""
    return infra_apply_failure_marker(repo, host)


def manage_apply_failure_issue(
    client: GitHubClient,
    repo: str,
    commit: str,
    host: str,
    reason: str,
    *,
    plan_id: str | None = None,
) -> str | None:
    """Create or update one failure issue in `repo` for `host`."""
    marker = failure_marker(repo, host)
    hits = client.search_issue_bodies(repo, marker)
    open_hits: list[int] = []
    for hit in hits:
        if hit.state == "open" and hit.body and marker in hit.body:
            open_hits.append(hit.number)
    open_hits.sort()

    title = f"fix(infra): apply failed on {host} in {repo}"
    body_lines = [
        marker,
        f"## Infra Apply Failure on `{host}`",
        "",
        f"- **Repository**: `{repo}`",
        f"- **Commit**: `{commit}`",
    ]
    if plan_id:
        body_lines.append(f"- **Plan**: `{plan_id}`")
    body_lines.extend(
        [
            f"- **Reason**: {reason}",
            "",
            "The node stays cordoned. Resolve the problem, then plan and apply again on a workstation.",
        ]
    )
    body = "\n".join(body_lines) + "\n"

    if open_hits:
        issue_num = open_hits[0]
        client.update_issue_body(repo, issue_num, body)
        return f"Updated issue #{issue_num} in {repo} for host {host}."

    issue_num = client.create_issue(repo, title=title, body=body, labels=())
    return f"Opened issue #{issue_num} in {repo} for host {host}."


def _apply_comment_writer(
    repo: str,
    pull: int,
    commit: str,
    *,
    client: GitHubClient | None = None,
    target: Any = None,
) -> Callable[[str], None]:
    """The function that posts or edits the marked comment of the apply of `commit`."""

    def _write_apply_comment(body_text: str) -> None:
        job_comment = JobComment(
            job=CommentJob.INFRA_APPLY,
            key=commit,
            kind=CommentKind.STATE,
            body=body_text,
        )
        if target is None:
            post_client_job_comment(repo, pull, job_comment, client=client)
            return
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

    return _write_apply_comment


def _failed_host(plan_record: InfraPlan) -> tuple[str, str]:
    """The host and the reason of a plan that failed."""
    failed_host = next((h for h in plan_record.hosts if h.failed), None)
    host_name = (
        failed_host.host
        if failed_host
        else (plan_record.hosts[0].host if plan_record.hosts else "unknown")
    )
    failed_reason = failed_host.failed[0].reason if failed_host and failed_host.failed else None
    return host_name, failed_reason or "Plan failed"


def _stopped_host(report: ApplyReport) -> tuple[str, str]:
    """The host and the reason of an apply that stopped."""
    stopped_host = next((h for h in report.hosts if h.outcome is HostOutcome.STOPPED), None)
    host_name = (
        stopped_host.host if stopped_host else (report.hosts[0].host if report.hosts else "unknown")
    )
    reason = (stopped_host.reason if stopped_host else report.reason) or "Apply stopped"
    return host_name, reason


def prepare_infra_apply(repo: str, commit_ref: str, folders: RunFolders) -> InfraPhaseInput:
    """The phase `prepare` of an infra apply (#9286): clone `repo` into `work/infra` with the App
    key, resolve the ref or commit that `commit_ref` names, check that `origin` holds it, and write
    the commit and the hold to `work/infra-state.json`. It runs no playbook.

    Raises:
        InfraApplyRefusedError: no ref of `origin` holds the commit.
    """
    folders.make()
    clone = folders.work / CONST_ROADMAP_INFRA_CLONE_DIRNAME
    clone_repo(repo, clone)
    commit = resolve_ref(clone, commit_ref)
    hold = origin_holds(clone, commit, commit_ref, fetch=False)
    if hold is None:
        raise InfraApplyRefusedError(
            ERRORS.infra.apply_commit_not_on_origin.format(commit=commit, ref=commit_ref)
        )
    held = InfraPhaseInput(
        repo=repo, ref=ref_name(commit_ref), commit=commit, origin_hold=hold.value
    )
    write_input(folders, held)
    return held


def collect_infra_apply(
    repo: str,
    pull: int,
    folders: RunFolders,
    *,
    playbook: str = "site.yaml",
    settings: Settings | None = None,
) -> InfraApplyOutput:
    """The agent phase of an infra apply (#9286): plan and apply the plan on the clone of
    `prepare` with the SSH key and no GitHub request, and write the plan, the commit, the apply
    report and its counts to `out/infra-apply.json`. It writes no audit record and no result line;
    `publish` writes them once."""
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
    report: ApplyReport | None = None
    if plan_record.status is PlanStatus.OK:
        apply_req = ApplyRequest(plan_id=plan_record.id, playbook=plan_record.playbook, item=pull)
        failed_reports: list[ApplyReport] = []
        try:
            report = apply_saved_plan(
                target,
                active_settings,
                apply_req,
                approve=lambda _: True,
                record=False,
                hold_checked=bool(held.origin_hold),
                on_failure=failed_reports.append,
            )
        except Exception:  # failure report captured by on_failure for publish phase
            if not failed_reports:
                raise
            report = failed_reports[0]
    output = InfraApplyOutput(repo=repo, plan=plan_record, read=read, report=report)
    write_output(folders, CONST_ROADMAP_INFRA_APPLY_OUTPUT_FILE, output)
    return output


def publish_infra_apply(
    repo: str,
    pull: int,
    commit: str,
    folders: RunFolders,
    *,
    client: GitHubClient | None = None,
    target: Any = None,
) -> int:
    """The phase `publish` of an infra apply (#9286): read the plan and the apply report of the
    agent phase as data, post or update the marked comment, create or update the failure issue as
    one run does, and write the audit record, the metric and the `infra_apply` result line once."""
    output = read_apply_output(folders, repo)
    write_comment = _apply_comment_writer(repo, pull, commit, client=client, target=target)
    gh_client = client if client is not None else get_github_session().client

    if output.report is None:
        body = render_failed_plan_comment(repo, commit, output.plan, output.read)
        write_comment(body)
        host_name, reason = _failed_host(output.plan)
        manage_apply_failure_issue(
            gh_client, repo, commit, host_name, reason, plan_id=output.plan.id
        )
        return 1

    report = output.report
    write_comment(render_apply_comment(repo, commit, report))
    record_apply(report, item=pull, changed=report.changed, retries=report.retries)
    if report.result is not ApplyResult.OK:
        host_name, reason = _stopped_host(report)
        manage_apply_failure_issue(
            gh_client, repo, commit, host_name, reason, plan_id=report.plan_id
        )
        return 1
    return 0


def run_infra_apply(
    repo: str,
    pull: int,
    commit: str,
    *,
    playbook: str = "site.yaml",
    settings: Settings | None = None,
    client: GitHubClient | None = None,
    target: Any = None,
    dry_run: bool = False,
    plan_runner: Callable[..., tuple[InfraPlan, Any]] | None = None,
    apply_runner: Callable[..., ApplyReport] | None = None,
) -> int:
    """Run an infra apply for a merged pull request and post or update the marked comment."""
    active_settings = settings or load_settings()
    if not phase_access_allows(repo, "infra-apply", settings=active_settings):
        return 0

    if dry_run:
        return 0

    runner_plan = plan_runner or run_plan
    target_obj = resolve_target(repo, path=None, settings=active_settings)
    plan_cfg = plan_entry(target_obj, active_settings)
    request = PlanRequest(playbook=playbook, ref=commit)
    plan_record, read = runner_plan(target_obj, plan_cfg, active_settings, request)

    gh_client = client if client is not None else get_github_session().client
    _write_apply_comment = _apply_comment_writer(repo, pull, commit, client=client, target=target)

    if plan_record.status is not PlanStatus.OK:
        body = render_failed_plan_comment(repo, commit, plan_record, read)
        _write_apply_comment(body)
        host_name, reason = _failed_host(plan_record)
        manage_apply_failure_issue(
            gh_client, repo, commit, host_name, reason, plan_id=plan_record.id
        )
        return 1

    runner_apply = apply_runner or apply_saved_plan
    apply_req = ApplyRequest(plan_id=plan_record.id, playbook=plan_record.playbook, item=pull)
    report = runner_apply(target_obj, active_settings, apply_req, approve=lambda _: True)

    body = render_apply_comment(repo, commit, report)
    _write_apply_comment(body)

    if report.result is not ApplyResult.OK:
        host_name, reason = _stopped_host(report)
        manage_apply_failure_issue(
            gh_client, repo, commit, host_name, reason, plan_id=report.plan_id
        )
        return 1

    return 0


__all__ = [
    "INFRA_APPLY_MARKER",
    "collect_infra_apply",
    "failure_marker",
    "infra_apply_unit",
    "launch_infra_apply",
    "manage_apply_failure_issue",
    "prepare_infra_apply",
    "publish_infra_apply",
    "render_apply_comment",
    "render_failed_plan_comment",
    "run_infra_apply",
]
