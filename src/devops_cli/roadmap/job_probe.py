"""The probe of the Job creates of the roadmap Service (#9493).

The ValidatingAdmissionPolicy `roadmap-service-jobs` judges each Job that the Service creates, and
only that user. A change of a template that the policy refuses passes review and the checks, and
fails when the Service creates its first Job. The P0 of #9486 refused each stage Job for about 18
hours, because no round got to a create.

The probe sends one dry-run create (`dry_run="All"`) for each Job kind: `stage`, `implement`,
`fix-checks`, `fix-conflict`, `docs-audit`, `infra-plan` and `infra-apply`. The Service sends it as
its own ServiceAccount, so the policy matches it and the probe needs no impersonation right. The
API server runs its admission and makes no Job and no pod, and the probe claims no item.

Each body comes from the builder that the real create calls, with inputs that only the probe uses:
`job_launcher.runner_job` and the unit builders of the rows for the six runner kinds, and
`cluster_job.stage_workflow` for the stage kind (#6594). So a change of a real Job or Workflow
changes its probe, and no copy of a manifest or of a CEL rule drifts. The name of a probe keeps the
prefix of its kind, and no real Job or Workflow has it. The probe does not call `launch`, which
stops while a Service maintenance pause is active.

The create sets the gauge `devops_cli_service_job_create_refused{row, repo}` (`refusal_noted`):
1 when the API refuses it with 403 or 422, and 0 when it accepts it. A dry-run create of a name
that exists gets 409 and no admission decision, so it is no refusal. A request that fails for
another reason (a missing CronJob, a 500, no answer) fails its kind only: the probe logs it at
ERROR, sends the other kinds, and raises at the end. A kind has a probe only when
a repository serves it: the first repository of `service.repos` for the five repository rows, and
the first of `infra.repos` for `infra-plan` and `infra-apply`. The round reads CronJob
`devops-cli-runner` once (`_RoundCronJobs`): 1 CronJob read and 7 creates (1 stage Workflow and
6 runner Jobs), and a failed read fails the runner kinds only.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from enum import StrEnum
from functools import partial
from typing import Any, Final

from devops_cli.config.settings import Settings, load_settings
from devops_cli.exceptions.k8s import (
    ClusterJobError,
    ClusterJobExistsError,
    ClusterJobRefusedError,
)
from devops_cli.github.repo_ref import RepoRef, ServiceRow
from devops_cli.k8s.cluster_job import (
    RUNNER_TEMPLATE,
    JobTemplate,
    implement_workflow,
    stage_workflow,
)
from devops_cli.k8s.cluster_job_api import ClusterJobs
from devops_cli.lang import MESSAGES
from devops_cli.roadmap.fix_checks_row import FixConflictDue, FixDue, fix_conflict_unit, fix_unit
from devops_cli.roadmap.job_launcher import RunnerUnit, dry_run, refusal_noted
from devops_cli.roadmap.review_row import ReviewDue, review_unit
from devops_cli.roadmap.stage.stage_submit import stage_deadline_at
from devops_cli.roadmap.steps.docs_audit import docs_audit_unit
from devops_cli.roadmap.steps.infra_apply import infra_apply_unit
from devops_cli.roadmap.steps.infra_plan import infra_plan_unit

logger = logging.getLogger(__name__)

# The input of each probe name, and the item and the pull request of each probe. The stage rule
# needs an item that matches `^[1-9][0-9]*$`.
PROBE_KEY: Final[str] = "probe"
PROBE_NUMBER: Final[int] = 1
_PROBE_BASE: Final[str] = "main"
_POD_SPEC_PATH: Final[str] = "spec.jobTemplate.spec.template.spec"


class ProbeResult(StrEnum):
    """What the API server said to the dry-run create of one Job kind."""

    ADMITTED = "admitted"
    REFUSED = "refused"
    EXISTS = "exists"
    FAILED = "failed"


@dataclass(frozen=True)
class ProbeLine:
    """The result of the probe of one Job kind of one repository."""

    row: ServiceRow
    repo: str
    result: ProbeResult


def probe_units(settings: Settings, now: datetime) -> dict[ServiceRow, RunnerUnit]:
    """The runner unit of each runner kind that a repository serves, built by the builder of its
    row with the inputs of the probe. The kinds that need a repository of `service.repos` have no
    unit when it is empty, and `infra-plan` and `infra-apply` have none when `infra.repos` is."""
    units: dict[ServiceRow, RunnerUnit] = {}
    if settings.service.repos:
        repo = settings.service.repos[0]
        ref = RepoRef(repo)
        due = FixDue(pull=PROBE_NUMBER, head=PROBE_KEY, check=PROBE_KEY, item=PROBE_NUMBER)
        conflict = FixConflictDue(
            pull=PROBE_NUMBER, base=_PROBE_BASE, head=PROBE_KEY, item=PROBE_NUMBER
        )
        units[ServiceRow.FIX_CHECKS] = fix_unit(
            repo, due, attempt=1, confirm=True, suspend=False, now=now
        )
        units[ServiceRow.FIX_CONFLICT] = fix_conflict_unit(
            repo, conflict, attempt=1, confirm=True, suspend=False, now=now
        )
        review = ReviewDue(pull=PROBE_NUMBER, head=PROBE_KEY, item=PROBE_NUMBER)
        units[ServiceRow.REVIEW] = review_unit(
            repo,
            review,
            confirm=True,
            now=now,
            name=ref.unit_name(ServiceRow.REVIEW, PROBE_KEY, PROBE_NUMBER),
        )
        units[ServiceRow.DOCS_AUDIT] = replace(
            docs_audit_unit(repo),
            name=ref.unit_name(ServiceRow.DOCS_AUDIT, PROBE_KEY),
        )
    if settings.infra.repos:
        infra = settings.infra.repos[0].repo
        units[ServiceRow.INFRA_PLAN] = infra_plan_unit(infra, PROBE_NUMBER, PROBE_KEY)
        units[ServiceRow.INFRA_APPLY] = infra_apply_unit(infra, PROBE_NUMBER, PROBE_KEY)
    return units


class _RoundCronJobs:
    """The CronJobs that one round of the probe reads, each one read at most once. The read is
    lazy and happens at the first kind that needs it, so a missing CronJob fails the kinds that
    use it and no other kind. The result of a read, a CronJob or its error, is kept for the
    round only: the next round makes a new object and reads again, so a change of a template
    shows in the next round. A CronJob without a pod template is no Job to create, so it fails
    its kinds with ClusterJobError, as a missing CronJob does."""

    def __init__(self, api: ClusterJobs) -> None:
        self._api = api
        self._read: dict[str, dict[str, Any] | ClusterJobError] = {}

    def get(self, template: JobTemplate) -> dict[str, Any]:
        """The CronJob of `template`. Raises ClusterJobError, the same error at each call of the
        round, when the read fails or the CronJob has no pod template."""
        if template.cronjob not in self._read:
            self._read[template.cronjob] = self._fetch(template)
        found = self._read[template.cronjob]
        if isinstance(found, ClusterJobError):
            raise found
        return found

    def _fetch(self, template: JobTemplate) -> dict[str, Any] | ClusterJobError:
        try:
            cronjob = self._api.cronjob(template)
        except ClusterJobError as error:
            return error
        try:
            cronjob["spec"]["jobTemplate"]["spec"]["template"]["spec"]
        except KeyError, TypeError:
            return ClusterJobError(
                MESSAGES.k8s.job_cronjob_field_missing.format(
                    cronjob=template.cronjob, path=_POD_SPEC_PATH
                )
            )
        return cronjob


def _send_stage(api: ClusterJobs, repo: str, now: datetime) -> str:
    """The dry-run create of the stage Workflow of the probe of `repo` (#6594, #9493)."""
    ref = RepoRef(repo)
    name = ref.unit_name(ServiceRow.STAGE, PROBE_KEY, PROBE_NUMBER)
    workflow = stage_workflow(
        ref,
        PROBE_NUMBER,
        name,
        deadline=stage_deadline_at(now),
        branch=PROBE_KEY,
        worktree=PROBE_KEY,
    )
    with refusal_noted(ServiceRow.STAGE, ref):
        return api.create_workflow(workflow, dry_run=True)


def _send_implement(api: ClusterJobs, repo: str, now: datetime) -> str:
    """The dry-run create of the implement Workflow of the probe of `repo` (#3105, #9493)."""
    ref = RepoRef(repo)
    name = ref.unit_name(ServiceRow.IMPLEMENT, PROBE_KEY, PROBE_NUMBER)
    workflow = implement_workflow(
        ref,
        PROBE_NUMBER,
        name,
        branch=PROBE_KEY,
        worktree=PROBE_KEY,
        now=now,
    )
    with refusal_noted(ServiceRow.IMPLEMENT, ref):
        return api.create_workflow(workflow, dry_run=True)


def _send_runner(api: ClusterJobs, cronjobs: _RoundCronJobs, unit: RunnerUnit) -> str:
    """The dry-run create of the Job of `unit`, from CronJob `devops-cli-runner`, which the round
    reads once for its six runner kinds. A missing CronJob fails the runner kinds only."""
    return dry_run(api, unit, cronjob=cronjobs.get(RUNNER_TEMPLATE))


def run_job_probe(
    jobs: ClusterJobs | None = None,
    *,
    settings: Settings | None = None,
    now: datetime | None = None,
) -> tuple[ProbeLine, ...]:
    """Send the dry-run create of each Job kind that a repository serves, set the gauge of each,
    log one line for each at INFO, and give the lines. The API server's message of a refusal is
    logged at ERROR by the gauge (`refusal_noted`).

    A kind whose request fails for a reason that is no refusal of the create, such as a missing
    CronJob or no answer from the API server, is logged at ERROR with its row and repository and
    does not stop the other kinds. The probe sends every kind first and then raises
    ClusterJobError for the kinds that failed.
    """
    api = jobs or ClusterJobs()
    active = settings or load_settings()
    moment = now or datetime.now(UTC)
    units = probe_units(active, moment)
    cronjobs = _RoundCronJobs(api)
    sends: list[tuple[ServiceRow, str, Callable[[], str]]] = []
    if active.service.repos:
        primary_repo = active.service.repos[0]
        sends.append(
            (ServiceRow.STAGE, primary_repo, partial(_send_stage, api, primary_repo, moment))
        )
        sends.append(
            (
                ServiceRow.IMPLEMENT,
                primary_repo,
                partial(_send_implement, api, primary_repo, moment),
            )
        )
    sends.extend(
        (row, unit.repo.key, partial(_send_runner, api, cronjobs, unit))
        for row, unit in units.items()
    )
    lines: list[ProbeLine] = []
    failures: list[str] = []
    for row, repo, send in sends:
        try:
            send()
        except ClusterJobRefusedError:
            result = ProbeResult.REFUSED
        except ClusterJobExistsError:
            result = ProbeResult.EXISTS
        except ClusterJobError as error:
            result = ProbeResult.FAILED
            logger.error(
                MESSAGES.k8s.job_probe_failed_kind.format(row=row, repo=repo, error=error),
                exc_info=True,
            )
            failures.append(f"{row} {repo}: {error}")
        else:
            result = ProbeResult.ADMITTED
        logger.info(MESSAGES.k8s.job_probe_line.format(row=row, repo=repo, result=result))
        lines.append(ProbeLine(row, repo, result))
    if failures:
        raise ClusterJobError(
            MESSAGES.k8s.job_probe_failed_kinds.format(failures="; ".join(failures))
        )
    return tuple(lines)


__all__ = ["PROBE_KEY", "PROBE_NUMBER", "ProbeLine", "ProbeResult", "probe_units", "run_job_probe"]
