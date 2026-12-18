"""The order of the rows of one onboarding run, the output, and the dry run.

`onboard_repository` runs the rows in the order that their reads and writes need, and gives them
in number order. A read that fails makes its row `not readable`, and a write that fails makes it
`failed`; the other rows still run, and the next run goes on from the live state. With `--confirm`,
a failed preflight stops the run before its first write. Rows 9 and 11 of the template repository
and of a leaf repository are skipped.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any, Final

from devops_cli.dry_run.requests import PlannedRequest
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.github.onboard.baseline import (
    LABELS_FILE,
    RELEASE_PLEASE_CONFIG,
    Baseline,
    BaselineUnreadableError,
    answer_sources,
    check_answer_flags,
    derive_answers,
    labels_from_yaml,
    read_answers,
    render_answers,
    render_baseline,
    resolve_ref,
)
from devops_cli.github.onboard.model import (
    AgentStep,
    AnswerEntry,
    OnboardOptions,
    OnboardReport,
    PersonStep,
    Row,
    RowContext,
    RowState,
)
from devops_cli.github.onboard.openspec_row import openspec_row
from devops_cli.github.onboard.routes import (
    READS,
    ROUTES,
    TEMPLATE_BRANCH,
    RouteWriteError,
    RouteWriter,
)
from devops_cli.github.onboard.service_rows import (
    app_row,
    cluster_row,
    deploy_plan,
    labels_row,
    rag_row,
    service_row,
    webhook_row,
)
from devops_cli.github.onboard.settings_rows import (
    code_quality_row,
    create_row,
    environment_row,
    preflight_row,
    probe_rulesets,
    read_repository,
    release_secret_row,
    repository_row,
    ruleset_row,
    security_row,
    token_scopes,
)
from devops_cli.github.onboard.template_pr import (
    LEAF_REASON,
    open_pull,
    ready_row,
    template_row,
)
from devops_cli.github.repo_ref import RepoRef

if TYPE_CHECKING:
    from devops_cli.config.settings import Settings
    from devops_cli.github.session import GitHubSession

# The number and name of each row, in the order of the output (design of #6773).
ROW_NAMES: Final[dict[int, str]] = {
    0: "Preflight",
    1: "Create",
    2: "Repository",
    3: "Security",
    4: "Code Quality",
    5: "Environment",
    6: "Release secret",
    7: "App check",
    8: "Labels",
    9: "Template pull request",
    10: "Ruleset",
    11: "Ready",
    12: "Webhook",
    13: "Service",
    14: "Cluster",
    15: "RAG",
    16: "OpenSpec",
}
# The states of a template pull request whose checks have not passed: the ruleset waits, so it
# requires only the checks that reported (D3).
_OPEN_CHECKS: Final[frozenset[RowState]] = frozenset({RowState.WAITING, RowState.FAILED})
# Why rows 9 and 11 of `github.template_repository` are skipped (#7873).
_TEMPLATE_SOURCE_REASON: Final[str] = (
    "the template repository is the source of the template files and holds no render of them"
)

logger = logging.getLogger(__name__)


def _guarded(number: int, step: Callable[[], Row]) -> Row:
    """The row that `step` gives, or `failed` for a write that failed and `not readable` for a
    read that failed."""
    try:
        return step()
    except RouteWriteError as exc:
        return Row(number, ROW_NAMES[number], RowState.FAILED, reason=exc.message)
    except DevOpsCLIError as exc:
        return Row(number, ROW_NAMES[number], RowState.NOT_READABLE, reason=exc.message)


class _Run:
    """One run of the rows over one repository."""

    def __init__(self, session: GitHubSession, options: OnboardOptions, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.writer = RouteWriter(session, confirm=options.confirm)
        self.ctx = RowContext(options=options)
        self.rows: dict[int, Row] = {}
        self.baseline: Baseline | None = None
        self.baseline_error: str | None = None
        self.baseline_steps: tuple[PersonStep, ...] = ()
        self.baseline_agent_steps: tuple[AgentStep, ...] = ()
        self.answer_entries: tuple[AnswerEntry, ...] = ()
        self.kept: tuple[str, ...] = ()

    def wanted(self, number: int) -> bool:
        only = self.ctx.options.only
        return only is None or number in only

    def put(self, number: int, step: Callable[[], Row]) -> Row | None:
        """Run row `number` unless `--only` leaves it out, or an earlier row stopped the run."""
        if not self.wanted(number):
            return None
        if self.ctx.stopped is not None:
            row = Row(number, ROW_NAMES[number], RowState.SKIPPED, reason=self.ctx.stopped)
        else:
            row = _guarded(number, step)
        self.rows[number] = row
        return row

    def baseline_row(self, number: int, step: Callable[[Baseline], Row]) -> Row:
        """Row `number` from the baseline, or `not readable` with the reason."""
        if self.baseline is None:
            reason = self.baseline_error or "the baseline was not read"
            return Row(
                number,
                ROW_NAMES[number],
                RowState.NOT_READABLE,
                reason=reason,
                steps=self.baseline_steps,
                agent_steps=self.baseline_agent_steps,
            )
        return step(self.baseline)

    def with_baseline(self, number: int, step: Callable[[Baseline], Row]) -> Row | None:
        """Run row `number` with the baseline, or make it `not readable` with the reason."""
        return self.put(number, lambda: self.baseline_row(number, step))

    def is_run_over(self, repo: str) -> bool:
        """Whether the run is over `repo`, under its configured or its present name."""
        payload = self.ctx.repo_payload or {}
        # The name of the run, and the name in the answer of GitHub, which differs after a rename.
        names = (self.ctx.repo, str(payload.get("full_name") or self.ctx.repo))
        return self.session.client.is_repository(repo, *map(RepoRef, names))

    def is_leaf(self) -> bool:
        """Whether `github.leaf_repositories` names the repository, which then takes no template
        file."""
        return any(map(self.is_run_over, self.settings.github.leaf_repositories))

    def with_render(
        self, number: int, template: str, step: Callable[[Baseline], Row]
    ) -> Row | None:
        """Run row `number`, which writes the render of `template` to the repository, or skip it
        for the template repository itself and for a leaf repository."""

        def row() -> Row:
            if self.is_run_over(template):
                reason = _TEMPLATE_SOURCE_REASON
            elif self.is_leaf():
                reason = LEAF_REASON
            else:
                return self.baseline_row(number, step)
            return Row(number, ROW_NAMES[number], RowState.SKIPPED, reason=reason)

        return self.put(number, row)

    def _derive_repo_answers(self) -> dict[str, Any]:
        """Read `release-please-config.json` and `scope/*` labels for an absent answers file."""
        options, ctx = self.ctx.options, self.ctx
        if open_pull(self.session, ctx.repo, options.repo.owner) is not None:
            pr_answers = read_answers(self.session, ctx.repo, TEMPLATE_BRANCH)
            if pr_answers is not None:
                return pr_answers
        config_text = (
            self.session.client.get_file_at(ctx.repo, RELEASE_PLEASE_CONFIG, ctx.default_branch)
            if options.release_type is None
            else None
        )
        labels: tuple[str, ...] = ()
        if not options.scopes:
            labels_text = self.session.client.get_file_at(ctx.repo, LABELS_FILE, ctx.default_branch)
            if labels_text is not None:
                labels = labels_from_yaml(labels_text)
            else:
                labels = tuple(
                    str(item["name"])
                    for item in self.session.paginate(f"/repos/{ctx.repo}/labels")
                    if isinstance(item, dict) and item.get("name")
                )
        return derive_answers(config_text, labels)

    def read_baseline(self, template: str) -> None:
        """Read the answers file, check the flags, resolve the ref and render the template."""
        options, ctx = self.ctx.options, self.ctx
        answers = (
            read_answers(self.session, ctx.repo, ctx.default_branch)
            if ctx.repo_payload is not None
            else None
        )
        check_answer_flags(answers, options)
        try:
            ref = resolve_ref(self.session, template, options, answers)
            derived = self._derive_repo_answers() if answers is None else None
            given = render_answers(answers, options, plan_limited=ctx.plan_limited, derived=derived)
            self.answer_entries = answer_sources(
                answers, options, plan_limited=ctx.plan_limited, derived=derived
            )
            self.baseline = render_baseline(self.session, template, options.repo.name, ref, given)
        except BaselineUnreadableError as exc:
            if exc.output:
                logger.warning(
                    "The copier render of %s at %s failed: %s",
                    ctx.repo,
                    template,
                    exc.output,
                    exc_info=True,
                )
            self.baseline_error = exc.message
            self.baseline_steps = (exc.step,) if exc.step else ()
            self.baseline_agent_steps = (exc.agent_step,) if exc.agent_step else ()


def _skip_rest(run: _Run, reason: str) -> None:
    """Mark each row after row 1 skipped, for a repository that does not exist."""
    for number in ROW_NAMES:
        if number > 1 and run.wanted(number):
            run.rows[number] = Row(number, ROW_NAMES[number], RowState.SKIPPED, reason=reason)


def _settings_rows(run: _Run) -> None:
    """Rows 2 to 8: the settings, the release flow, the Apps and the labels."""
    session, writer, ctx, settings = run.session, run.writer, run.ctx, run.settings
    run.with_baseline(2, lambda baseline: repository_row(writer, ctx, baseline))
    run.with_baseline(3, lambda baseline: security_row(session, writer, ctx, baseline))
    run.put(4, lambda: code_quality_row(session, writer, ctx))
    run.with_baseline(5, lambda baseline: environment_row(session, writer, ctx, baseline, settings))
    run.with_baseline(
        6, lambda baseline: release_secret_row(session, writer, ctx, baseline, settings)
    )
    run.put(7, lambda: app_row(ctx, settings))

    def labels() -> Row:
        row, differing = labels_row(session, writer, ctx, run.baseline)
        run.kept = (*run.kept, *(f"label {name}" for name in differing))
        return row

    run.put(8, labels)


def _pull_rows(run: _Run, template: str) -> None:
    """Rows 9 to 11: the template pull request, the ruleset and the merge."""
    session, writer, ctx = run.session, run.writer, run.ctx

    def template_pull(baseline: Baseline) -> Row:
        row, kept = template_row(session, writer, ctx, baseline, template)
        run.kept = (*run.kept, *(f"file {path}" for path in kept))
        return row

    pull = run.with_render(9, template, template_pull)
    if pull is not None and pull.state in _OPEN_CHECKS and not ctx.checks_passed:
        reason = "the ruleset waits for the checks of the template pull request"
        run.put(10, lambda: Row(10, ROW_NAMES[10], RowState.SKIPPED, reason=reason))
    else:
        run.with_baseline(
            10,
            lambda baseline: ruleset_row(session, writer, ctx, baseline, leaf=run.is_leaf()),
        )
    state = pull.state if pull is not None else RowState.SKIPPED
    run.with_render(11, template, lambda _baseline: ready_row(session, writer, ctx, state))


def _preflight(run: _Run, step: Callable[[], Row]) -> None:
    """Run row 0. With `--confirm`, a failed row 0 stops the run before its next write."""
    preflight = run.put(0, step)
    if run.ctx.options.confirm and preflight is not None and preflight.state is RowState.FAILED:
        run.ctx.stopped = "the preflight failed"


def onboard_repository(
    options: OnboardOptions,
    *,
    session: GitHubSession,
    settings: Settings,
) -> OnboardReport:
    """Run rows 0 to 16 over one repository and give the report.

    Raises `AnswerFlagError` when a flag differs from `.copier-answers.yml`, before any write.
    """
    run = _Run(session, options, settings)
    ctx, writer = run.ctx, run.writer
    template = settings.github.template_repository
    scopes = token_scopes(session)
    read_repository(session, ctx)
    if ctx.repo_payload is None:
        # Without a repository, row 0 checks the scopes only, before row 1 can create it.
        _preflight(run, lambda: preflight_row(session, ctx, None, scopes=scopes, probe=None))
    create = run.put(1, lambda: create_row(session, writer, ctx))
    if ctx.repo_payload is None:
        reason = ctx.stopped or "the repository does not exist yet"
        if create is not None and create.state is RowState.PENDING:
            reason = "--confirm creates the repository first"
        _skip_rest(run, reason)
        return _report(run)
    probe = probe_rulesets(session, ctx)
    run.read_baseline(template)
    _preflight(run, lambda: preflight_row(session, ctx, run.baseline, scopes=scopes, probe=probe))
    _settings_rows(run)
    _pull_rows(run, template)
    deploy = deploy_plan(settings, ctx, wanted=run.wanted)
    run.put(12, lambda: webhook_row(ctx, settings))
    run.put(13, lambda: service_row(writer, ctx, settings, deploy=deploy))
    run.put(14, lambda: cluster_row(ctx))
    run.put(15, lambda: rag_row(writer, ctx, settings))
    run.put(16, lambda: openspec_row(session, ctx))
    return _report(run)


def _report(run: _Run) -> OnboardReport:
    return OnboardReport(
        repo=run.ctx.repo,
        template_ref=run.baseline.ref if run.baseline else None,
        rows=tuple(run.rows[number] for number in sorted(run.rows)),
        kept=run.kept,
        confirm=run.ctx.options.confirm,
        answers=run.answer_entries,
    )


def _row_lines(row: Row) -> list[str]:
    """The lines of one row: its number, name and state, its reason, each change, and each setting
    that it keeps because the live value is stricter than the baseline value."""
    head = f"{row.number}. {row.name}: {row.state.value}"
    lines = [head if row.reason is None else f"{head} ({row.reason})"]
    lines.extend(f"   - {change}" for change in row.changes)
    lines.extend(f" ! {warning}" for warning in row.warnings)
    return lines


def render_report(report: OnboardReport, *, include_once_only: bool = True) -> str:
    """The report as text: the rows, the kept files and labels, then the person steps."""
    ref = report.template_ref or "no template ref"
    lines = [f"# Onboarding of {report.repo} at {ref}"]
    if report.answers:
        lines.append("Template answers:")
        for item in report.answers:
            shown = item.value or "(empty)"
            lines.append(f"  - {item.name}: {shown} (source: {item.source})")
    for row in report.rows:
        lines.extend(_row_lines(row))
    if report.kept:
        lines.extend(["", "Kept as the repository holds them:"])
        lines.extend(f"  - {item}" for item in report.kept)
    lines.append("")
    steps = (
        report.person_steps
        if include_once_only
        else tuple(step for step in report.person_steps if not step.once_only)
    )
    if not report.agent_steps:
        lines.append("Agent steps: none.")
    else:
        lines.append("Agent steps:")
        lines.extend(
            f"{index}. {step.summary()} ({step.document})"
            for index, step in enumerate(report.agent_steps, start=1)
        )
    if not steps:
        lines.append("Person steps: none.")
    else:
        lines.append("Person steps:")
        lines.extend(
            f"{index}. {step.text} ({step.document})" for index, step in enumerate(steps, start=1)
        )
    return "\n".join(lines)


def render_once_only_steps(reports: Sequence[OnboardReport]) -> str:
    """Render each once-only person step once with the count of waiting repositories."""
    counts: dict[tuple[str, str], int] = {}
    for report in reports:
        for step in report.person_steps:
            if step.once_only:
                key = (step.text, step.document)
                counts[key] = counts.get(key, 0) + 1
    if not counts:
        return ""
    lines = ["Once-only person steps:"]
    for index, ((text, document), count) in enumerate(counts.items(), start=1):
        noun = "repository" if count == 1 else "repositories"
        lines.append(f"{index}. {text} ({count} {noun}) ({document})")
    return "\n".join(lines)


def planned_requests(
    options: OnboardOptions, template: str
) -> tuple[list[PlannedRequest], list[PlannedRequest]]:
    """The reads and the writes of a run, from `READS` and `ROUTES`, for a dry run. Nothing is
    sent and no program starts."""
    repo = options.repo.display

    def fill(text: str) -> str:
        return (
            text.replace("{repo}", repo)
            .replace("{org}", options.repo.owner)
            .replace("{template}", template)
        )

    def selected(row: int) -> bool:
        return options.only is None or row in options.only

    reads = [
        PlannedRequest(method=f"row {row}", target=fill(text))
        for row, text in READS
        if selected(row)
    ]
    writes = [
        PlannedRequest(
            method=f"row {route.row} {route.method}",
            target=f"{fill(route.path)} ({route.what}; owner: {route.owner.value})",
        )
        for route in ROUTES
        if selected(route.row)
    ]
    return reads, writes


__all__ = [
    "ROW_NAMES",
    "onboard_repository",
    "planned_requests",
    "render_once_only_steps",
    "render_report",
]
